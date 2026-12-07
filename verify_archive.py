#!/usr/bin/env python3
"""verify_archive.py - offline SHA-256 checker for www.david-medeiros.com data (Release NETNEWA, December 6, 2026). Python 3, standard library only.
  python verify_archive.py FOLDER               check FOLDER against the BagIt manifest-sha256.txt found in FOLDER, FOLDER/data/bag-2026-12-06/
                                                 or next to this script (else the site copy); files at site paths (datasets/x.csv) or bag paths
  python verify_archive.py FOLDER --manifest M  use another list: a BagIt manifest-sha256.txt, sha256sum output or /for-ai/manifest.json
  python verify_archive.py FILE [FILE ...]      print the SHA-256 of single files and look each one up in the manifest
Works offline when a manifest copy is local. A match proves only that the bytes are the listed ones, not that a record is true.
A filing is not a finding."""
import hashlib, json, os, sys, urllib.request
BAG = 'https://www.david-medeiros.com/data/bag-2026-12-06/manifest-sha256.txt'

def load(src):
    raw = urllib.request.urlopen(src, timeout=120).read() if src.startswith('http') else open(src, 'rb').read()
    txt = raw.decode('utf-8-sig')
    if txt.lstrip().startswith('{'):
        return {f['path']: f['sha256'] for f in json.loads(txt)['files']}
    out = {}
    for ln in txt.splitlines():
        if ln.strip():
            h, p = ln.split(None, 1)
            p = p.lstrip('*').replace('%0A', '\n').replace('%0D', '\r').replace('%25', '%')
            out[p[5:] if p.startswith('data/') else p] = h.lower()
    return out

def sha(path):
    h = hashlib.sha256()
    with open(path, 'rb') as fh:
        for b in iter(lambda: fh.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()

def main(a):
    if not a or a[0] in ('-h', '--help'):
        sys.exit(__doc__)
    loc = [os.path.join(d, 'manifest-sha256.txt') for d in (a[0], os.path.join(a[0], 'data', 'bag-2026-12-06'), os.path.dirname(os.path.abspath(__file__)))]
    m = a[a.index('--manifest') + 1] if '--manifest' in a else next((x for x in loc if os.path.isfile(x)), BAG)
    want = load(m)
    args = [x for x in a if x not in ('--manifest', m)]
    if len(args) >= 1 and all(os.path.isfile(x) for x in args):
        byh = {h: p for p, h in want.items()}
        for f in args:
            h = sha(f)
            print(h, f, '-> listed as ' + byh[h] if h in byh else '-> NOT in the manifest')
        return 0
    root, ok, bad, miss = args[0], 0, 0, 0
    for p, h in sorted(want.items()):
        f = next((c for c in (os.path.join(root, *p.split('/')), os.path.join(root, 'data', *p.split('/'))) if os.path.isfile(c)), None)
        if f is None:
            miss += 1
            continue
        if sha(f) == h:
            ok += 1
        else:
            bad += 1
            print('MISMATCH', p)
    print('checked %d: %d match, %d differ, %d not in this folder (manifest: %s)' % (ok + bad, ok, bad, miss, m))
    return 1 if bad else 0

if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
