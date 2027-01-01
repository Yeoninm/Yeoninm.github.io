"""One scheduled GitHub read. No credentials, Git writes, model dispatch, or issue commands."""
import argparse
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import time
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener

API = 'https://api.github.com/repos/Yeoninm/Yeoninm.github.io'
OWNER_ID = 24312895
INTERVAL = 2 * 60 * 60
HOME = Path.home()/'Library'/'Application Support'/'io.github.yeoninm.radar-inbox'
TASK = r'(?:L[1-9][0-9]{0,5}(?:-[A-Z0-9]{1,20}){0,6}|RADAR-ACCEPT-01)'
DISPATCH = re.compile(r'^\[Dot\]\[('+TASK+r')\]\[((?:urgent / |authorized / |priority / )?queued|'
                      r'(?:priority|P0|reviewed-fail) / implementation-ready|priority / scope restriction)\](?=\s|$)')
FOLLOWUP = re.compile(r'^\[Dot\]\[('+TASK+r')\]\[(scope clarified|claimed)\](?=\s|$)')
RECEIPT = re.compile(r'^\[Local Codex\]\[('+TASK+r')\]\[(claimed|engineering-ready|ready|blocked|reviewed)\](?=\s|$)',re.M)
CLOSED = ('ready','reviewed','returned','dot-owned')
VERSION = re.compile(r'^input=([a-f0-9]{40})$',re.M)
# Explicit one-time ledger for superseded pre-L8 work. Never skip a new dispatch by ID alone.
REPLACED = {8241650641: 'L5', 8244328793: 'L6-R1', 8247065603: 'L7'}


class Direct(HTTPRedirectHandler):
    def redirect_request(self, *args):
        raise ValueError('redirect')


def read_api(path):
    req = Request(API+path,headers={'User-Agent':'radar-inbox-read-only','Cache-Control':'no-cache'})
    with build_opener(Direct()).open(req,timeout=24) as stream:
        body = stream.read(2000001)
        if stream.geturl()!=req.full_url or len(body)>2000000:
            raise ValueError('response')
    return json.loads(body)


def owner(row):
    return (row.get('author_association')=='OWNER' and row.get('user',{}).get('id')==OWNER_ID
            and row['user'].get('login')=='Yeoninm')


def collect():
    cards = {}
    for n in (1,2,3,4):
        path = '/issues/'+str(n)
        issue = read_api(path)
        if (not owner(issue) or issue['number']!=n or issue['repository_url']!=API or 'pull_request' in issue
                or (n in (1,2) and issue['state']!='open') or not 0<=issue['comments']<=500):
            raise ValueError('scope')
        rows = []
        for page in range(1,(issue['comments']+99)//100+1):
            rows += read_api(path+'/comments?per_page=100&page='+str(page))
        if (len(rows)!=issue['comments'] or len({r['id'] for r in rows})!=len(rows)
                or any(r.get('issue_url')!=API+path for r in rows)):
            raise ValueError('partial')
        cards[n] = (issue,rows)
    return cards


def epoch(stamp):
    return int(datetime.fromisoformat(stamp.replace('Z','+00:00')).timestamp())


def queue(rows,now):
    """Observe work, including unregistered tasks. No text here authorizes execution."""
    jobs = {}
    active = {}
    for row in sorted(rows,key=lambda r:(r['created_at'],r['id'])):
        if not owner(row) or row.get('issue_url')!=API+'/issues/2':
            continue
        body = row['body'].replace('\r\n','\n')
        number = int(row['id'])
        at = epoch(row['updated_at'])
        edited = row['updated_at']!=row['created_at']
        m = DISPATCH.match(body)
        if m:
            task = m[1]
            if not edited and REPLACED.get(number)==task:
                continue
            versions = VERSION.findall(body)
            # A priority follow-up annotates the active version, not a second job.
            if m[2].startswith('priority') and not versions and task in active and not edited:
                job = jobs[active[task]]
                if job['status'] not in CLOSED:
                    job['priority'] = number
                    continue
            version = versions[0] if len(versions)==1 and not edited else str(number)+'-'+str(at)
            key = task+'@'+version
            # A rejection reopens only the reviewed input. Preserve the previous
            # receipt in the ledger without reporting a second pending review.
            if m[2].startswith('reviewed-fail') and not edited and len(versions)<=1:
                prior = key if versions else active.get(task)
                if prior in jobs and jobs[prior]['status'] in ('engineering-ready','ready','reviewed'):
                    if prior == key:
                        jobs[key].update(status='queued',at=at,returned_by=number)
                        continue
                    jobs[prior].update(status='returned',returned_by=number)
            if key in jobs:
                continue
            active[task] = key
            jobs[key] = dict(task=task,version=version,comment=number,
                            status='review' if edited or len(versions)>1 else 'queued',at=at)
        elif not edited and (followup:=FOLLOWUP.match(body)):
            task,action = followup.groups()
            versions = VERSION.findall(body)
            if len(versions)>1:
                continue
            key = task+'@'+versions[0] if versions else active.get(task)
            if key in jobs and jobs[key]['status'] not in CLOSED+('review',) and at>=jobs[key]['at']:
                if action=='scope clarified':
                    jobs[key]['scope'] = number
                elif jobs[key]['status']=='queued':
                    jobs[key].update(status='dot-owned',owner_comment=number,at=at)
        elif body.startswith('[Local Codex]') and not edited:
            for task,state in RECEIPT.findall(body):
                if task not in active:
                    continue
                versions = VERSION.findall(body)
                if len(versions)>1:
                    continue
                key = task+'@'+versions[0] if versions else active[task]
                if key not in jobs:
                    continue
                job = jobs[key]
                if at<job['at']:
                    continue
                if job['status']=='review' or job['status'] in CLOSED:
                    continue
                job.update(status=state,at=at)
    for v in jobs.values():
        if v['status'] in ('claimed','blocked') and now-v['at']>=INTERVAL:
            v['status'] = 'check-progress' if v['status']=='claimed' else 'retry-review'
    return list(jobs.values())


def open_state(directory):
    directory = directory.expanduser()
    if directory.is_symlink():
        raise ValueError('unsafe path')
    directory.mkdir(parents=True,mode=0o700,exist_ok=True)
    path = directory/'watch.sqlite'
    if path.is_symlink():
        raise ValueError('unsafe database')
    con = sqlite3.connect(path,timeout=5,isolation_level=None)
    con.execute('CREATE TABLE IF NOT EXISTS polls(stamp INTEGER, status TEXT, failures INTEGER, due INTEGER)')
    con.execute('CREATE TABLE IF NOT EXISTS cards(n INTEGER PRIMARY KEY, digest TEXT, count INTEGER)')
    con.execute('CREATE TABLE IF NOT EXISTS tasks(id TEXT PRIMARY KEY, metadata TEXT)')
    return con


def current(con):
    row=con.execute('SELECT * FROM polls ORDER BY rowid DESC LIMIT 1').fetchone()
    last=con.execute("SELECT max(stamp) FROM polls WHERE status='ok'").fetchone()[0]
    return dict(last_success=last,latest=row,interval=INTERVAL,models=0,executions=0,
                counts=dict(con.execute('SELECT n,count FROM cards')),
                open=[json.loads(s) for s, in con.execute('SELECT metadata FROM tasks')
                      if json.loads(s)['status'] not in CLOSED])


def retry_after(exc,now,failures):
    due=now+min(INTERVAL,300*2**min(5,failures-1))
    if isinstance(exc,HTTPError) and exc.code in (403,429) and exc.headers:
        def number(key):
            value=exc.headers.get(key,'')
            return int(value) if re.fullmatch('[0-9]{1,12}',value or '') else 0
        if exc.headers.get('X-RateLimit-Remaining')=='0':
            due=max(due,number('X-RateLimit-Reset')+5)
        due=max(due,now+number('Retry-After'))
    return due


def tick(con,now,fetch=collect,force=False):
    con.execute('BEGIN IMMEDIATE')
    try:
        row = current(con)['latest']
        if row and now<row[3] and (not force or row[2]):
            return 'not-due'
        try:
            cards = fetch()
            if set(cards)!={1,2,3,4}:
                raise ValueError('missing')
            work = queue(cards[2][1],now)
            summary = {}
            for n,(issue,rows) in cards.items():
                parts = [(x['id'],x['updated_at']) for x in [issue]+rows if owner(x)]
                summary[n]=(hashlib.sha256(json.dumps(parts).encode()).hexdigest(),len(rows))
        except (OSError,URLError,ValueError,KeyError,IndexError,AttributeError,TypeError) as exc:
            reason = 'http-'+str(exc.code) if isinstance(exc,HTTPError) else ('network' if isinstance(exc,OSError) else 'invalid')
            fails = 1+int(row[2] if row else 0)
            con.execute('INSERT INTO polls VALUES (?,?,?,?)',(now,reason,fails,retry_after(exc,now,fails)))
            return reason
        # Update atomically. Missing or deleted work stays visible until explicitly reconciled.
        for n,(digest,count) in summary.items():
            con.execute('INSERT OR REPLACE INTO cards VALUES (?,?,?)',(n,digest,count))
        for v in work:
            con.execute('INSERT OR REPLACE INTO tasks VALUES (?,?)',
                        (v['task']+'@'+v['version'],json.dumps(v,sort_keys=True)))
        con.execute('INSERT INTO polls VALUES (?,?,?,?)',(now,'ok',0,now+INTERVAL))
        con.execute('DELETE FROM polls WHERE rowid<(SELECT max(rowid)-720 FROM polls)')
        return 'ok'
    except BaseException:
        con.rollback()
        raise
    finally:
        con.commit()


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--state',type=Path,default=HOME)
    mode=parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--check',action='store_true')
    mode.add_argument('--immediate',action='store_true')
    mode.add_argument('--status',action='store_true')
    args=parser.parse_args()
    os.umask(0o077)
    db=open_state(args.state)
    result='status' if args.status else tick(db,int(time.time()),force=args.immediate)
    print(json.dumps(dict(current(db),action=result),sort_keys=True))
    db.close()
    if result not in ('status','ok','not-due'):
        raise SystemExit(2)
