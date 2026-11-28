#!/usr/bin/env python3
import copy
from datetime import datetime
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
from zoneinfo import ZoneInfo

from continuity import Character, Store, load_profile, new_state, validate_state

ROOT = Path(__file__).resolve().parent
PROFILE = load_profile(ROOT/'personality.json')
NOW = datetime(2026, 11, 26, 14, tzinfo=ZoneInfo('America/New_York')).timestamp()
IDENTITY = '00000000-0000-4000-8000-000000000001'


def gesture(character, kind, now, duration=2, source='evdev'):
    character.interaction({'event': 'contact', 'x': 300, 'y': 100, 'source': source}, now-duration)
    character.interaction({'event': kind, 'duration': duration, 'x': 300, 'y': 100,
                           'travel': 200 if kind == 'stroke' else 0, 'source': source}, now)


class ModelTests(unittest.TestCase):
    def character(self):
        return Character(PROFILE, new_state(NOW, IDENTITY), NOW, seed=4)

    def test_familiarity_and_preferences_survive_absence(self):
        c = self.character()
        for i in range(30):
            gesture(c, 'stroke', NOW+3+i*3)
        familiarity = c.familiarity()
        self.assertGreater(familiarity, 0)
        self.assertEqual(c.preferences()['favorite'], 'stroke')
        before = copy.deepcopy(c.state['preferences'])
        c.advance(NOW+4*86400)
        self.assertEqual(c.familiarity(), familiarity)
        self.assertEqual(c.state['preferences'], before)
        self.assertEqual(c.mood(NOW+4*86400), 'resting')
        self.assertGreater(c.state['energy'], .85)
        self.assertGreater(c.state['comfort'], .6)
        restored = Character(PROFILE, c.state, NOW+4*86400, seed=5)
        self.assertEqual(restored.state['id'], IDENTITY)
        self.assertEqual(restored.familiarity(), familiarity)

    def test_noise_control_and_rate_limit(self):
        c = self.character()
        gesture(c, 'stroke', NOW+2, source='control')
        self.assertEqual(c.state['counts']['stroke'], 0)
        gesture(c, 'tap', NOW+3, duration=.01)
        self.assertEqual(c.state['counts']['tap'], 0)
        gesture(c, 'tap', NOW+4, duration=.08)
        learned = c.state['meaningful_seconds']
        for i in range(10):
            gesture(c, 'tap', NOW+4.1+i*.05, duration=.04)
        self.assertEqual(c.state['meaningful_seconds'], learned)
        for value in (float('nan'), float('inf'), 'invalid'):
            self.assertFalse(c.interaction({'event': 'hold', 'source': 'evdev', 'duration': value}, NOW+8))

    def test_qt_touch_has_physical_gesture_semantics(self):
        pi, phone = self.character(), self.character()
        gesture(pi, 'stroke', NOW+3)
        gesture(phone, 'stroke', NOW+3, source='qt-touch')
        self.assertEqual(phone.state, pi.state)

    def test_return_welcome_is_touch_driven_and_bounded(self):
        c = self.character()
        gesture(c, 'tap', NOW+1, duration=.1)
        self.assertIsNone(c.intent(NOW+3))
        intent = c.intent(NOW+4.2)
        self.assertEqual(intent['kind'], 'welcome')
        c.accepted(intent, NOW+4.2)
        self.assertIsNone(c.pending_welcome)
        c.advance(NOW+400)
        self.assertIsNone(c.pending_welcome)  # Passage of time does not invent someone's return.
        gesture(c, 'hold', NOW+402, duration=1)
        self.assertIsNotNone(c.pending_welcome)
        c.advance(NOW+430)
        self.assertIsNone(c.pending_welcome)

    def test_quiet_hours_and_quiet_command(self):
        c = self.character()
        late = datetime(2026, 11, 26, 23, tzinfo=ZoneInfo('America/New_York')).timestamp()
        c.next_cue = late-1
        self.assertTrue(c.quiet_hours(late))
        self.assertIsNone(c.intent(late))
        c.state['quiet_until'] = NOW+100
        c.next_cue = NOW
        self.assertIsNone(c.intent(NOW+30))
        self.assertEqual(c.state['meaningful_seconds'], 0)

    def test_initiative_does_not_reward_itself_or_escalate(self):
        c = self.character()
        c.next_cue = NOW+15
        first = c.intent(NOW+20)
        self.assertEqual(first['kind'], 'curious_peek')
        c.accepted(first, NOW+20)
        restored = Character(PROFILE, c.state, NOW+21)
        self.assertEqual(restored.last_decision, c.last_decision)
        self.assertEqual(c.state['last_interaction'], 0)
        self.assertEqual(c.familiarity(), 0)
        c.next_cue = NOW+100
        rest = c.intent(NOW+110)
        self.assertEqual(rest['kind'], 'resting_peek')
        c.accepted(rest, NOW+110)
        self.assertGreater(c.next_cue-(NOW+110), 200)
        self.assertNotIn('sad', rest['command'])

    def test_memories_bounded_and_clock_rollback_safe(self):
        c = self.character()
        for i in range(100):
            gesture(c, 'hold', NOW+4+i*3)
        self.assertEqual(len(c.state['recent']), 24)
        self.assertEqual(c.state['encounters'], 1)
        familiar = c.familiarity()
        c.advance(NOW-86400)
        self.assertEqual(c.familiarity(), familiar)
        self.assertGreaterEqual(c.quiet_seconds(NOW-86400), 0)
        validate_state(c.state)

    def test_learning_changes_visible_baseline(self):
        c = self.character()
        c.state['meaningful_seconds'] = 1000
        c.state['last_contact'] = NOW+999
        c.advance(NOW+1000)
        self.assertEqual(c.baseline(NOW+1000), 'content')

    def test_preferences_can_change_with_new_experiences(self):
        c = self.character()
        for i in range(300):
            gesture(c, 'stroke', NOW+3+i*3)
        self.assertEqual(c.preferences()['favorite'], 'stroke')
        for i in range(200):
            gesture(c, 'double_tap', NOW+1000+i*3, duration=.1)
        self.assertEqual(c.preferences()['favorite'], 'play')
        self.assertLessEqual(sum(c.state['preferences'].values()), 39.00001)

    def test_actual_double_tap_pair_learns_play_without_double_reward(self):
        c = self.character()
        gesture(c, 'tap', NOW+1, duration=.08)
        familiar = c.state['meaningful_seconds']
        gesture(c, 'double_tap', NOW+1.2, duration=.08)
        self.assertGreater(c.state['preferences']['play'], 3)
        self.assertEqual(c.state['meaningful_seconds'], familiar)
        evidence = c.state['preferences']['play']
        gesture(c, 'double_tap', NOW+1.4, duration=.08)
        self.assertEqual(c.state['preferences']['play'], evidence)


class StorageTests(unittest.TestCase):
    def test_roundtrip_recovery_and_permissions(self):
        with tempfile.TemporaryDirectory() as directory:
            store = Store(directory)
            state = store.load(NOW)
            store.save(state)
            state['counts']['hold'] = 2
            store.save(state)
            self.assertEqual(Store(directory).load(NOW)['counts']['hold'], 2)
            self.assertEqual(os.stat(store.path).st_mode & 0o777, 0o600)
            self.assertEqual(os.stat(directory).st_mode & 0o777, 0o700)
            store.path.write_text('{truncated')
            restored = Store(directory)
            self.assertEqual(restored.load(NOW)['counts']['hold'], 0)
            self.assertEqual(restored.recovery, 'recovered_backup')
            self.assertTrue((Path(directory)/'state.corrupt.json').exists())

    def test_atomic_write_failure_preserves_primary(self):
        with tempfile.TemporaryDirectory() as directory:
            store = Store(directory)
            state = new_state(NOW)
            store.save(state)
            original = store.path.read_bytes()
            state['counts']['tap'] = 99
            replace = os.replace

            def fail_primary(source, destination):
                if Path(destination) == store.path:
                    raise OSError('Simulated interrupted replacement')
                return replace(source, destination)

            with patch('continuity.os.replace', side_effect=fail_primary):
                with self.assertRaises(OSError):
                    store.save(state)
            self.assertEqual(store.path.read_bytes(), original)


class ServiceTests(unittest.TestCase):
    def test_protocol_persistence_and_body_suggestions(self):
        with tempfile.TemporaryDirectory(prefix='pip-test-') as directory:
            directory = Path(directory)
            body_path, mind_path = directory/'body.sock', directory/'mind.sock'
            body = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
            body.bind(str(body_path))
            body.settimeout(.1)
            done = threading.Event()
            commands = []

            def serve_body():
                while not done.is_set():
                    try:
                        data, peer = body.recvfrom(8192)
                    except socket.timeout:
                        continue
                    commands.append(data.decode())
                    response = {'ok': True, 'touching': False} if data == b'status' else {'ok': True, 'accepted': True}
                    try:
                        body.sendto(json.dumps(response).encode(), peer)
                    except OSError:
                        pass

            thread = threading.Thread(target=serve_body)
            thread.start()
            profile = copy.deepcopy(PROFILE)
            profile['quiet_hours'] = {'start': '00:00', 'end': '00:00'}
            for key in profile['timing']:
                if 'peek_' in key:
                    profile['timing'][key] = 1
            profile_path = directory/'profile.json'
            profile_path.write_text(json.dumps(profile))
            state_dir = directory/'state'
            store = Store(state_dir)
            old = new_state(time.time()-1000, IDENTITY)
            old['last_contact'] = time.time()-20
            store.save(old)
            process = subprocess.Popen([sys.executable, str(ROOT/'mind.py'), '--profile', str(profile_path),
                                        '--state-dir', str(state_dir), '--socket', str(mind_path),
                                        '--body-socket', str(body_path)], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
            try:
                until = time.monotonic()+5
                while not mind_path.exists() and process.poll() is None and time.monotonic() < until:
                    time.sleep(.02)
                self.assertIsNone(process.poll(), process.stderr.read() if process.poll() is not None else '')
                client = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
                client.bind(str(directory/'client.sock'))
                client.settimeout(3)

                def request(command, **values):
                    client.sendto(json.dumps({'command': command, **values}).encode(), str(mind_path))
                    return json.loads(client.recv(65536))

                time.sleep(1.4)
                self.assertTrue(any(c.startswith('offer ') for c in commands))
                attention = request('attention')['attention']
                self.assertTrue(attention['available'])
                self.assertFalse(attention['simulated'])
                self.assertFalse(request('observe', observation={'source': 'fake', 'kind': 'light',
                    'at': time.time(), 'confidence': 1, 'value': .5, 'simulated': True})['ok'])
                self.assertTrue(request('observe', observation={'source': 'ambient', 'kind': 'light',
                    'at': time.time(), 'confidence': 1, 'value': .2})['ok'])
                self.assertEqual(request('attention')['attention']['perception']['ambient']['value'], .2)
                for source in ('control', 'evdev'):
                    for event in ('contact', 'stroke'):
                        client.sendto(json.dumps({'event': event, 'duration': 2, 'source': source,
                                                 'x': 300, 'y': 100, 'travel': 300}).encode(), str(mind_path))
                memory = request('memory')
                self.assertEqual(memory['counts']['stroke'], 1)
                self.assertEqual(memory['identity'], IDENTITY)
                self.assertFalse(request('quiet', minutes=0)['ok'])
                self.assertTrue(request('quiet', minutes=30)['ok'])
                self.assertGreater(request('status')['continuity']['quiet_until'], time.time())
                self.assertTrue(request('resume')['ok'])
                self.assertTrue(request('flush')['ok'])
                self.assertTrue(request('trace')['trace'])
                request('stop')
                self.assertEqual(process.wait(timeout=5), 0)
                self.assertEqual(Store(state_dir).load(time.time())['counts']['stroke'], 1)
                self.assertFalse(Store(state_dir).load(time.time())['attention']['simulated'])
                self.assertFalse(mind_path.exists())
                client.close()
            finally:
                if process.poll() is None:
                    process.terminate()
                    process.wait(timeout=5)
                process.stderr.close()
                done.set()
                thread.join(timeout=2)
                body.close()


if __name__ == '__main__':
    unittest.main(verbosity=2)
