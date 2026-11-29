#!/usr/bin/env python3
"""Local, foreground-only face/palm perception. Frames exist only in memory.

vision-frames.sock receives a JSON header, newline, and JPEG (at most 60 KiB).
The header supplies monotonic ``at``, actual ``width``/``height``, clockwise
``rotation`` (0/90/180/270), and ``mirrored``. Rotation is applied first; mirrored
means the resulting image still needs horizontal reflection to display-facing
coordinates. No frames, landmarks, or individual identities are logged or saved.
vision.sock accepts JSON status/stop commands. It never contacts the mind/model.
"""
import argparse
import json
import math
import os
from pathlib import Path
import select
import signal
import socket
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from visual_attention import ArrivalVoice

MAX_PACKET = 60 * 1024
MAX_FRAME_AGE = 1.0


def frame_packet(packet, now):
    """Validate the bounded transport before handing JPEG data to a decoder."""
    if len(packet) > MAX_PACKET:
        raise ValueError('oversized frame')
    header, separator, jpeg = packet.partition(b'\n')
    if not separator or len(header) > 1024 or not jpeg.startswith(b'\xff\xd8'):
        raise ValueError('invalid frame packet')
    metadata = json.loads(header)
    if not isinstance(metadata, dict):
        raise ValueError('invalid frame header')
    at = metadata.get('at')
    if isinstance(at, bool) or not isinstance(at, (float, int)) or not math.isfinite(at):
        raise ValueError('invalid timestamp')
    if not 0 <= now - at <= MAX_FRAME_AGE:
        raise ValueError('stale frame')
    for dimension in ('width', 'height'):
        value = metadata.get(dimension)
        if type(value) is not int or not 16 <= value <= 640:
            raise ValueError('invalid frame dimensions')
    if metadata.get('rotation', 0) not in (0, 90, 180, 270):
        raise ValueError('invalid frame rotation')
    if type(metadata.get('mirrored', False)) is not bool:
        raise ValueError('invalid frame mirroring')
    if type(metadata.get('generation')) is not int or metadata['generation'] < 0:
        raise ValueError('invalid capture generation')
    return metadata, jpeg


def jpeg_dimensions(data):
    """Read JPEG SOF before decoding, to reject unexpectedly large allocations."""
    offset = 2
    while offset + 3 < len(data):
        if data[offset] != 0xff:
            raise ValueError('invalid JPEG marker')
        while offset < len(data) and data[offset] == 0xff:
            offset += 1
        if offset >= len(data):
            break
        marker = data[offset]; offset += 1
        if marker in (0xd9, 0xda):
            break
        if marker in (0x01, *range(0xd0, 0xd8)):
            continue
        if offset + 2 > len(data):
            break
        length = int.from_bytes(data[offset:offset + 2], 'big')
        if length < 2 or offset + length > len(data):
            break
        if marker in (0xc0, 0xc1, 0xc2):
            if length < 8:
                break
            return (int.from_bytes(data[offset + 5:offset + 7], 'big'),
                    int.from_bytes(data[offset + 3:offset + 5], 'big'))
        offset += length
    raise ValueError('unsupported JPEG dimensions')


def controls_from_status(status):
    if not isinstance(status, dict):
        raise ValueError('invalid body status')
    perception = status.get('perception', {})
    camera = status.get('camera', {})
    if not isinstance(perception, dict) or not isinstance(camera, dict):
        raise ValueError('invalid camera status')
    settings = status.get('settings') or {}
    if not isinstance(settings, dict):
        raise ValueError('invalid settings status')
    explicit = (camera.get('open', False) or settings.get('open', False)
                or (status.get('voice_state') not in (None, 'idle', 'disabled') and not status.get('voice_ambient',False)))
    return {'touching': bool(status.get('touching', False)),
            'session': bool(explicit),
            'foreground': bool(status.get('visible', False) and status.get('active', False)),
            'enabled': bool(perception.get('enabled', False) and perception.get('active', False))}


def newest_frame(server):
    """Discard old queued packets. OS receive queue and per-packet bytes are bounded."""
    latest = None
    for _ in range(32):
        try:
            packet, _, flags, _ = server.recvmsg(MAX_PACKET)
        except BlockingIOError:
            break
        latest = None if flags & socket.MSG_TRUNC else packet
    return latest


class Detectors:
    def __init__(self, assets):
        # Keep the vision wheels separate from voice/TTS dependency versions.
        python = Path(assets) / 'vision/python'
        if python.is_dir():
            sys.path.insert(0, str(python))
        import cv2
        import numpy
        self.cv, self.np = cv2, numpy
        cv2.setNumThreads(1)
        cv2.ocl.setUseOpenCL(False)
        models = Path(assets) / 'vision/models'
        self.face = cv2.FaceDetectorYN.create(str(models / 'face_detection_yunet_2023mar.onnx'),
                                             '', (320, 320), 0.75, 0.3, 64,
                                             cv2.dnn.DNN_BACKEND_OPENCV, cv2.dnn.DNN_TARGET_CPU)
        self.palm = cv2.dnn.readNet(str(models / 'palm_detection_mediapipe_2023feb.onnx'))
        self.palm.setPreferableBackend(cv2.dnn.DNN_BACKEND_OPENCV)
        self.palm.setPreferableTarget(cv2.dnn.DNN_TARGET_CPU)
        # MediaPipe's fixed-size SSD anchors: 24x24 twice, 12x12 six times.
        self.anchors = numpy.array([((x + .5) / size, (y + .5) / size)
                                    for size, repeats in ((24, 2), (12, 6))
                                    for y in range(size) for x in range(size)
                                    for _ in range(repeats)], dtype=numpy.float32)

    def decode(self, metadata, jpeg):
        cv, np = self.cv, self.np
        dimensions = (metadata['width'], metadata['height'])
        if jpeg_dimensions(jpeg) != dimensions:
            raise ValueError('JPEG dimensions do not match header')
        image = cv.imdecode(np.frombuffer(jpeg, dtype=np.uint8), cv.IMREAD_COLOR | cv.IMREAD_IGNORE_ORIENTATION)
        if image is None or (image.shape[1], image.shape[0]) != dimensions:
            raise ValueError('invalid JPEG image')
        rotation = metadata.get('rotation', 0)
        if rotation:
            image = cv.rotate(image, {90: cv.ROTATE_90_CLOCKWISE, 180: cv.ROTATE_180,
                                      270: cv.ROTATE_90_COUNTERCLOCKWISE}[rotation])
        if metadata.get('mirrored', False):
            image = cv.flip(image, 1)
        return image

    def detect(self, image):
        cv, np = self.cv, self.np
        height, width = image.shape[:2]
        self.face.setInputSize((width, height))
        _, faces = self.face.detect(image)
        targets = []
        if faces is not None:
            for face in faces[:8]:
                targets.append(self.target('face', face[:4], float(face[-1]), width, height))
        # Palm preprocessing/SSD decode follows OpenCV Zoo's Apache-2.0 example;
        # landmarks are deliberately discarded. NMS uses xywh rectangles.
        scale = 192 / max(width, height)
        resized_width, resized_height = max(1, int(width * scale)), max(1, int(height * scale))
        left, top = (192 - resized_width) // 2, (192 - resized_height) // 2
        canvas = np.zeros((192, 192, 3), dtype=np.uint8)
        canvas[top:top + resized_height, left:left + resized_width] = cv.resize(image, (resized_width, resized_height))
        blob = cv.cvtColor(canvas, cv.COLOR_BGR2RGB).astype(np.float32)[None] / 255
        self.palm.setInput(blob)
        outputs = self.palm.forward(self.palm.getUnconnectedOutLayersNames())
        regression = next(value for value in outputs if value.shape[-1] == 18)[0]
        logits = next(value for value in outputs if value.shape[-1] == 1)[0, :, 0]
        scores = 1 / (1 + np.exp(-np.clip(logits, -80, 80)))
        indices = np.flatnonzero(scores >= .65)
        if len(indices):
            delta = regression[indices, :4]
            centers = delta[:, :2] + self.anchors[indices] * 192
            sizes = np.maximum(delta[:, 2:4], 0)
            boxes = np.concatenate(((centers - sizes / 2 - [left, top]) / scale, sizes / scale), axis=1)
            keep = cv.dnn.NMSBoxes(boxes.tolist(), scores[indices].tolist(), .65, .3, top_k=32)
            for selected in np.asarray(keep).reshape(-1)[:8]:
                targets.append(self.target('hand', boxes[selected], float(scores[indices[selected]]), width, height))
        return [target for target in targets if target['box'][2] > 0 and target['box'][3] > 0]

    @staticmethod
    def target(kind, box, confidence, width, height):
        x, y, w, h = map(float, box)
        x1, y1 = max(0., min(1., x / width)), max(0., min(1., y / height))
        x2, y2 = max(x1, min(1., (x + w) / width)), max(y1, min(1., (y + h) / height))
        return {'kind': kind, 'box': [x1, y1, x2 - x1, y2 - y1], 'confidence': confidence}


class VisionService:
    def __init__(self, runtime, assets, detector_factory=Detectors, attention_factory=None):
        if attention_factory is None:
            sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
            from visual_attention import VisualAttention
            attention_factory = VisualAttention
        self.runtime = Path(runtime)
        self.attention_factory = attention_factory
        self.attention = attention_factory()
        self.arrival_voice=ArrivalVoice();self.vocal_enabled=False
        self.frames = self.bind('vision-frames.sock')
        self.control = self.bind('vision.sock')
        self.query = self.bind('vision-query.sock')
        self.query.settimeout(.1)
        self.publisher = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        self.publisher.setblocking(False)
        self.running = True
        self.last_frame_at = None
        self.pending_frame = None
        self.next_inference = 0.
        self.capture_generation = None
        self.interaction_revision = None
        self.interaction_at = 0.
        self.controls = {'touching': False, 'session': False, 'foreground': False, 'enabled': False}
        self.state = {'available': False, 'reason': 'Loading local detectors', 'faces': 0, 'hands': 0,
                      'inference_ms': 0., 'frames': 0, 'rejected_frames': 0, 'input_available': False,
                      'generation': None, 'at': None, 'last_frame_at': None}
        self.publish('vision_state', self.state)
        try:
            self.detectors = detector_factory(assets)
            self.state.update(available=True, reason='Ready: local CPU face and palm detection')
        except Exception as error:
            self.detectors = None
            # Avoid exception text: some libraries include arbitrary image/model data.
            self.state.update(reason='Local vision unavailable (' + type(error).__name__ + ')')
        self.publish('vision_state', self.state)

    def bind(self, name):
        server = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        server.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 2 * MAX_PACKET)
        server.bind(str(self.runtime / name)); os.chmod(self.runtime / name, 0o600)
        server.setblocking(False)
        return server

    def publish(self, command, value):
        try:
            self.publisher.sendto((command + ' ' + json.dumps(value, separators=(',', ':'), allow_nan=False)).encode(),
                                  str(self.runtime / 'face.sock'))
        except (OSError, ValueError):
            pass

    def poll_body(self):
        try:
            self.query.sendto(b'status', str(self.runtime / 'face.sock'))
            value = json.loads(self.query.recv(65536))
            self.body_status(value)
        except (OSError, ValueError, TypeError):
            self.controls.update(enabled=False, foreground=False)
            self.arrival_voice.reset()
            # Discard a response to this expired request, never reuse it as status.
            self.query.close(); (self.runtime / 'vision-query.sock').unlink(missing_ok=True)
            self.query = self.bind('vision-query.sock'); self.query.settimeout(.1)

    def body_status(self, value):
        controls = controls_from_status(value)
        generation = value.get('perception', {}).get('generation')
        if type(generation) is not int or generation < 0:
            controls['enabled'] = False
            generation = None
        eligible = lambda c: c['enabled'] and c['foreground'] and not c['session']
        if generation != self.capture_generation or (eligible(self.controls) and not eligible(controls)):
            self.arrival_voice.reset()
            self.attention = self.attention_factory()
            self.last_frame_at = None
            self.pending_frame = None
            self.next_inference = 0.
            self.state.update(input_available=False, faces=0, hands=0, at=None, last_frame_at=None)
        self.capture_generation = generation
        revision = value.get('interaction_revision', 0)
        if type(revision) is not int or revision < 0:
            controls['enabled'] = False
        else:
            if self.interaction_revision is not None and revision != self.interaction_revision:
                self.arrival_voice.reset()
                self.attention.interrupt()
                self.pending_frame = None
            self.interaction_revision = revision
            self.interaction_at = value.get('interaction_at', 0.)
        self.state['generation'] = generation
        self.controls = controls
        self.vocal_enabled=(value.get('settings') or {}).get('vocal_enabled') is True
        if not self.vocal_enabled or controls['touching'] or controls['session'] or not eligible(controls):
            self.arrival_voice.reset()

    def process(self, packet, now):
        try:
            metadata, jpeg = frame_packet(packet, now)
            if not self.detectors or not self.controls['enabled'] or not self.controls['foreground'] or self.controls['session']:
                return None
            if metadata['generation'] != self.capture_generation:
                raise ValueError('expired capture generation')
            if metadata['at'] < self.interaction_at:
                raise ValueError('frame predates deliberate interaction')
            if self.last_frame_at is not None and metadata['at'] <= self.last_frame_at:
                raise ValueError('out-of-order frame')
            image = self.detectors.decode(metadata, jpeg)
            started = time.monotonic()
            targets = self.detectors.detect(image)
            finished = time.monotonic()
            # Never publish the result of inference that finished after its deadline.
            if finished - metadata['at'] > MAX_FRAME_AGE:
                raise ValueError('expired inference')
            command=self.attention.update({'at': metadata['at'], 'available': True, 'targets': targets},
                                          finished, **self.controls)
            if getattr(self.attention,'last_error',None):
                raise ValueError('Rejected detection observation')
            self.state.update(frames=self.state['frames'] + 1, faces=sum(t['kind'] == 'face' for t in targets),
                              hands=sum(t['kind'] == 'hand' for t in targets),
                              inference_ms=round((finished - started) * 1000, 2), input_available=True,
                              at=metadata['at'], last_frame_at=metadata['at'], detected_at=finished,
                              capture_to_detect_ms=round((finished-metadata['at'])*1000,2))
            self.last_frame_at = metadata['at']
            event=self.arrival_voice.observe(metadata['at'],self.state['faces'],self.state['hands'],
                command,finished,allowed=self.vocal_enabled and not self.controls['touching'])
            if event:
                event['event_id']=str(os.getpid())+'-'+event['event_id']
                command['vocal_event']=event
            self.publish('vision_state',self.state)
            return command
        except (ValueError, TypeError, KeyError):
            self.arrival_voice.reset()
            self.state['rejected_frames'] += 1
            return None
        except Exception as error:
            self.arrival_voice.reset()
            self.state.update(available=False, input_available=False,
                              reason='Local detector failed (' + type(error).__name__ + ')')
            self.detectors = None
            return None

    def report(self, now):
        if (not self.controls['enabled'] or not self.controls['foreground'] or
                self.last_frame_at is None or now - self.last_frame_at > MAX_FRAME_AGE):
            self.arrival_voice.reset()
            self.state.update(input_available=False, faces=0, hands=0, at=None)
        self.publish('vision_state', self.state)

    def step_frames(self, packet, now):
        # Retain one newest frame until the inference deadline. Dropping frames
        # that arrive just before it can turn nominal 2 Hz capture into 1 Hz.
        if packet is not None:
            self.pending_frame = packet
        if not self.controls['enabled'] or not self.controls['foreground'] or self.controls['session']:
            self.pending_frame = None
            return None
        if self.pending_frame is None or now < self.next_inference:
            return None
        packet, self.pending_frame = self.pending_frame, None
        self.next_inference = now + .5
        return self.process(packet, now)

    def run(self):
        next_poll = next_report = 0.
        while self.running:
            delay = .1 if self.pending_frame is None else min(.1,max(0.,self.next_inference-time.monotonic()))
            ready, _, _ = select.select([self.control, self.frames], [], [], delay)
            now = time.monotonic()
            if self.control in ready:
                try:
                    packet, peer = self.control.recvfrom(4096)
                    request = json.loads(packet)
                    command = request.get('command', 'status')
                    if command == 'stop': self.running = False
                    reply = dict(self.state, ok=command in ('status', 'stop'), controls=self.controls,
                                 arrival_voice={'armed':self.arrival_voice.armed,
                                                'pending':self.arrival_voice.pending,
                                                'offers':self.arrival_voice.sequence},
                                 passive_data_retained=False, external_inference=False)
                    if peer: self.control.sendto(json.dumps(reply).encode(), peer)
                except (OSError, ValueError, TypeError, AttributeError):
                    pass
            if now >= next_poll:
                self.poll_body(); next_poll = now + .25
            packet = newest_frame(self.frames) if self.frames in ready else None
            result = self.step_frames(packet,time.monotonic())
            packet = None
            if result is None:
                result = self.attention.tick(time.monotonic(), **self.controls)
            result['generation'] = self.capture_generation
            result['interaction_revision'] = self.interaction_revision
            if result.get('active') and self.last_frame_at is not None:
                result['detected_at'] = self.state.get('detected_at')
            if result.get('active') and self.last_frame_at is not None:
                result['at'] = self.last_frame_at
            self.publish('visual_attention', result)
            if now >= next_report:
                next_report = now + 1
                self.report(now)
        self.publish('visual_attention', dict(self.attention.tick(time.monotonic(), enabled=False),
                                              generation=self.capture_generation))

    def close(self):
        for name, server in (('vision.sock', self.control), ('vision-frames.sock', self.frames), ('vision-query.sock', self.query)):
            server.close(); (self.runtime / name).unlink(missing_ok=True)
        self.publisher.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--runtime', required=True, type=Path)
    parser.add_argument('--assets', required=True, type=Path)
    args = parser.parse_args()
    service = VisionService(args.runtime, args.assets)
    def stop(*_): service.running = False
    signal.signal(signal.SIGINT, stop); signal.signal(signal.SIGTERM, stop)
    try: service.run()
    finally: service.close()


if __name__ == '__main__': main()
