#!/usr/bin/env python3
"""Cross-state foreground ownership and guarded stop regressions."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('phone_app',HERE/'phone-app.py')
app=importlib.util.module_from_spec(spec);spec.loader.exec_module(app)


class InstanceTests(unittest.TestCase):
    def test_different_character_folders_share_lock(self):
        with tempfile.TemporaryDirectory() as directory:
            runtime=Path(directory)
            first=app.acquire_instance_lock(runtime,runtime/'normal',HERE)
            self.assertIsNotNone(first)
            probe='''import importlib.util,sys
from pathlib import Path
spec=importlib.util.spec_from_file_location('app',sys.argv[1]);app=importlib.util.module_from_spec(spec);spec.loader.exec_module(app)
lock=app.acquire_instance_lock(Path(sys.argv[2]),Path(sys.argv[2])/'isolated',Path(sys.argv[1]).parent)
print('owned' if lock else 'blocked')
'''
            def second():return subprocess.check_output([sys.executable,'-c',probe,str(HERE/'phone-app.py'),directory],text=True).strip()
            self.assertEqual(second(),'blocked')
            metadata=json.loads((runtime/'pip-companion.lock').read_text())
            self.assertEqual(metadata['pid'],os.getpid())
            self.assertEqual(metadata['state_dir'],str(runtime/'normal'))
            first.close()
            self.assertEqual(second(),'owned')
            self.assertTrue((runtime/'pip-companion.lock').exists())

    def test_state_directory_not_created_by_rejected_launch(self):
        # The guard runs before mkdir/checkpoint creation in main.
        source=(HERE/'phone-app.py').read_text()
        self.assertLess(source.index('instance_lock=acquire'),source.index('args.state_dir.mkdir'))

    def test_stop_script_is_valid_and_checks_exact_owner(self):
        spec=importlib.util.spec_from_file_location('control',HERE/'pip-phone.py')
        module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        code=module.stop_code();compile(code,'remote-stop','exec')
        self.assertIn("split(b'\\0')",code)
        self.assertIn('proc.stat().st_uid!=os.getuid()',code)
        self.assertIn("os.fsencode(root/'phone-app.py') not in arguments",code)


if __name__=='__main__':unittest.main()
