#!/usr/bin/env python3
"""Verify the parser and package its Java 8 base classes and license offline."""
import argparse,json,zipfile
from pathlib import Path
from prepare_asset_support import verified
ROOT=Path(__file__).resolve().parent
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--download',action='store_true');p.add_argument('--output',type=Path,default=ROOT/'app/build')
    a=p.parse_args();entry=json.loads((ROOT/'web-runtime.json').read_text())
    try:source=verified(entry,ROOT/'.asset-cache',a.download)
    except FileNotFoundError:
        raise SystemExit('Cache the pinned parser first: python3 companion/android/prepare-web-assets.py --download')
    destination=a.output/'web';destination.mkdir(parents=True,exist_ok=True)
    assets=a.output/'pip-web-assets'/'licenses';assets.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(source) as src,zipfile.ZipFile(destination/'jsoup.jar','w',zipfile.ZIP_DEFLATED) as out:
        # Android has the Java 8 APIs at our API 26 floor. Exclude the JDK 11
        # multi-release HTTP client: Pip never uses jsoup's network client.
        for name in sorted(src.namelist()):
            if name.endswith('.class') and not name.startswith('META-INF/') and name!='module-info.class':
                item=zipfile.ZipInfo(name,(1980,1,1,0,0,0));item.compress_type=zipfile.ZIP_DEFLATED
                out.writestr(item,src.read(name))
        (assets/'jsoup-LICENSE.txt').write_bytes(src.read('META-INF/jsoup/LICENSE'))
    (assets/'jsoup-provenance.json').write_text(json.dumps(entry,indent=2)+'\n')
    (assets/'DDGS-LICENSE.md').write_bytes((ROOT/'licenses/web/DDGS-LICENSE.md').read_bytes())
if __name__=='__main__':main()
