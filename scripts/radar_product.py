"""Offline release checks for the public radar. Never builds, pushes, changes settings or publishes."""
import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import sys

from radar_current import verify, require

ROOT=Path(__file__).resolve().parents[1]
MARKETS=('CN','US','CRYPTO')
INTERNAL_PATH=re.compile(
    r'(^|/)(?:scripts|tests?|fixtures?|_?research)/|'
    r'(^|/)(?:internal-regression|preview|radar[_-]preview|life-check|radar[_-]life|test[_-]radar)[^/]*$|'
    r'(^|/)[^/]*(?:fixture|synthetic|diagnostic|shadow|regression)[^/]*\.(?:html?|js|jsonl?|sqlite)$|'
    r'(^|/)[^/]+\.(?:sqlite3?|jsonl)$',re.I)
INTERNAL_BODY=re.compile(r'diagnostic-synthetic-members-and-clocks|合成分组\s*\d+|内部回归测试|'
                         r'"(?:schema|method)"\s*:\s*"(?:radar\.(?:replay|life)|synthetic)/|'
                         r'(?:^|/)(?:internal-regression\.html|radar_preview\.js)',re.I)


def unique(pairs):
    result={}
    for k,v in pairs:
        require(k not in result,'duplicate JSON field')
        result[k]=v
    return result


def read_feed(path,market):
    data=path.read_bytes()
    doc=json.loads(data,object_pairs_hook=unique)
    verify(doc,market,datetime.now(timezone.utc))
    return doc,sha256(data).hexdigest()


def renderer(doc,market,script):
    # Use exactly the function that screens network data AND the saved fallback in a browser.
    program="require(process.argv[1]).check(JSON.parse(require('fs').readFileSync(0,'utf8')),process.argv[2])"
    r=subprocess.run(['node','-e',program,str(script.resolve()),market],input=json.dumps(doc).encode(),
                     capture_output=True,timeout=12,check=False)
    require(r.returncode==0,'renderer rejected '+market)


def public_files(site):
    require(site.is_dir() and site.resolve()!=ROOT,'use a separate built site')
    require(not site.is_symlink(),'symlink root')
    # Trust the separately reviewed release inventory, never a manifest from the build.
    approved=json.loads((ROOT/'scripts/radar-release.json').read_bytes(),object_pairs_hook=unique)
    expected=approved['paths']
    require(approved['count']==len(expected)>0,'incomplete inventory')
    seen=set()
    for path in site.rglob('*'):
        name=path.relative_to(site).as_posix()
        require(not path.is_symlink() and not INTERNAL_PATH.search(name),'internal file in public artifact')
        if path.is_dir():
            continue
        require(path.is_file() and path.stat().st_nlink==1,'unsupported artifact')
        key=sha256(name.encode('utf-8')).hexdigest()
        require(key not in seen and expected.get(key)==sha256(path.read_bytes()).hexdigest(),
                'unexpected path or bytes')
        seen.add(key)
        if path.is_file() and path.suffix.lower() in ('.htm','.html','.js','.json'):
            require(not INTERNAL_BODY.search(path.read_text(encoding='utf8')),'diagnostic payload in artifact')


    require(seen==expected.keys(),'missing output')


def run(data,site=None):
    script=ROOT/'assets/radar-current.js'
    if site:
        public_files(site)
        page=(site/'market-radar.html').read_text(encoding='utf8')
        require('assets/radar-current.js' in page and all(f'data-current="{k}"' in page for k in MARKETS),
                'missing public renderer')
        script=site/'assets/radar-current.js'
    for key in MARKETS:
        name='radar-current-'+key.lower()+'.json'
        doc,digest=read_feed(data/name,key)
        renderer(doc,key,script)
        if site:
            verify(doc,key,datetime.now(timezone.utc),latest=True)
            require(sha256((site/'assets/data'/name).read_bytes()).hexdigest()==digest,'changed payload')
        print(key,doc['records'][-1]['issuedAt'],digest)
    if site is None:
        print('Feed check only. No deployment or artifact approval.')


if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('--data',type=Path,default=ROOT/'assets/data')
    cli.add_argument('--site',type=Path)
    args=cli.parse_args()
    try:
        run(args.data,args.site)
    except (OSError,ValueError,KeyError,IndexError,TypeError,AttributeError,subprocess.SubprocessError):
        print('Public radar check failed. Preserve the last verified version.',file=sys.stderr)
        raise SystemExit(2)
