#!/usr/bin/env python3
"""Host checks of passive vision's transport, expiry, and privacy boundaries."""
import importlib.util
import json
from pathlib import Path
import socket
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('pip_vision', Path(__file__).with_name('vision.py'))
vision = importlib.util.module_from_spec(spec); spec.loader.exec_module(vision)
sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
from visual_replay import ReferenceAttention
from visual_attention import VisualAttention
spec = importlib.util.spec_from_file_location('pip_tracking_probe', Path(__file__).with_name('measure-tracking.py'))
tracking = importlib.util.module_from_spec(spec); spec.loader.exec_module(tracking)


class Attention:
    def __init__(self): self.observations = []
    def update(self, observation, now, **controls):
        self.observations.append((observation, controls))
        return {'active': True, 'at': now}
    def interrupt(self): self.interrupted = True


class Detector:
    def __init__(self): self.calls = 0
    def decode(self, metadata, jpeg): return None
    def detect(self, image):
        self.calls += 1
        return [{'kind': 'hand', 'box': [.1, .2, .3, .4], 'confidence': .8}]


class TrackingProbeTests(unittest.TestCase):
    def body(self, captured=100., detector_frames=1, presented=100.17, samples=1, **context):
        return dict(passive_visual=dict(available=True,last_frame_at=captured,frames=detector_frames,
                                       hands=1,capture_to_detect_ms=150.,attention='hand'),
                    metrics=dict(tracking=dict(last_presented_at=presented,samples=samples,
                        last=dict(capture_to_detect_ms=150.,detect_to_frame_swapped_ms=20.,
                                  capture_to_frame_swapped_ms=170.))),**context)

    def test_raw_detection_and_later_presentation_are_joined_without_double_counting(self):
        probe=tracking.Observations(99.5)
        body=self.body(following_hand=True)
        body['metrics']['tracking']['samples']=0
        probe.add(body,100.16)
        body['metrics']['tracking']['samples']=1
        probe.add(body,100.2)
        probe.add(body,100.3)
        report=probe.finish(101.)
        self.assertEqual(1,len(report['detections']))
        self.assertEqual(1,len(report['samples']))
        self.assertAlmostEqual(100.,report['samples'][0]['captured_at'])
        self.assertAlmostEqual(100.15,report['samples'][0]['detected_at'])
        self.assertEqual(1,report['response_coverage']['matched_presented_frames'])
        self.assertEqual(0,report['response_coverage']['unmatched_detector_positive_frames'])
        self.assertEqual(170.,report['summary']['capture_to_frame_swapped_ms']['mean'])

    def test_unpresented_hands_keep_interaction_context_and_observer_gaps(self):
        probe=tracking.Observations(99.5)
        probe.add(self.body(following_hand=True),100.2)
        body=self.body(captured=101.,detector_frames=3,presented=101.17,samples=3,following_hand=True)
        probe.add(body,101.2)
        body=self.body(captured=101.5,detector_frames=4,presented=101.17,samples=3,
                       following_hand=False,touching=True,interaction_revision=1)
        probe.add(body,101.7)
        report=probe.finish(102.)
        self.assertEqual(1,report['observer_missed_samples'])
        self.assertEqual(1,report['observer_missed_detector_frames'])
        self.assertEqual(2,report['response_coverage']['matched_presented_frames'])
        unmatched=report['unmatched_detector_positive_frames']
        self.assertEqual(1,len(unmatched))
        self.assertTrue(unmatched[0]['touching'])
        self.assertFalse(unmatched[0]['following_hand'])
        self.assertEqual(1,unmatched[0]['interaction_revision'])
        self.assertEqual(2,report['summary']['capture_to_detect_ms']['samples'])

    def test_pre_window_and_unavailable_detections_do_not_enter_latency_population(self):
        probe=tracking.Observations(100.1)
        probe.add(self.body(),100.2)
        body=self.body(captured=100.5,presented=100.67,samples=1)
        body['passive_visual']['available']=False
        body['metrics']['tracking']['samples']=0
        probe.add(body,100.7)
        report=probe.finish(101.)
        self.assertFalse(report['detections'])
        self.assertFalse(report['samples'])
        self.assertEqual({'samples':0},report['summary']['capture_to_detect_ms'])


class VisionTests(unittest.TestCase):
    def test_confirmed_arrival_is_attached_to_fresh_face_attention_once(self):
        service=self.service();service.attention=VisualAttention();service.vocal_enabled=True
        clock=time.monotonic();targets=[]
        service.detectors.detect=lambda _:targets
        def step():
            nonlocal clock
            clock+=.5
            with patch('time.monotonic',return_value=clock):
                return service.process(self.packet(at=clock),clock)
        for _ in range(21):self.assertNotIn('vocal_event',step())
        targets.append({'kind':'face','box':[.2,.1,.2,.3],'confidence':.9})
        self.assertNotIn('vocal_event',step());self.assertNotIn('vocal_event',step())
        offered=step()
        self.assertEqual(('face','attend'),(offered['kind'],offered['state']))
        self.assertIn('vocal_event',offered)
        for _ in range(20):self.assertNotIn('vocal_event',step())
        service.capture_generation=1
        service.body_status(dict(visible=True,active=True,settings={'vocal_enabled':True},
                                 perception=dict(enabled=True,active=True,generation=2)))
        self.assertFalse(service.arrival_voice.armed)

    def packet(self, **changes):
        header = dict(at=time.monotonic(), width=240, height=320, rotation=0, mirrored=False, generation=1)
        header.update(changes)
        return json.dumps(header).encode() + b'\n\xff\xd8fake-jpeg'

    def service(self):
        service = vision.VisionService.__new__(vision.VisionService)
        service.detectors = Detector(); service.attention = Attention()
        service.attention_factory = Attention; service.capture_generation = 1; service.last_frame_at = None
        service.arrival_voice=vision.ArrivalVoice();service.vocal_enabled=False
        service.pending_frame = None; service.next_inference = 0.
        service.interaction_revision = None; service.interaction_at = 0.
        service.controls = dict(touching=False, session=False, foreground=True, enabled=True)
        service.state = dict(frames=0, rejected_frames=0)
        service.published = []
        service.publish = lambda command, value: service.published.append((command, dict(value)))
        return service

    def test_frames_must_be_bounded_fresh_and_explicitly_oriented(self):
        now = time.monotonic()
        self.assertEqual(vision.frame_packet(self.packet(), time.monotonic())[0]['width'], 240)
        for packet in (self.packet(at=now-2), self.packet(at=now+2), self.packet(at=float('nan')),
                       self.packet(at=True), self.packet(width=5000), self.packet(height=2.5),
                       self.packet(rotation=37), self.packet(mirrored='yes'), self.packet(generation=True), b'[]\n\xff\xd8',
                       self.packet()+b'x'*vision.MAX_PACKET):
            with self.subTest(packet_size=len(packet)):
                with self.assertRaises((ValueError, TypeError)): vision.frame_packet(packet, now+.1)

    def test_jpeg_size_is_checked_before_decoder_allocates(self):
        # Minimal marker sequence with 240x320 SOF; image payload is unnecessary.
        sof = b'\xff\xd8\xff\xc0\x00\x0b\x08\x01\x40\x00\xf0\x01\x01\x11\x00'
        self.assertEqual(vision.jpeg_dimensions(sof), (240, 320))
        for malformed in (b'\xff\xd8', sof[:7], b'\xff\xd8\xff\xc0\x00\x01'):
            with self.assertRaises(ValueError): vision.jpeg_dimensions(malformed)

    def test_old_packets_never_reach_detector(self):
        service = self.service()
        self.assertIsNone(service.process(self.packet(at=time.monotonic()-2), time.monotonic()))
        self.assertEqual(service.detectors.calls, 0)
        self.assertEqual(service.state['rejected_frames'], 1)

    def test_disabled_background_and_explicit_camera_suppress_inference(self):
        for control, value in [('enabled', False), ('foreground', False), ('session', True)]:
            service = self.service(); service.controls[control] = value
            self.assertIsNone(service.process(self.packet(), time.monotonic()))
            self.assertEqual(service.detectors.calls, 0)
            self.assertFalse(service.attention.observations)

    def test_capture_generation_prevents_a_reopened_camera_using_old_frames(self):
        service = self.service()
        service.pending_frame = self.packet()
        self.assertIsNone(service.process(self.packet(generation=0), time.monotonic()))
        self.assertEqual(service.detectors.calls, 0)
        original = service.attention
        service.body_status(dict(visible=True, active=True,
                                 perception=dict(enabled=True, active=True, generation=2)))
        self.assertIsNot(service.attention, original)
        self.assertEqual(service.capture_generation, 2)
        self.assertIsNone(service.last_frame_at)
        self.assertIsNone(service.pending_frame)

    def test_frame_arriving_just_before_deadline_is_processed_when_due(self):
        service = self.service(); calls = []
        service.process = lambda packet, now: calls.append((packet, now)) or {'active': True}
        service.step_frames(b'first', 10.)
        self.assertIsNone(service.step_frames(b'early', 10.49))
        self.assertEqual([(b'first', 10.)], calls)
        service.step_frames(None, 10.5)
        self.assertEqual((b'early', 10.5), calls[-1])
        self.assertIsNone(service.pending_frame)

    def test_brief_touch_revision_interrupts_even_when_touch_already_released(self):
        service = self.service()
        status = dict(visible=True, active=True, touching=False, voice_state='idle',
                      interaction_revision=0, interaction_at=0.,
                      perception=dict(enabled=True,active=True,generation=1))
        service.body_status(status)
        at=time.monotonic();status.update(interaction_revision=1,interaction_at=at)
        service.body_status(status)
        self.assertTrue(service.attention.interrupted)
        self.assertIsNone(service.process(self.packet(at=at-.1),time.monotonic()))
        self.assertEqual(0,service.detectors.calls)

    def test_pending_frame_is_latest_only_and_discarded_on_opt_out(self):
        service = self.service(); calls = []
        service.process = lambda packet, now: calls.append(packet)
        service.step_frames(b'first', 10.)
        service.step_frames(b'older', 10.1)
        service.step_frames(b'newest', 10.2)
        service.step_frames(None, 10.5)
        self.assertEqual([b'first', b'newest'], calls)
        service.step_frames(b'discard', 10.6)
        service.controls['enabled'] = False
        service.step_frames(None, 10.7)
        self.assertIsNone(service.pending_frame)
        service.controls['enabled'] = True
        service.step_frames(None, 11.)
        self.assertEqual([b'first', b'newest'], calls)

    def test_only_anonymous_boxes_reach_attention(self):
        service = self.service()
        self.assertTrue(service.process(self.packet(), time.monotonic())['active'])
        observation, controls = service.attention.observations[0]
        self.assertEqual(set(observation), {'at', 'available', 'targets'})
        self.assertEqual(service.state['hands'], 1)
        self.assertEqual(service.state['faces'], 0)
        self.assertLess(abs(service.state['last_frame_at'] - time.monotonic()), 1)
        self.assertNotIn('jpeg', service.state)
        self.assertEqual(service.published[-1][0], 'vision_state')
        self.assertEqual(service.published[-1][1]['last_frame_at'], service.state['last_frame_at'])

    def test_bad_detector_degrades_without_fabricating_targets(self):
        service = self.service()
        def fail(_): raise RuntimeError('arbitrary data must not enter diagnostics')
        service.detectors.detect = fail
        self.assertIsNone(service.process(self.packet(), time.monotonic()))
        self.assertFalse(service.state['available'])
        self.assertEqual(service.state['reason'], 'Local detector failed (RuntimeError)')
        self.assertFalse(service.attention.observations)

    def test_heartbeat_cannot_refresh_counts_from_expired_capture(self):
        service = self.service(); service.publish = lambda *_: None
        service.process(self.packet(), time.monotonic())
        captured_at = service.state['last_frame_at']
        service.report(captured_at + 2)
        self.assertFalse(service.state['input_available'])
        self.assertEqual((service.state['faces'], service.state['hands']), (0, 0))
        self.assertIsNone(service.state['at'])
        self.assertEqual(service.state['last_frame_at'], captured_at)

    def test_out_of_order_frame_cannot_refresh_counts_or_capture_timestamp(self):
        service = self.service()
        service.process(self.packet(), time.monotonic())
        captured_at = service.state['last_frame_at']
        self.assertIsNone(service.process(self.packet(at=captured_at-.1), time.monotonic()))
        self.assertEqual(service.detectors.calls, 1)
        self.assertEqual(service.state['frames'], 1)
        self.assertEqual(service.state['last_frame_at'], captured_at)
        self.assertEqual(len(service.attention.observations), 1)

    def test_policy_rejection_cannot_refresh_counts_or_capture_timestamp(self):
        service = self.service()
        service.process(self.packet(), time.monotonic())
        previous = dict(service.state); reports = len(service.published)
        def reject(*_, **__): raise ValueError('Policy rejected invalid observation')
        service.attention.update = reject
        self.assertIsNone(service.process(self.packet(), time.monotonic()))
        self.assertEqual(service.state['frames'], previous['frames'])
        self.assertEqual(service.state['hands'], previous['hands'])
        self.assertEqual(service.state['last_frame_at'], previous['last_frame_at'])
        self.assertEqual(service.last_frame_at, previous['last_frame_at'])
        self.assertEqual(service.state['rejected_frames'], previous['rejected_frames'] + 1)
        self.assertEqual(len(service.published), reports)

    def test_status_requires_foreground_opt_in_and_camera_ownership(self):
        status = dict(visible=True, active=True, touching=True,
                      perception=dict(enabled=True, active=True), camera=dict(open=False))
        self.assertEqual(vision.controls_from_status(status),
                         dict(touching=True, session=False, foreground=True, enabled=True))
        self.assertFalse(vision.controls_from_status({})['enabled'])
        status['voice_state']='speaking'
        self.assertTrue(vision.controls_from_status(status)['session'])
        status['voice_ambient']=True
        self.assertFalse(vision.controls_from_status(status)['session'])
        status['settings']={'open':True}
        self.assertTrue(vision.controls_from_status(status)['session'])
        with self.assertRaises(ValueError): vision.controls_from_status({'camera': None})

    def test_queue_keeps_newest_and_rejects_truncated_tail(self):
        class Queue:
            def __init__(self, packets): self.packets = iter(packets)
            def recvmsg(self, size):
                try: payload, flags = next(self.packets)
                except StopIteration: raise BlockingIOError
                return payload, [], flags, None
        self.assertEqual(vision.newest_frame(Queue([(b'old', 0), (b'fresh', 0)])), b'fresh')
        self.assertIsNone(vision.newest_frame(Queue([(b'old', 0), (b'partial', socket.MSG_TRUNC)])))

    def test_normalized_boxes_clip_to_display(self):
        target = vision.Detectors.target('hand', [-20, 100, 100, 300], .8, 240, 320)
        self.assertEqual(target['box'], [0., .3125, 1/3, .6875])

    def test_evaluation_factory_handles_live_worker_ticks_and_generation_reset(self):
        with tempfile.TemporaryDirectory() as directory:
            service=vision.VisionService(directory,directory,detector_factory=lambda _:Detector(),
                                         attention_factory=lambda:ReferenceAttention('tracking'))
            try:
                service.detectors.detect=lambda _: [{'kind':'face','box':[.2,.1,.2,.3],'confidence':.9}]
                status=dict(visible=True,active=True,touching=False,voice_state='idle',interaction_revision=0,
                            perception=dict(enabled=True,active=True,generation=1))
                service.body_status(status)
                self.assertTrue(service.process(self.packet(),time.monotonic())['active'])
                self.assertTrue(service.attention.tick(time.monotonic())['active'])
                status.update(interaction_revision=1,interaction_at=time.monotonic())
                service.body_status(status)
                self.assertFalse(service.attention.tick(time.monotonic())['active'])
                status['perception']['generation']=2;service.body_status(status)
                self.assertEqual('tracking',service.attention.mode)
                self.assertIsNone(service.last_frame_at)
                self.assertFalse(service.attention.tick(time.monotonic())['active'])
            finally:service.close()


if __name__ == '__main__': unittest.main()
