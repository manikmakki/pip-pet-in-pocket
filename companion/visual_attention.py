"""Bounded anonymous visual tracking and local, model-independent attention.

Boxes are display-oriented normalized (left, top, width, height), supplied by
the camera adapter. No images, files, hardware, network, or wall clock enter
this module. Track IDs only associate nearby detections across brief occlusion;
they are neither identities nor persistent state. Apparent growth is a visual
cue, not evidence of touch, intent, distance, or mutual eye contact.
"""

import copy
import math


def _number(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError('Expected a finite number')
    value = float(value)
    if not math.isfinite(value):
        raise ValueError('Expected a finite number')
    return value


def _center(box):
    return (box[0] + box[2] / 2, box[1] + box[3] / 2)


def _iou(a, b):
    width = max(0., min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0]))
    height = max(0., min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1]))
    intersection = width * height
    return intersection / max(1e-9, a[2] * a[3] + b[2] * b[3] - intersection)


class ArrivalVoice:
    """Anonymous arrival evidence; gaps/ownership changes are never absence.

    Does not change gaze or identify a person. A consumed offer is never retried.
    """
    ABSENCE = 10.
    CONFIRM = 1.
    COOLDOWN = 120.

    def __init__(self):
        self.sequence=0;self.last_offer=None
        self.reset()

    def reset(self):
        self.last_frame=None;self.empty_since=None;self.face_since=None
        self.armed=False;self.pending=False

    def observe(self, at, faces, hands, command, now, allowed=True):
        if (not allowed or type(faces) is not int or type(hands) is not int or
                not 0<=faces<=8 or not 0<=hands<=8):
            self.reset();return None
        try:at=_number(at);now=_number(now)
        except ValueError:
            self.reset();return None
        if not 0<=now-at<=1 or (self.last_frame is not None and at<=self.last_frame):
            self.reset();return None
        if self.last_frame is not None and at-self.last_frame>1:
            self.reset()
        self.last_frame=at
        if not faces:
            self.face_since=None;self.pending=False
            if self.empty_since is None:self.empty_since=at
            if at-self.empty_since>=self.ABSENCE:self.armed=True
            return None
        self.empty_since=None
        if self.face_since is None:
            self.face_since=at;self.pending=self.armed;self.armed=False
        if not self.pending:return None
        # A hand or a different behavior consumes the opportunity quietly.
        if hands or now-self.face_since>2.:
            self.pending=False;return None
        if (at-self.face_since>=self.CONFIRM and command.get('active') is True and
                command.get('kind')=='face' and command.get('state')=='attend'):
            self.pending=False
            if self.last_offer is not None and now-self.last_offer<self.COOLDOWN:return None
            self.last_offer=now;self.sequence+=1
            return {'event_id':'arrival-'+str(self.sequence),'triggered_at':now}
        return None


class VisualAttention:
    """Call update(frame, now) on new observations and tick(now) between them.

    Times share an explicit monotonic or epoch clock. Invalid/stale frames are
    ignored; tick still expires their previous observations. Controls always
    take precedence, even when the frame is invalid. ``active=False`` releases
    the renderer's visual lease, so ordinary idle/physical behavior can resume.
    No output can activate a microphone, model request, or physical interaction.
    """

    FRAME_STALE = 1.0
    OCCLUSION = .6
    TRACK_TTL = 1.6
    FACE_DWELL = 2.6
    FACE_RETURN_DWELL = 1.2
    MAX_TRACKS = 8
    MAX_DETECTIONS = 24
    MIN_CONFIDENCE = .55

    def __init__(self):
        self.tracks = {}
        self._next_id = 1
        self._last_frame = None
        self._clock = None
        self._attention_at = None
        self._selected = None
        self._selected_at = 0.
        self._dwell_until = 0.
        self._break_until = 0.
        self._return_id = None
        self._returning = False
        self._previous_face = None
        self._resume_pending = False
        self._last_gaze = [0., 0.]
        self._available = False
        self._hand_blocked = False
        self._quiet_until = 0.
        self.last_error = None

    def clear(self):
        """Forget current sensing without reusing already-issued track IDs."""
        self.tracks.clear()
        self._selected = self._return_id = self._previous_face = None
        self._returning = False
        self._resume_pending = False
        self._break_until = 0.
        self._last_frame = None
        self._available = False
        self._last_gaze = [0., 0.]
        self._hand_blocked = False
        self._quiet_until = 0.

    def interrupt(self):
        """End this reach on deliberate interaction; rearm after hand absence."""
        self._hand_blocked = True
        self._selected = self._return_id = None
        self._break_until = 0.
        self._quiet_until = 0.

    def _now(self, now):
        now = _number(now)
        if self._clock is not None and now < self._clock:
            raise ValueError('Attention clock must not move backwards')
        self._clock = now
        return now

    @staticmethod
    def _control(touching, session, foreground, enabled):
        return bool(touching or session or not foreground or not enabled)

    def _frame(self, observation, now):
        if not isinstance(observation, dict):
            raise ValueError('Observation must be an object')
        stamp = _number(observation.get('at'))
        if stamp > now + .1 or now - stamp > self.FRAME_STALE:
            raise ValueError('Stale or future visual observation')
        if self._last_frame is not None and stamp <= self._last_frame:
            raise ValueError('Out-of-order visual observation')
        if type(observation.get('available')) is not bool:
            raise ValueError('Availability must be boolean')
        if not observation['available']:
            return stamp, False, []
        raw = observation.get('targets')
        if not isinstance(raw, list) or len(raw) > self.MAX_DETECTIONS:
            raise ValueError('Targets must be a bounded list')
        detections = []
        for target in raw:
            if not isinstance(target, dict) or target.get('kind') not in ('face', 'hand'):
                continue
            try:
                confidence = _number(target.get('confidence'))
                box = target.get('box')
                if not isinstance(box, (list, tuple)) or len(box) != 4:
                    continue
                box = [_number(value) for value in box]
                x, y, width, height = box
                if (not self.MIN_CONFIDENCE <= confidence <= 1 or min(x, y) < 0
                        or min(width, height) <= 0 or x + width > 1.000001
                        or y + height > 1.000001):
                    continue
            except (ValueError, TypeError):
                continue
            detections.append({'kind': target['kind'], 'box': box,
                               'confidence': confidence})
        detections.sort(key=lambda d: (-d['confidence'], d['kind'], d['box']))
        return stamp, True, detections[:self.MAX_TRACKS]

    def update(self, observation, now, *, touching=False, session=False,
               foreground=True, enabled=True):
        now = self._now(now)
        if self._control(touching, session, foreground, enabled):
            return self.tick(now, touching=touching, session=session,
                             foreground=foreground, enabled=enabled)
        try:
            stamp, available, detections = self._frame(observation, now)
        except (ValueError, TypeError, OverflowError) as error:
            self.last_error = str(error)
            return self.tick(now)
        if not available:
            self.clear()
            self._last_frame = stamp
            return self._command(now, 'unavailable')
        self.last_error = None
        self._available = True
        self._last_frame = stamp
        self._expire(now)
        self._associate(detections, stamp)
        if not any(d['kind'] == 'hand' for d in detections):
            self._hand_blocked = False
        return self.tick(now)

    def _expire(self, now):
        for identifier in list(self.tracks):
            if now - self.tracks[identifier]['last_seen'] > self.TRACK_TTL:
                del self.tracks[identifier]

    def _associate(self, detections, stamp):
        # Globally sorted geometric matches keep detection order from choosing
        # which track wins. Crossing/long occlusion can still lose association;
        # we deliberately have no biometric descriptors to resolve that case.
        candidates = []
        for identifier, track in self.tracks.items():
            for index, detection in enumerate(detections):
                if track['kind'] != detection['kind']:
                    continue
                distance = math.dist(_center(track['raw_box']), _center(detection['box']))
                overlap = _iou(track['raw_box'], detection['box'])
                if distance <= .24 or overlap >= .1:
                    candidates.append((distance - overlap * .15, identifier, index))
        matched_tracks, matched_detections = set(), set()
        for _, identifier, index in sorted(candidates):
            if identifier in matched_tracks or index in matched_detections:
                continue
            self._refresh(self.tracks[identifier], detections[index], stamp)
            matched_tracks.add(identifier)
            matched_detections.add(index)
        for index, detection in enumerate(detections):
            if index in matched_detections or len(self.tracks) >= self.MAX_TRACKS:
                continue
            identifier = self._next_id
            self._next_id += 1
            self.tracks[identifier] = dict(detection, id=identifier,
                box=list(detection['box']), raw_box=list(detection['box']),
                first_seen=stamp, last_seen=stamp, motion=0., growth=0.,
                approaching=False, retreating=False, attended=0., cooldown=0.)

    @staticmethod
    def _refresh(track, detection, stamp):
        dt = max(.02, stamp - track['last_seen'])
        old, box = track['raw_box'], detection['box']
        distance = math.dist(_center(old), _center(box))
        growth = (box[2] * box[3] / max(1e-6, old[2] * old[3]) - 1) / dt
        # Smooth geometry in time rather than per frame, so lower sampling rates
        # do not produce a slow chase. Growth is only an approximate local cue.
        alpha = 1 - math.exp(-dt / .18)
        track['box'] = [a + alpha * (b - a) for a, b in zip(track['box'], box)]
        track['motion'] = min(1., distance / dt)
        track['growth'] = max(-4., min(4., growth))
        track['approaching'] = (track['kind'] == 'hand' and growth > .35
                                and box[2] * box[3] > .012)
        track['retreating'] = track['kind'] == 'hand' and growth < -.3
        track['raw_box'] = list(box)
        track['confidence'] = detection['confidence']
        track['last_seen'] = stamp

    def _visible(self, track, now):
        if track is None:
            return False
        # A confirmed target remains present while the next sampled frame is
        # being processed. Only a newer frame missing it establishes occlusion.
        grace = (self.FRAME_STALE if self._last_frame is not None
                 and track['last_seen'] >= self._last_frame else self.OCCLUSION)
        return now - track['last_seen'] <= grace

    def _present(self, track, now):
        return (self._visible(track, now) and self._last_frame is not None
                and track['last_seen'] >= self._last_frame)

    def _score(self, track, now):
        age = max(0., now - track['first_seen'])
        novelty = 1.2 / (1 + age / 3 + track['attended'])
        grace = self.FRAME_STALE if self._present(track, now) else self.OCCLUSION
        recent = max(0., 1 - (now - track['last_seen']) / grace)
        return recent * (novelty + min(.6, track['motion'])
                         + (.4 if track['kind'] == 'hand' else 0.)
                         + (1.5 if track['approaching'] else 0.))

    def _select(self, track, now, returning=False):
        self._selected = track['id']
        self._selected_at = now
        self._returning = returning
        self._dwell_until = now + (self.FACE_RETURN_DWELL if returning else self.FACE_DWELL)

    def _command(self, now, state, track=None, active=False, gaze=None):
        if gaze is None:
            gaze = list(self._last_gaze) if active else [0., 0.]
        return {'active': active, 'at': now, 'state': state,
                'track_id': track['id'] if track else None,
                'kind': track['kind'] if track else None,
                'gaze': [round(value, 5) for value in gaze],
                'expression': 'curious' if track and track['kind'] == 'hand' else 'neutral',
                'tilt': 0.,
                'hold_seconds': .65 if active else 0.}

    def tick(self, now, *, touching=False, session=False, foreground=True, enabled=True):
        previous_clock = self._attention_at
        now = self._now(now)
        self._attention_at = now
        if self._control(touching, session, foreground, enabled):
            # Preserve anonymous tracks through physical contact for a short
            # hand/face reacquisition, but never let them own expression/gaze.
            selected = self.tracks.get(self._selected)
            if selected and selected['kind'] == 'face':
                self._previous_face = selected['id']
            self._resume_pending = True
            self.interrupt()
            if not foreground or not enabled:
                self.clear()
            self._expire(now)
            return self._command(now, 'suppressed')
        if not self._available or self._last_frame is None or now - self._last_frame > self.FRAME_STALE:
            self.clear()
            return self._command(now, 'unavailable')
        self._expire(now)
        selected = self.tracks.get(self._selected)
        if selected is None:
            self._selected = None
        if self._resume_pending:
            self._resume_pending = False
            face = self.tracks.get(self._previous_face)
            if self._present(face, now):
                self._select(face, now, returning=True)
                selected = face
        if selected and previous_clock is not None:
            selected['attended'] += min(.2, max(0., now - previous_clock))
        visible = [track for track in self.tracks.values() if self._visible(track, now)]
        hands = [track for track in visible if self._present(track, now) and track['kind'] == 'hand'
                 and not self._hand_blocked]
        # A hand-follow episode owns attention until contact or a fresh frame
        # loses that hand. Faces, dwell timers and salience cannot pull it away.
        if selected and selected['kind'] == 'hand' and not self._present(selected, now):
            self._selected = self._return_id = None
            self._break_until = 0.
            self._quiet_until = now + 1.
            selected = None
        if hands and (selected is None or selected['kind'] != 'hand'):
            if selected and selected['kind'] == 'face':
                self._previous_face = selected['id']
            self._select(max(hands, key=lambda t: (self._score(t, now), -t['id'])), now)
            self._return_id = None
            self._break_until = 0.
            selected = self.tracks[self._selected]
        if selected and selected['kind'] == 'hand':
            return self._follow(selected, now)
        if now < self._quiet_until:
            return self._command(now, 'idle')
        if selected and not self._visible(selected, now):
            self._selected = None
            selected = None
        if selected and now >= self._dwell_until:
            selected['cooldown'] = now + 5 + min(8., selected['attended'])
            self._return_id = None if self._returning else selected['id']
            self._selected = None
            self._break_until = now + 1.1
            self._returning = False
            selected = None
        if selected is None and now < self._break_until:
            # Hands are handled above and preempt this face-only social policy.
            direction = -1 if (self._return_id or 0) % 2 else 1
            return self._command(now, 'avert', active=True, gaze=[direction * .55, .15])
        if selected is None:
            returning = self.tracks.get(self._return_id)
            self._return_id = None
            if self._present(returning, now):
                self._select(returning, now, returning=True)
                selected = returning
            else:
                eligible = [track for track in visible if track['kind'] != 'hand' and self._present(track, now)
                            and now >= track['cooldown']]
                if eligible:
                    selected = max(eligible, key=lambda t: (self._score(t, now), -t['id']))
                    self._select(selected, now)
        if selected is None:
            return self._command(now, 'idle')
        return self._follow(selected, now)

    def _follow(self, selected, now):
        cx, cy = _center(selected['box'])
        self._last_gaze = [max(-1., min(1., cx * 2 - 1)),
                           max(-1., min(1., cy * 2 - 1))]
        if not self._present(selected, now):
            state = 'occluded'
        elif self._returning:
            state = 'return_glance'
        elif selected['approaching']:
            state = 'anticipate'
        elif selected['retreating']:
            state = 'retreat'
        else:
            state = 'attend'
        return self._command(now, state, selected, True)

    def snapshot(self, now):
        """Transient derived observations; consumers decide their privacy scope."""
        now = _number(now)
        return {'available': self._available and self._last_frame is not None
                and now - self._last_frame <= self.FRAME_STALE,
                'targets': [copy.deepcopy(track) for track in self.tracks.values()
                            if now - track['last_seen'] <= self.TRACK_TTL],
                'selected': self._selected, 'last_error': self.last_error}
