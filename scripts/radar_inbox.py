"""Read-only dry run. Never runs an issue body, shell job, model, or GitHub write."""
import argparse
import json
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import time
from urllib.request import Request, urlopen

REPO = 'Yeoninm/Yeoninm.github.io'
BRANCH = 'codex/radar-trading-sessions'
ROOT = Path(__file__).resolve().parents[1]
API = 'https://api.github.com/repos/' + REPO
# Exact owner comment, immutable timestamp and approved input commit. New IDs need local review.
APPROVED = {
    'L4': (8241430770, '2026-12-31T02:07:56Z', '82170b67f81141796da6669520e8d9681c81c2ef'),
    'L5-R1': (8241740305, '2026-12-31T02:23:24Z', 'aa2e4c91f4cba0c922d85b5a6ba990fdeda0ca43'),
}
STAGES = {'development':7200, 'integration':600, 'stable':21600}
DISPATCH = re.compile(r'^\[Dot\]\[(L[1-9][0-9]*(?:-R[1-9][0-9]*)?)\]\[queued\](?:\s|$)')
RECEIPT = re.compile(r'^\[Local Codex\]\[(L[1-9][0-9]*(?:-R[1-9][0-9]*)?)\]\[(claimed|ready|reviewed|blocked)\]', re.M)


def read_api(path):
    req = Request(API + path, headers={'User-Agent':'radar-inbox-dry-run'})
    with urlopen(req, timeout=12) as stream:
        if stream.geturl() != req.full_url:
            raise ValueError('redirect')
        data = stream.read(2000001)
    if len(data) > 2000000:
        raise ValueError('size')
    return json.loads(data)


def collect():
    cards = {}
    for n in (1,2,3,4):
        issue = read_api('/issues/' + str(n))
        if (issue['number'] != n or issue['repository_url'] != API or issue['user']['login'] != 'Yeoninm'
                or 'pull_request' in issue or (n in (1,2) and issue['state'] != 'open')):
            raise ValueError('scope')
        rows = []
        if issue['comments'] > 500:
            raise ValueError('review pagination')
        for page in range(1, (issue['comments'] + 99)//100 + 1):
            rows += read_api(f'/issues/{n}/comments?per_page=100&page={page}')
        if len(rows) != issue['comments'] or len({r['id'] for r in rows}) != len(rows):
            raise ValueError('retry inconsistent read')
        cards[n] = (issue,rows)
    return cards


def pending(rows):
    jobs, handled = {}, set()
    for row in rows:
        if (row.get('issue_url') != API+'/issues/2' or row['user']['login'] != 'Yeoninm'
                or row.get('author_association') != 'OWNER'):
            continue
        body = row['body']
        if body.startswith('[Local Codex]'):
            handled.update(task for task,_ in RECEIPT.findall(body))
        m = DISPATCH.match(body)
        if not m or m[1] not in APPROVED:
            continue
        number, at, version = APPROVED[m[1]]
        if row['id'] == number and row['created_at'] == at == row['updated_at']:
            jobs[m[1]] = version
    return [(task,v) for task,v in jobs.items() if task not in handled]


def checkout():
    def git(*args):
        return subprocess.check_output(['git','-C',str(ROOT),*args], stderr=subprocess.DEVNULL,
                                       timeout=5, text=True).strip()
    if (git('remote','get-url','origin') != 'https://github.com/'+REPO+'.git'
            or git('branch','--show-current') != BRANCH):
        raise ValueError('checkout')
    for _,_,version in APPROVED.values():
        if git('rev-parse','--verify',version+'^{commit}') != version:
            raise ValueError('input')


def setup(path):
    directory = path.expanduser().resolve()
    if ROOT == directory or ROOT in directory.parents:
        raise ValueError('use private directory')
    directory.mkdir(mode=0o700,parents=True,exist_ok=True)
    state = directory/'dry.sqlite'
    if state.is_symlink():
        raise ValueError('unsafe path')
    con = sqlite3.connect(state, timeout=3, isolation_level=None)
    con.execute('CREATE TABLE IF NOT EXISTS jobs (id TEXT PRIMARY KEY, status TEXT, attempts INT, due INT)')
    con.execute('CREATE TABLE IF NOT EXISTS history (stamp INT, id TEXT, status TEXT)')
    return con


def status(con, now, key, value, attempts=0, due=0):
    con.execute('INSERT OR REPLACE INTO jobs VALUES (?,?,?,?)',(key,value,attempts,due))
    con.execute('INSERT INTO history VALUES (?,?,?)',(now,key,value))


def lookup(con, key):
    return con.execute('SELECT status, attempts, due FROM jobs WHERE id=?',(key,)).fetchone() or ('new',0,0)


def delay(attempt):
    return min(21600, 300*2**min(attempt-1,7))


def tick(con, now, fetch, verify, simulate, interval=7200, immediate=False, resume=False):
    result = dict(dry_run=True, model_calls=0, executions=0, receipts=[])
    # Single writer serializes processes. Only the side-effect-free simulator runs under this lock.
    con.execute('BEGIN IMMEDIATE')
    try:
        state, retries, due = lookup(con,'poll')
        if state == 'paused' and not resume:
            return dict(result,poll='paused')
        if now < due and (not immediate or state == 'blocked'):
            return dict(result,poll='backoff' if state == 'blocked' else 'not_due')
        try:
            verify()
            data = fetch()
            todo = pending(data[2][1])
        except (OSError, ValueError, TypeError, KeyError, IndexError, subprocess.SubprocessError):
            attempts = retries+1
            status(con,now,'poll','paused' if attempts>=5 else 'blocked',attempts,now+delay(attempts))
            return dict(result,poll='blocked' if attempts<5 else 'paused')
        status(con,now,'poll','ok',0,now+interval)
        result['poll']='ok'
        for task,version in todo:
            key = task+'@'+version
            state, tries, due = lookup(con,key)
            if state == 'ready' or (state == 'paused' and not resume):
                continue
            if now < due and not resume:
                continue
            if state == 'paused':
                tries = 0
            if not tries:
                status(con,now,key,'claimed')
                result['receipts'].append(f'[Local Codex][{task}][claimed] dry-run {version[:8]}')
            result['executions'] += 1
            try:
                simulate(task,version)
            except Exception:
                tries += 1
                status(con,now,key,'paused' if tries>=3 else 'blocked',tries,now+delay(tries))
                result['receipts'].append(f'[Local Codex][{task}][blocked] dry-run {version[:8]}')
            else:
                status(con,now,key,'ready')
                result['receipts'].append(f'[Local Codex][{task}][ready] dry-run {version[:8]}')
            break
        return result
    finally:
        con.commit()


def simulate_once(task,version):
    # Fixed local validation only. No commands, prompts or arguments from any issue.
    if APPROVED[task][2] != version:
        raise ValueError('review required')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--dry-run',action='store_true',required=True)
    parser.add_argument('--state',type=Path,default=Path.home()/'.radar-inbox')
    parser.add_argument('--phase',choices=STAGES,default='development')
    parser.add_argument('--immediate',action='store_true')
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument('--pause',action='store_true')
    actions.add_argument('--resume',action='store_true')
    args = parser.parse_args()
    os.umask(0o077)
    conn = setup(args.state)
    clock = int(time.time())
    if args.pause:
        status(conn,clock,'poll','paused')
        print('paused')
    else:
        report = tick(conn,clock,collect,checkout,simulate_once,STAGES[args.phase],
                      args.immediate or args.resume,args.resume)
        print(json.dumps(report,ensure_ascii=False))
        if report['poll'] in ('blocked','paused'):
            raise SystemExit(2)
