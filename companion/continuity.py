"""Local character model and durable storage, independent of rendering and any LLM."""
import copy
from datetime import datetime
import json
import math
import os
from pathlib import Path
import random
import uuid
from zoneinfo import ZoneInfo

GESTURES = ('tap', 'double_tap', 'stroke', 'hold')


def clamp(value, low=0.0, high=1.0):
    return max(low, min(high, value))


def load_profile(path):
    profile = json.loads(Path(path).read_text())
    name = profile['name']
    if not isinstance(name, str) or not 1 <= len(name) <= 40:
        raise ValueError('Name must be a short string')
    ZoneInfo(profile['timezone'])
    for key in ('curiosity', 'playfulness', 'gentleness'):
        value = profile['traits'][key]
        if not isinstance(value, (float, int)) or not math.isfinite(value) or not 0 <= value <= 1:
            raise ValueError('Temperament values must be finite numbers in 0..1')
    for value in profile['timing'].values():
        if not isinstance(value, (float, int)) or not math.isfinite(value) or not 1 <= value <= 86400:
            raise ValueError('Timing values must be finite seconds in 1..86400')
    for prefix in ('awake', 'resting'):
        if profile['timing'][f'{prefix}_peek_min_seconds'] > profile['timing'][f'{prefix}_peek_max_seconds']:
            raise ValueError('Peek interval minimum exceeds maximum')
    for clock in profile['quiet_hours'].values():
        if datetime.strptime(clock, '%H:%M').strftime('%H:%M') != clock:
            raise ValueError('Quiet hours must use zero-padded HH:MM')
    for value in profile['learning'].values():
        if not isinstance(value, (float, int)) or not math.isfinite(value) or value <= 0:
            raise ValueError('Learning constants must be positive finite numbers')
    return profile


def new_state(now, identity=None):
    from development import neutral
    return {
        'development': neutral(),
        'version': 1, 'id': identity or str(uuid.uuid4()), 'created_at': now, 'saved_at': now,
        'last_contact': 0, 'last_interaction': 0, 'last_learn': 0, 'last_encounter': 0,
        'last_learning_gesture': '',
        'encounters': 0, 'meaningful_seconds': 0.0,
        'comfort': .66, 'energy': .8, 'interest': .45,
        'preferences': {'stroke': 3.0, 'hold': 3.0, 'play': 3.0},
        'counts': {gesture: 0 for gesture in GESTURES},
        'last_region': [0.0, 0.0], 'recent': [], 'quiet_until': 0,
        'initiatives': 0, 'last_initiative': 0,
        'last_decision': {'kind': 'settle', 'reason': 'Starting a new local character.'},
    }


def validate_state(state):
    if not isinstance(state, dict) or state.get('version') != 1:
        raise ValueError('Unsupported continuity state version')
    uuid.UUID(state['id'])
    state.setdefault('last_learning_gesture', '')
    if state['last_learning_gesture'] not in ('', *GESTURES):
        raise ValueError('Invalid last learned gesture')
    state.setdefault('last_decision', {'kind': 'settle', 'reason': 'Resuming remembered state.'})
    if (not isinstance(state['last_decision'], dict) or
        any(not isinstance(state['last_decision'].get(k), str) or len(state['last_decision'][k]) > limit
            for k, limit in (('kind', 64), ('reason', 256)))):
        raise ValueError('Invalid remembered decision')
    for key in ('created_at', 'saved_at', 'last_contact', 'last_interaction', 'last_learn',
                'last_encounter', 'meaningful_seconds', 'quiet_until', 'last_initiative'):
        value = state[key]
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
            raise ValueError(f'Invalid state field: {key}')
    for key in ('comfort', 'energy', 'interest'):
        if not isinstance(state[key], (int, float)) or not math.isfinite(state[key]) or not 0 <= state[key] <= 1:
            raise ValueError('Invalid affect value')
    for key in ('encounters', 'initiatives'):
        if type(state[key]) is not int or state[key] < 0:
            raise ValueError('Invalid counter')
    for key in GESTURES:
        if type(state['counts'][key]) is not int or state['counts'][key] < 0:
            raise ValueError('Invalid interaction count')
    for key in ('stroke', 'hold', 'play'):
        value = state['preferences'][key]
        if not isinstance(value, (int, float)) or not math.isfinite(value) or value < 3:
            raise ValueError('Invalid preference evidence')
    if len(state['last_region']) != 2 or any(not isinstance(v, (int, float)) or not math.isfinite(v) or abs(v) > 1 for v in state['last_region']):
        raise ValueError('Invalid remembered touch region')
    if not isinstance(state['recent'], list) or len(state['recent']) > 24:
        raise ValueError('Invalid recent-encounter memory')
    for memory in state['recent']:
        if memory.get('gesture') not in GESTURES or memory.get('source') != 'local_touch':
            raise ValueError('Invalid encounter memory')
        if not isinstance(memory.get('at'), (int, float)) or not math.isfinite(memory['at']) or memory['at'] < 0:
            raise ValueError('Invalid encounter timestamp')
        if not isinstance(memory.get('seconds'), (int, float)) or not math.isfinite(memory['seconds']) or not 0 <= memory['seconds'] <= 3600:
            raise ValueError('Invalid encounter duration')
    if state.get('attention') is not None:
        from activity import validate_persistent
        state['attention'] = validate_persistent(state['attention'])
    from development import validate
    development = validate(state.get('development'))
    if state.get('development') != development:
        state['development'] = development
    return state


class Store:
    """Atomic snapshots with a last-good backup and bounded human-readable journal."""
    def __init__(self, directory):
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        os.chmod(self.directory, 0o700)
        self.path = self.directory/'state.json'
        self.backup = self.directory/'state.json.bak'
        self.recovery = 'new'

    @staticmethod
    def _read(path):
        return validate_state(json.loads(path.read_text()))

    def load(self, now):
        try:
            state = self._read(self.path)
            self.recovery = 'loaded'
            return state
        except FileNotFoundError:
            pass
        except (ValueError, KeyError, TypeError, OverflowError):
            # Preserve one damaged primary for inspection without unbounded accumulation.
            os.replace(self.path, self.directory/'state.corrupt.json')
        try:
            state = self._read(self.backup)
        except (FileNotFoundError, ValueError, KeyError, TypeError, OverflowError):
            self.recovery = 'new' if not (self.directory/'state.corrupt.json').exists() else 'fresh_after_corruption'
            return new_state(now)
        self.recovery = 'recovered_backup'
        self.save(state, backup=False)
        return state

    def _atomic(self, path, data):
        temporary = path.with_name(path.name+'.new')
        fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, 'wb') as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temporary, 0o600)
        os.replace(temporary, path)
        directory_fd = os.open(self.directory, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(directory_fd)
        finally:
            os.close(directory_fd)

    def save(self, state, backup=True):
        validate_state(state)
        if backup and self.path.exists():
            try:
                self._read(self.path)
            except (ValueError, KeyError, TypeError, OverflowError):
                pass
            else:
                self._atomic(self.backup, self.path.read_bytes())
        self._atomic(self.path, (json.dumps(state, indent=2, allow_nan=False)+'\n').encode())

    def journal(self, entry):
        path = self.directory/'events.jsonl'
        if path.exists() and path.stat().st_size > 131072:
            os.replace(path, self.directory/'events.previous.jsonl')
        fd = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
        with os.fdopen(fd, 'a') as stream:
            stream.write(json.dumps(entry, allow_nan=False)+'\n')


class Character:
    def __init__(self, profile, state, now, seed=None):
        self.profile = copy.deepcopy(profile)
        self.state = copy.deepcopy(validate_state(state))
        from development import Development
        self.development = Development(self.state['development'], profile['traits'])
        self.zone = ZoneInfo(profile['timezone'])
        self.rng = random.Random(seed if seed is not None else int(uuid.UUID(state['id'])))
        self.touching = False
        self.pending_welcome = None
        self.notes = []
        self.last_decision = copy.deepcopy(self.state['last_decision'])
        self.next_cue = now + self._interval(False)
        self.last_attempt = 0
        self.dirty = False
        self.advance(now)
        self.next_cue = now+self._interval(self.mood(now) == 'resting')

    def _interval(self, resting):
        timing = self.profile['timing']
        prefix = 'resting' if resting else 'awake'
        interval = self.rng.uniform(timing[f'{prefix}_peek_min_seconds'], timing[f'{prefix}_peek_max_seconds'])
        return interval * (1.25 - .5*self.profile['traits']['curiosity']) * (1+.2*self.profile['traits']['gentleness'])

    def quiet_seconds(self, now):
        return max(0, now - (self.state['last_contact'] or self.state['created_at']))

    def quiet_hours(self, now):
        local = datetime.fromtimestamp(now, self.zone).strftime('%H:%M')
        start, end = self.profile['quiet_hours']['start'], self.profile['quiet_hours']['end']
        if start == end:
            return False
        return start <= local < end if start < end else local >= start or local < end

    def advance(self, now):
        state = self.state
        dt = clamp(now-state['saved_at'], 0, 7*86400)
        resting = self.quiet_seconds(now) >= self.profile['timing']['settle_after_seconds']
        for key, target, tau in (('comfort', .66+.08*self.familiarity(), 240), ('interest', .45, 100),
                                 ('energy', .9 if resting else .72, 600)):
            state[key] = target + (state[key]-target)*math.exp(-dt/tau)
        state['saved_at'] = max(now, state['saved_at'])
        if self.pending_welcome and now > self.pending_welcome['until']:
            self.pending_welcome = None

    def familiarity(self):
        return 1-math.exp(-self.state['meaningful_seconds']/self.profile['learning']['familiarity_seconds_scale'])

    def preferences(self):
        evidence = self.state['preferences']
        total = sum(evidence.values())
        result = {key: value/total for key, value in evidence.items()}
        confidence = min(1, (total-9)/20)
        best = max(result, key=result.get)
        return {'weights': result, 'confidence': confidence,
                'favorite': best if confidence >= .12 and result[best] > .4 else 'still_learning'}

    def mood(self, now):
        if self.touching:
            return 'engaged'
        if self.quiet_seconds(now) >= self.profile['timing']['settle_after_seconds'] or (self.quiet_hours(now) and self.quiet_seconds(now) > 30):
            return 'resting'
        if self.state['comfort'] > .72:
            return 'content'
        if self.state['interest'] > .6:
            return 'curious'
        return 'peaceful'

    def baseline(self, now):
        mood = self.mood(now)
        return 'sleepy' if mood == 'resting' else 'content' if self.state['comfort'] > .72-.09*self.familiarity() else 'neutral'

    def note(self, now, kind, reason, **facts):
        self.notes.append({'at': now, 'kind': kind, 'reason': reason, **facts})
        self.notes = self.notes[-64:]

    def interaction(self, event, now):
        if event.get('source') not in ('evdev', 'qt-touch'):
            return False
        kind = event.get('event')
        if kind not in (*GESTURES, 'contact'):
            return False
        values = [event.get(key, 0) for key in ('duration', 'x', 'y', 'travel')]
        if not all(isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) for v in values):
            return False
        self.advance(now)
        state = self.state
        previous = state['last_interaction']
        gap = max(0, now-previous) if previous else None
        state['last_contact'] = now
        self.dirty = True
        if kind == 'contact':
            self.touching = True
            state['interest'] = max(.58, state['interest'])
            if previous == 0 or gap >= self.profile['timing']['return_after_seconds']:
                self.pending_welcome = {'not_before': now+3, 'until': now+22,
                                        'reason': 'First encounter.' if previous == 0 else 'Touch returned after a quiet interval.'}
            return True
        self.touching = False
        duration = clamp(values[0], 0, 3600)
        if duration < .035:
            return True
        if previous == 0 or gap >= self.profile['timing']['encounter_gap_seconds']:
            state['encounters'] += 1
            state['last_encounter'] = now
        state['last_interaction'] = now
        state['counts'][kind] += 1
        state['last_region'] = [.75*old+.25*new for old, new in zip(state['last_region'],
            (clamp((values[1]-240)/240, -1, 1), clamp((values[2]-160)/160, -1, 1)))]
        memory = {'at': now, 'gesture': kind, 'seconds': round(duration, 3), 'source': 'local_touch'}
        state['recent'] = (state['recent']+[memory])[-24:]
        elapsed = now-state['last_learn']
        paired_play = kind == 'double_tap' and state['last_learning_gesture'] == 'tap' and 0 <= elapsed <= .6
        if elapsed >= self.profile['learning']['minimum_interval_seconds'] or paired_play:
            if not paired_play:
                state['last_learn'] = now
                state['meaningful_seconds'] += min(4, duration+.3)
            if self.development.touch(event):
                self.dirty = True
            state['last_learning_gesture'] = kind
            state['interest'] = clamp(state['interest'] + (.12 if kind in ('tap', 'double_tap') else .04))
            if kind in ('stroke', 'hold'):
                quality = clamp(duration/2, .2, 1)
                state['preferences'][kind] += quality
                state['comfort'] = clamp(state['comfort']+.07*quality)
            elif kind == 'double_tap':
                state['preferences']['play'] += .5
                state['energy'] = clamp(state['energy']-.015)
            evidence = sum(state['preferences'].values())-9
            if evidence > 30:
                state['preferences'] = {key: 3+(value-3)*30/evidence
                                        for key, value in state['preferences'].items()}
        if self.pending_welcome:
            self.pending_welcome['not_before'] = now+3.1
        self.next_cue = now+self._interval(False)
        self.note(now, 'interaction', 'A completed local touch gesture.', gesture=kind, seconds=round(duration, 3))
        return True

    def intent(self, now):
        self.advance(now)
        if self.touching or now < self.state['quiet_until'] or now-self.last_attempt < 1:
            return None
        if self.pending_welcome and now >= self.pending_welcome['not_before']:
            self.last_attempt = now
            return {'kind': 'welcome', 'command': 'offer greeting', 'reason': self.pending_welcome['reason']}
        if now < self.next_cue or self.quiet_hours(now) or self.quiet_seconds(now) < 12:
            return None
        self.last_attempt = now
        resting = self.mood(now) == 'resting'
        favorite = self.preferences()['favorite']
        playful = (not resting and favorite == 'play' and self.state['energy'] > .5 and
                   self.rng.random() < .25+.6*self.profile['traits']['playfulness'])
        savor = not resting and favorite in ('stroke', 'hold') and self.state['comfort'] > .68
        name = 'playful' if playful else 'content' if savor else 'curious'
        duration = 1.3 if resting else 1.7+.5*self.profile['traits']['gentleness']
        amplitude = .22+.2*(1-self.profile['traits']['gentleness'])
        habit = -amplitude if int(uuid.UUID(self.state['id'])) % 2 else amplitude
        x = clamp(self.state['last_region'][0], -.65, .65) if self.rng.random() < .55 and self.state['recent'] else habit
        y = -.12 if resting else -.2
        return {'kind': 'resting_peek' if resting else 'playful_invitation' if playful else 'savor' if savor else 'curious_peek',
                'command': f'offer {name} {duration} {x:.3f} {y}',
                'reason': 'A brief, quiet look around while resting.' if resting else
                          'A short invitation shaped by a learned preference for playful touches.' if playful else
                          'Settling into a gentler expression associated with familiar touch patterns.' if savor else
                          'Curiosity after a quiet spell; no response is required.'}

    def accepted(self, intent, now):
        self.state['initiatives'] += 1
        self.state['last_initiative'] = now
        self.last_decision = {key: intent[key] for key in ('kind', 'reason')}
        self.state['last_decision'] = copy.deepcopy(self.last_decision)
        if intent['kind'] == 'welcome':
            self.pending_welcome = None
        self.next_cue = now+self._interval(self.mood(now) == 'resting')
        self.note(now, 'initiative', intent['reason'], action=intent['kind'])
        self.dirty = True

    def context(self, now):
        self.advance(now)
        return {
            'name': self.profile['name'], 'identity': self.state['id'],
            'temperament': self.profile['description'], 'traits': self.profile['traits'],
            'mood': self.mood(now), 'baseline': self.baseline(now),
            'affect': {key: round(self.state[key], 4) for key in ('comfort', 'energy', 'interest')},
            'familiarity': round(self.familiarity(), 4), 'encounters': self.state['encounters'],
            'preferences': self.preferences(), 'quiet_seconds': round(self.quiet_seconds(now), 1),
            'quiet_hours': self.quiet_hours(now), 'quiet_until': self.state['quiet_until'],
            'touching': self.touching, 'counts': self.state['counts'],
            'recent_memories': self.state['recent'][-8:], 'initiatives': self.state['initiatives'],
            'last_decision': self.last_decision, 'next_possible_initiative_in': max(0, round(self.next_cue-now, 1)),
            'memory_scope': 'Local touch patterns; no person recognition, microphone, camera, or conversation memory.',
        }
