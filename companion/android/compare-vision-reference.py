#!/usr/bin/env python3
"""Run the unchanged Fairphone detector on public JPEG/I420 fixtures.

Use isolated OpenCV 4.11.0.86 / NumPy 2.2.6 host wheels, as documented in README.
No physical image, camera, character or Android runtime is accessed.
"""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile

ROOT=Path(__file__).resolve().parent
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--fixtures',type=Path,required=True);p.add_argument('--output',type=Path,required=True);args=p.parse_args()
    spec=importlib.util.spec_from_file_location('pip_reference_vision',ROOT.parent/'fairphone/vision.py')
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    with tempfile.TemporaryDirectory(prefix='pip-vision-reference-models-') as tmp:
        models=Path(tmp)/'vision/models';models.mkdir(parents=True)
        manifest=json.loads((ROOT.parent/'fairphone/vision-assets/manifest.json').read_text())
        for entry in manifest['files']:
            if entry['kind']=='vision-model':
                original=ROOT/'.asset-cache'/entry['name'];data=original.read_bytes()
                assert hashlib.sha256(data).hexdigest()==entry['sha256'];(models/entry['name']).write_bytes(data)
        detector=module.Detectors(tmp);assert detector.cv.__version__=='4.11.0'
        report=dict(opencv=detector.cv.__version__,numpy=detector.np.__version__,simulated=True,tests={})
        for name in ['face.jpg','palm.jpg','face.i420','palm.i420']:
            data=(args.fixtures/name).read_bytes()
            if name.endswith('.jpg'):
                image=detector.decode(dict(width=320,height=240,rotation=0,mirrored=False),data)
            else:
                assert len(data)==320*240*3//2
                image=detector.cv.cvtColor(detector.np.frombuffer(data,dtype=detector.np.uint8).reshape((360,320)),detector.cv.COLOR_YUV2BGR_I420)
            report['tests'][name]=dict(sha256=hashlib.sha256(data).hexdigest(),targets=detector.detect(image))
        args.output.write_text(json.dumps(report,indent=2)+'\n')
if __name__=='__main__':main()
