#!/usr/bin/env python3
"""Public upstream execution fixtures, outside Git; never camera recordings.

Requires Pillow and ffmpeg. Source bytes are pinned; preparation hashes record
the local encoder result. These examples do not establish live-human accuracy.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import urllib.request
from PIL import Image

SOURCES={
    'face':('https://raw.githubusercontent.com/opencv/opencv/4.12.0/samples/data/lena.jpg','7de7ed51a1594fff247f4cae2301eceacf5313d6011e37b4a4c8733f7bb72c07'),
    'palm':('https://media.githubusercontent.com/media/opencv/opencv_zoo/48b10fa505aeb51fbd127fc60a5c660040e823b7/models/palm_detection_mediapipe/example_outputs/mppalmdet_demo.gif','e4a6e6ff306117f575807ea05bf06c67190bf16fe2d315873acd0824a678dfaf')}
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);args=p.parse_args()
    args.output.mkdir(parents=True,exist_ok=True);provenance={}
    for name,(url,sha) in SOURCES.items():
        path=args.output/(name+'.source');data=urllib.request.urlopen(url,timeout=30).read()
        if hashlib.sha256(data).hexdigest()!=sha:raise ValueError('Public fixture checksum mismatch: '+name)
        path.write_bytes(data)
        with Image.open(path) as source:image=source.convert('RGB')
        image.thumbnail((320,240));canvas=Image.new('RGB',(320,240));canvas.paste(image,((320-image.width)//2,(240-image.height)//2))
        jpeg=args.output/(name+'.jpg');canvas.save(jpeg,quality=90)
        yuv=args.output/(name+'.i420')
        subprocess.run(['ffmpeg','-v','error','-y','-i',str(jpeg),'-pix_fmt','yuv420p','-f','rawvideo',str(yuv)],check=True)
        provenance[name]=dict(url=url,source_sha256=sha,prepared_sha256=hashlib.sha256(jpeg.read_bytes()).hexdigest(),i420_sha256=hashlib.sha256(yuv.read_bytes()).hexdigest())
    (args.output/'provenance.json').write_text(json.dumps(provenance,indent=2)+'\n')
if __name__=='__main__':main()
