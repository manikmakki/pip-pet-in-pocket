#!/usr/bin/env python3
"""Real host child-process checks; no device, model, microphone or audio files."""
import os
from pathlib import Path
import select
import signal
import struct
import subprocess
import sys
import tempfile
import time
import unittest


class GuardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.directory=tempfile.TemporaryDirectory(prefix='pip-guard-test-')
        cls.guard=Path(cls.directory.name)/'pip-guard'
        subprocess.run(['g++','-std=c++17','-O2','-Wall','-Wextra','-Werror',
                        str(Path(__file__).with_name('process-guard.cpp')),'-o',str(cls.guard)],check=True)
    @classmethod
    def tearDownClass(cls):cls.directory.cleanup()
    def cleanup(self,process):
        if process.poll() is None:
            process.kill();process.wait(timeout=2)
        for stream in (process.stdin,process.stdout,process.stderr):
            if stream:stream.close()
    def launch(self,code=None):
        code=code or 'import os,time;print(os.getpid(),flush=True);time.sleep(10)'
        process=subprocess.Popen([str(self.guard),'--lease-stdin',sys.executable,'-u','-c',code],
                                 stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        self.addCleanup(self.cleanup,process)
        return process
    def grant(self,process,deadline=None):
        packet=struct.pack('<Q',int((deadline or time.monotonic()+.45)*1e9))
        process.stdin.write(packet);process.stdin.flush()
        return packet
    def child(self,process):
        self.assertTrue(select.select([process.stdout],[],[],2)[0],'Child did not start')
        return int(process.stdout.readline())
    def released(self,pid):
        until=time.monotonic()+1
        while time.monotonic()<until:
            try:
                if Path(f'/proc/{pid}/stat').read_text().split(') ',1)[1].split()[0]=='Z':return True
            except FileNotFoundError:return True
            time.sleep(.01)
        return False

    def test_plain_exec_contract_is_preserved(self):
        result=subprocess.run([str(self.guard),sys.executable,'-c','print("plain")'],capture_output=True,check=True)
        self.assertEqual(b'plain\n',result.stdout)

    def test_no_or_invalid_initial_permission_never_starts_child(self):
        for value in (b'',struct.pack('<Q',1),struct.pack('<Q',time.monotonic_ns()+2000000000),b'partial'):
            with self.subTest(value=value):
                result=subprocess.run([str(self.guard),'--lease-stdin',sys.executable,'-c','print("unwanted")'],
                                      input=value,capture_output=True,timeout=2)
                self.assertEqual(124,result.returncode)
                self.assertEqual(b'',result.stdout)

    def test_closed_permission_pipe_reaps_child_and_preserves_audio_stdout(self):
        process=self.launch('import os,time;print(os.getpid(),flush=True);print(os.read(0,8)==b"",flush=True);time.sleep(10)')
        self.grant(process);child=self.child(process)
        self.assertEqual(b'True\n',process.stdout.readline())
        process.stdin.close();self.assertEqual(124,process.wait(timeout=2))
        self.assertFalse(Path(f'/proc/{child}').exists())

    def test_renewed_lease_keeps_child_then_expiry_reaps_it(self):
        process=self.launch();self.grant(process);child=self.child(process)
        for _ in range(8):
            time.sleep(.1);self.grant(process);self.assertIsNone(process.poll())
        self.assertEqual(124,process.wait(timeout=2))
        self.assertFalse(Path(f'/proc/{child}').exists())

    def test_buffered_grant_cannot_resurrect_an_expired_capture(self):
        process=self.launch();self.grant(process,time.monotonic()+.3);child=self.child(process)
        try:
            os.kill(process.pid,signal.SIGSTOP)
            time.sleep(.35)
            self.grant(process)  # Even a new grant cannot revive the expired episode.
        finally:os.kill(process.pid,signal.SIGCONT)
        self.assertEqual(124,process.wait(timeout=2))
        self.assertFalse(Path(f'/proc/{child}').exists())

    def test_termination_reaps_even_a_child_ignoring_sigterm(self):
        process=self.launch('import os,signal,time;signal.signal(signal.SIGTERM,signal.SIG_IGN);print(os.getpid(),flush=True);time.sleep(10)')
        self.grant(process);child=self.child(process);process.terminate()
        self.assertEqual(124,process.wait(timeout=2))
        self.assertFalse(Path(f'/proc/{child}').exists())

    def test_killed_guard_cannot_leave_capture_running(self):
        process=self.launch();self.grant(process);child=self.child(process)
        process.kill();process.wait(timeout=2)
        self.assertTrue(self.released(child))

    def test_child_exit_status_propagates(self):
        process=self.launch('import os;print(os.getpid(),flush=True);raise SystemExit(42)')
        self.grant(process);self.child(process)
        self.assertEqual(42,process.wait(timeout=2))


if __name__=='__main__':unittest.main()
