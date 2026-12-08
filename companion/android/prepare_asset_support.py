"""Verified explicit downloads shared by Android asset preparation."""
import hashlib
import urllib.request

def digest(path):
    with path.open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()

def verified(entry,cache,download=False):
    path=cache/entry['name']
    if not path.exists() and download:
        cache.mkdir(parents=True,exist_ok=True)
        partial=path.with_name(path.name+'.partial')
        urllib.request.urlretrieve(entry['url'],partial)
        if partial.stat().st_size!=entry['bytes'] or digest(partial)!=entry['sha256']:
            partial.unlink();raise ValueError('Download checksum mismatch: '+path.name)
        partial.replace(path)
    if not path.exists():raise FileNotFoundError('Run prepare-speech-assets.py --download first: '+path.name)
    if path.stat().st_size!=entry['bytes'] or digest(path)!=entry['sha256']:raise ValueError('Asset checksum mismatch: '+path.name)
    return path
