"""Build the ZIP-based Zotero extension and its release metadata."""
import hashlib
import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parent
SRC = ROOT / 'src'
OUT = ROOT / 'dist'
FILES = ['manifest.json', 'bootstrap.js', 'icon.svg', '__main__.py', 'engine.py', 'preview.py', 'ocr.ps1']

def build():
    meta = json.loads((SRC/'manifest.json').read_text('utf8'))
    app = meta['applications']['zotero']
    version = meta['version']
    target = OUT / 'zotero-toc-preview.xpi'
    OUT.mkdir(exist_ok=True)
    with ZipFile(target, 'w') as archive:
        for name in FILES+['LICENSE']:
            text = ((ROOT if name=='LICENSE' else SRC)/name).read_text('utf8')
            if name.endswith('.py'):
                compile(text, name, 'exec')
            info = ZipInfo(name, (2026, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            archive.writestr(info, text.encode('utf8'), compress_type=ZIP_DEFLATED)
    url = meta['homepage_url'] + '/releases/download/v' + version + '/'
    digest = hashlib.sha256(target.read_bytes()).hexdigest()
    item = {
        'version': version,
        'update_link': url + target.name,
        'update_hash': 'sha256:' + digest,
        'applications': {'zotero': {k:app[k] for k in ('strict_min_version','strict_max_version')}},
    }
    feed = {'addons': {app['id']: {'updates':[item]}}}
    (OUT/'update.json').write_text(json.dumps(feed, indent=2)+'\n', encoding='utf8', newline='\n')
    (OUT/'requirements.txt').write_text((ROOT/'requirements.txt').read_text('utf8'),encoding='utf8',newline='\n')
    (OUT/'SHA256SUMS.txt').write_text(''.join(hashlib.sha256(p.read_bytes()).hexdigest()+'  '+p.name+'\n'
        for p in [target,OUT/'update.json',OUT/'requirements.txt']),encoding='ascii',newline='\n')
    print(version, target.name, digest)
    return target

if __name__=='__main__':
    build()
