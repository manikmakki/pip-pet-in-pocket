#!/usr/bin/env python3
"""Isolated live-service, environmental speech, and simulation checks."""
import json
import os
from pathlib import Path
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import Mock

from environment import Environment
from mind import environmental_reaction

ROOT = Path(__file__).resolve().parent


class LiveTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='pip-environment-')
        self.root = Path(self.temp.name)
        for name in ('mind.py', 'development.py', 'continuity.py', 'activity.py', 'independent.py', 'perception.py', 'environment.py', 'personality.json'):
            shutil.copyfile(ROOT/name, self.root/name)
        self.body_path = self.root/'face.sock'
        self.body = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        self.body.bind(str(self.body_path))
        self.body.settimeout(.05)
        self.done = threading.Event()
        self.baseline = 'auto'
        self.frames = 0
        self.thread = threading.Thread(target=self.serve_body)
        self.thread.start()
        self.client = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        self.client.bind(str(self.root/'client.sock'))
        self.client.settimeout(3)
        self.process = None

    def serve_body(self):
        while not self.done.is_set():
            try:
                data, peer = self.body.recvfrom(8192)
            except socket.timeout:
                continue
            text = data.decode()
            if text.startswith('baseline '):
                self.baseline = text.split()[1]
            self.frames += 1
            result = {'ok': True, 'accepted': True, 'touching': False, 'frames': self.frames,
                      'baseline': self.baseline, 'fps': 73.46, 'active':True, 'visible':True,
                      'voice_state':'idle','camera':{'open':False}}
            try:
                self.body.sendto(json.dumps(result).encode(), peer)
            except OSError:
                pass

    def start(self, simulation=False, environment=False):
        command = [sys.executable, str(self.root/'mind.py'), '--state-dir', str(self.root/'state'),
                   '--socket', str(self.root/'mind.sock'), '--body-socket', str(self.body_path)]
        if simulation:
            command.append('--simulation')
        if environment:
            command+=['--environment-state',str(self.root/'calibration.json')]
            if (self.root/'environment-policy.json').exists():command+=['--environment-policy',str(self.root/'environment-policy.json')]
        self.log = open(self.root/'mind.log', 'ab')
        self.process = subprocess.Popen(command, stdout=self.log, stderr=subprocess.STDOUT)
        (self.root/'mind.pid').write_text(str(self.process.pid))
        for _ in range(100):
            if (self.root/'mind.sock').exists():
                return
            if self.process.poll() is not None:
                self.fail((self.root/'mind.log').read_text())
            time.sleep(.01)
        self.fail('Mind failed to start')

    def request(self, command, **fields):
        self.client.sendto(json.dumps({'command': command, **fields}).encode(), str(self.root/'mind.sock'))
        return json.loads(self.client.recv(65536))

    def tearDown(self):
        try:
            if (self.root/'mind.sock').exists():
                self.request('stop')
            if self.process:
                self.process.wait(timeout=5)
                # A display demo may have replaced the original service process.
                pid = int((self.root/'mind.pid').read_text())
                if pid != self.process.pid:
                    try:
                        os.waitpid(pid, 0)
                    except ChildProcessError:
                        pass
                self.log.close()
        finally:
            self.client.close()
            self.done.set()
            self.thread.join(timeout=1)
            self.body.close()
            self.temp.cleanup()

    def test_simulation_does_not_learn_physical_touch(self):
        self.start(simulation=True)
        for event in ('contact', 'stroke'):
            self.client.sendto(json.dumps({'event': event, 'source': 'evdev', 'duration': 2,
                                          'x': 300, 'y': 100, 'travel': 200}).encode(), str(self.root/'mind.sock'))
        memory = self.request('memory')
        self.assertEqual(sum(memory['counts'].values()), 0)
        state = self.request('status')
        self.assertTrue(state['simulation'])
        self.assertTrue(state['attention']['simulated'])
        self.assertEqual(state['observations']['accepted_touch_events'], 0)

    def test_qt_touch_reaches_learning_and_attention(self):
        self.start()
        for event in ('contact', 'stroke'):
            self.client.sendto(json.dumps({'event': event, 'source': 'qt-touch', 'duration': 2,
                                          'x': 300, 'y': 100, 'travel': 200}).encode(), str(self.root/'mind.sock'))
        state = self.request('status')
        self.assertEqual(state['continuity']['counts']['stroke'], 1)
        self.assertEqual(state['observations']['accepted_touch_events'], 2)
        trace = self.request('trace')
        self.assertIn('Physical contact interrupts', json.dumps(trace))

    def test_simulation_rejects_default_production_directory(self):
        result = subprocess.run([sys.executable, str(ROOT/'mind.py'), '--simulation'],
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        self.assertEqual(result.returncode, 2)
        self.assertIn('outside the production character directory', result.stderr)

    def test_environment_revalidation_local_vocal_quiet_and_separate_checkpoint(self):
        # This speech fixture must not depend on the workstation's time of day.
        # Quiet hours have their own continuity tests; explicit quiet is tested below.
        profile_path=self.root/'personality.json';profile=json.loads(profile_path.read_text())
        profile['quiet_hours']={'start':'00:00','end':'00:00'};profile_path.write_text(json.dumps(profile))
        calibration=self.root/'calibration.json'
        calibration.write_text(json.dumps({'version':1,'counter':0,'baselines':{'light':{'center':.35,'noise':0}}}))
        # Shorter explicit fixture timing; default durations are clock-replayed.
        (self.root/'environment-policy.json').write_text(json.dumps({'version':1,'revalidation_seconds':5,
            'light_persistence_seconds':3,'light_rearm_stable_seconds':10}))
        voice=socket.socket(socket.AF_UNIX,socket.SOCK_DGRAM);voice.bind(str(self.root/'voice.sock'));voice.settimeout(.05)
        messages=[];done=threading.Event()
        def serve():
            while not done.is_set():
                try:data,peer=voice.recvfrom(8192)
                except socket.timeout:continue
                messages.append(json.loads(data));voice.sendto(b'{"ok":true,"accepted":true}',peer)
        thread=threading.Thread(target=serve);thread.start()
        try:
            self.start(environment=True)
            def reading(value,connected=True):
                return self.request('observe',observation={'source':'fp4.light','kind':'light','at':time.time(),
                    'confidence':1,'simulated':False,'value':value,'connected':connected,'delivery':'on_change'})
            deadline=time.monotonic()+7
            while time.monotonic()<deadline:
                reading(.35)
                if self.request('environment')['environment']['baselines']['light']['ready']:break
                time.sleep(.25)
            else:self.fail('Retained baseline did not revalidate')
            self.assertEqual(self.request('environment')['environment']['episodes'],[])
            def health(seconds,value):
                until=time.monotonic()+seconds
                while time.monotonic()<until:reading(value);time.sleep(.25)
            health(3.5,.6)
            calls=[m for m in messages if m['command']=='vocal']
            self.assertEqual(len(calls),1);self.assertEqual(calls[0]['call'],'curiosity')
            self.assertNotIn('text',calls[0])
            self.assertFalse(any(m['command']=='ambient' for m in messages))
            health(10.5,.6)
            self.request('quiet',minutes=1);health(3.5,.9)
            episodes=self.request('environment')['environment']['episodes']
            self.assertEqual(len(episodes),2);self.assertEqual(episodes[-1]['delivery'],'suppressed')
            self.assertEqual(len([m for m in messages if m['command']=='vocal']),1)
            self.assertTrue(any(m['command']=='vocal_quiet' and m['quiet'] for m in messages))
            self.request('flush')
            saved=json.loads(calibration.read_text());self.assertEqual(set(saved),{'version','counter','baselines'})
            checkpoint=(self.root/'state/state.json').read_text()
            self.assertNotIn('curiosity',checkpoint);self.assertNotIn('environment-1',checkpoint)
            reading(None,connected=False);reading(.9)
            self.assertFalse(self.request('environment')['environment']['baselines']['light']['ready'])
            self.assertEqual(len(self.request('environment')['environment']['episodes']),2)
        finally:
            done.set();thread.join(timeout=1);voice.close()


class ReactionTests(unittest.TestCase):
    def reaction(self,kind='brightened',accepted=True,allowed=True,quiet=False,expired=False,expression='curious'):
        environment=Environment();environment.controls(100,True,False,quiet)
        environment._episode(kind,100,{},expression,('legacy English',))
        reaction=environment.take_reactions()[0]
        body=Mock();body.request.return_value={'ok':True,'accepted':accepted}
        voice=Mock();voice.request.return_value={'ok':True,'accepted':True}
        environmental_reaction(environment,reaction,body,voice,109 if expired else 100,20,allowed)
        return environment,body,voice

    def test_only_brightening_with_accepted_expression_offers_call(self):
        environment,body,voice=self.reaction()
        message=json.loads(voice.request.call_args.args[0])
        self.assertEqual(message,{'command':'vocal','call':'curiosity','source':'environment',
                                'event_id':'environment-1','triggered_at':20,'expires_at':20.5})
        self.assertEqual(environment.episodes['environment-1']['delivery'],'vocal')
        for fields in ({'kind':'darkened'},{'accepted':False},{'allowed':False},
                       {'quiet':True},{'expired':True}):
            with self.subTest(fields=fields):self.reaction(**fields)[2].request.assert_not_called()

    def test_suppressed_or_consumed_episode_does_not_replay(self):
        environment,body,voice=self.reaction(accepted=False)
        environment.controls(101,True,False,False)
        environmental_reaction(environment,{'episode_id':'environment-1','expression':'curious'},
                               body,voice,101,21,True)
        voice.request.assert_not_called()

    def test_surprise_only_follows_accepted_dynamic_movement_not_rotation_or_settling(self):
        for kind in ('movement','pickup'):
            environment,body,voice=self.reaction(kind=kind,expression='surprised')
            message=json.loads(voice.request.call_args.args[0])
            self.assertEqual(message['call'],'surprise');self.assertEqual(message['source'],'environment')
            self.assertEqual(environment.episodes['environment-1']['delivery'],'vocal')
        for fields in ({'expression':'curious'},{'expression':'content'},{'accepted':False},
                       {'allowed':False},{'quiet':True},{'expired':True}):
            values=dict(kind='movement',expression='surprised');values.update(fields)
            with self.subTest(fields=fields):self.reaction(**values)[2].request.assert_not_called()


if __name__ == '__main__':
    unittest.main(verbosity=2)
