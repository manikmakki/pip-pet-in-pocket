#!/usr/bin/env python3
"""Render a contact sheet and animated preview locally (requires Pillow)."""
from pathlib import Path
import subprocess
import tempfile
from PIL import Image, ImageDraw, ImageFont

root = Path(__file__).resolve().parent
output = root/'previews'
output.mkdir(exist_ok=True)
(root/'build').mkdir(exist_ok=True)
subprocess.run(['python3',str(root/'compile-clip.py'),str(root/'clips/hello.json'),str(root/'clips/hello.faceclip')],check=True)
subprocess.run(['g++', '-std=c++17', '-O3', '-Wall', '-Wextra', '-Werror',
                str(root/'native/preview.cpp'), str(root/'native/face.cpp'),
                '-o', str(root/'build/face-preview')], check=True)
with tempfile.TemporaryDirectory(prefix='companion-preview-') as directory:
    subprocess.run([str(root/'build/face-preview'), directory,
                    str(root/'clips/hello.faceclip')], check=True)
    frames = [Image.open(p).convert('RGB') for p in sorted(Path(directory).glob('[0-9][0-9][0-9].ppm'))]
    frames[0].save(output/'face-demo.gif', save_all=True, append_images=frames[1:],
                   duration=[33, 33, 34]*70, loop=0, optimize=True)
    names = ['neutral', 'curious', 'happy', 'content', 'surprised', 'focused',
             'sleepy', 'sad', 'playful']
    canvas = Image.new('RGB', (720, 540), '#080e15')
    font = ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf', 14)
    for i, name in enumerate(names):
        path = Path(directory)/f'{name}.ppm'
        image = Image.open(path).resize((240, 160), Image.Resampling.LANCZOS)
        x, y = (i % 3)*240, (i // 3)*180
        canvas.paste(image, (x, y))
        ImageDraw.Draw(canvas).text((x+120, y+167), name.upper(), font=font,
                                    anchor='mm', fill='#a1bacb')
    canvas.save(output/'expressions.png')
print('Saved previews/expressions.png and previews/face-demo.gif')
