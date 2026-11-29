#!/usr/bin/env python3
"""Offline integrity and packaging checks for the approved F voice masters."""
import importlib.util
import json
from pathlib import Path
import shutil
import tempfile
import unittest
import wave


HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('prepare_foundation',HERE/'prepare-foundation.py')
assembly=importlib.util.module_from_spec(spec);spec.loader.exec_module(assembly)


class VocalAssetTests(unittest.TestCase):
    def setUp(self):
        self.temporary=tempfile.TemporaryDirectory(prefix='pip-vocal-assets-')
        self.addCleanup(self.temporary.cleanup)
        self.root=Path(self.temporary.name)
        self.source=self.root/'source';self.source.mkdir()
        shutil.copytree(HERE/'vocal-assets',self.source/'vocal-assets')
        self.assets=self.root/'assets'

    def test_packages_all_seven_unchanged_with_license_and_regeneration_source(self):
        entries=assembly.prepare_vocal_assets(self.source,self.assets)
        self.assertEqual(len(entries),9)
        self.assertEqual(sum(e['kind']=='vocal-master' for e in entries),7)
        handoff=HERE.parent.parent/'docs/adr/adr1'
        for entry in entries:
            self.assertEqual(assembly.sha(self.assets/entry['destination']),entry['sha256'])
            if entry['kind']=='vocal-master':
                self.assertEqual(assembly.sha(handoff/'voice_f'/entry['name']),entry['sha256'])
        self.assertEqual((self.assets/'vocal/LICENSE.txt').read_bytes(),(HERE.parent.parent/'LICENSE.md').read_bytes())
        for file in (handoff/'source').glob('*.py'):
            self.assertEqual((self.assets/'vocal/source'/file.name).read_bytes(),file.read_bytes())
        self.assertFalse((self.assets/'vocal/F_reference_audition.wav').exists())
        self.assertFalse(list((self.assets/'vocal').rglob('*.pyc')))

    def test_surprise_derivatives_regenerate_exactly_and_keep_original_master(self):
        spec=importlib.util.spec_from_file_location('surprise_variants',HERE/'vocal-assets/source/surprise_variants.py')
        script=importlib.util.module_from_spec(spec);spec.loader.exec_module(script)
        master=HERE/'vocal-assets/04_surprise.wav';before=assembly.sha(master)
        entries=script.generate(self.root/'regenerated')
        recorded=json.loads((HERE/'vocal-assets/manifest.json').read_text())['derived_files']
        self.assertEqual(entries,recorded);self.assertEqual(assembly.sha(master),before)
        self.assertGreater(entries[0]['duration_s'],.32);self.assertLess(entries[1]['duration_s'],.32)
        for entry in entries:
            self.assertEqual(assembly.sha(self.root/'regenerated'/entry['name']),
                             assembly.sha(HERE/'vocal-assets'/entry['name']))

    def test_derivative_provenance_must_match_unchanged_master(self):
        path=self.source/'vocal-assets/manifest.json';manifest=json.loads(path.read_text())
        manifest['derived_files'][0]['master_sha256']='0'*64;path.write_text(json.dumps(manifest))
        with self.assertRaisesRegex(ValueError,'provenance mismatch'):
            assembly.prepare_vocal_assets(self.source,self.assets)

    def test_corrupt_master_rejects_bundle_before_copy(self):
        file=self.source/'vocal-assets/03_contentment.wav'
        file.write_bytes(file.read_bytes()[:-1])
        with self.assertRaisesRegex(ValueError,'checksum mismatch'):
            assembly.prepare_vocal_assets(self.source,self.assets)
        self.assertFalse((self.assets/'vocal').exists())

    def test_format_mismatch_rejected_even_with_matching_digest(self):
        file=self.source/'vocal-assets/01_curiosity.wav'
        with wave.open(str(file),'wb') as audio:
            audio.setparams((1,2,16000,0,'NONE','not compressed'))
            audio.writeframes(bytes(1600))
        path=self.source/'vocal-assets/manifest.json'
        manifest=json.loads(path.read_text())
        manifest['files'][0]['sha256']=assembly.sha(file)
        path.write_text(json.dumps(manifest))
        with self.assertRaisesRegex(ValueError,'format mismatch'):
            assembly.prepare_vocal_assets(self.source,self.assets)
        self.assertFalse((self.assets/'vocal').exists())


if __name__=='__main__':unittest.main()
