"""Shadow interface for Dot. Pure functions, never publishes or delivers alerts."""
from datetime import date, datetime, time, timedelta
from hashlib import sha256
import json
import re
from zoneinfo import ZoneInfo

from radar_core import BENCH, PANELS, VERSION, sessions

SCHEMA = 'radar.signal/1'
FIELDS = ('market', 'universe_id', 'benchmark_id', 'rule_version')
CLOSE = {'CN': ('Asia/Shanghai', 15), 'US': ('America/New_York', 16), 'CRYPTO': ('UTC', 24)}
ID = re.compile(r'[a-zA-Z0-9][a-zA-Z0-9./:_-]{0,127}')


def stamp(value):
    x = datetime.fromisoformat(value.replace('Z', '+00:00'))
    if x.tzinfo is None or 'T' not in value:
        raise ValueError('offset required')
    return x


def close(market, day):
    zone, hour = CLOSE[market]
    local = date.fromisoformat(day)
    if local.isoformat() != day:
        raise ValueError('date format')
    if market != 'CRYPTO' and day not in sessions(market, day):
        raise ValueError('not a session')
    return datetime.combine(local, time(), ZoneInfo(zone)) + timedelta(hours=hour)


def expected(market, at):
    zone, hour = CLOSE[market]
    decision = stamp(at).astimezone(ZoneInfo(zone))
    day = decision.date()
    if market != 'CRYPTO' and day.year not in (2025, 2026, 2027):
        raise ValueError('calendar unavailable')
    day -= timedelta(days=int(decision.hour < hour))
    return day.isoformat() if market == 'CRYPTO' else sessions(market, day.isoformat())[-1]


def signal_id(doc, code):
    # Stable for reordering, repeated observations and same-session corrections.
    key = [SCHEMA, *(doc[k] for k in FIELDS), doc['session'], code]
    return sha256(json.dumps(key, separators=(',', ':')).encode()).hexdigest()[:32]


def accept(previous, doc, scope, decision_at):
    """Return (last good document, new signal ids, reason). State is per scope."""
    def hold(reason):
        return previous, (), reason
    try:
        if doc['schema'] != SCHEMA or set(scope) != set(FIELDS):
            return hold('schema')
        if any(not ID.fullmatch(doc[k]) or doc[k] != scope[k] for k in FIELDS):
            return hold('scope')
        status = doc['data_status']
        if status != 'official':
            return hold(status if status in ('missing', 'replay', 'stale') else 'status')
        day = doc['session']
        market = doc['market']
        if day != expected(market, decision_at):
            return hold('session')
        available = stamp(doc['available_at'])
        if not close(market, day) <= available <= stamp(decision_at):
            return hold('arrival')
        rev = doc['source_revision']
        if type(rev) is not int or rev < 1:
            return hold('revision')
        size = doc['expected_count']
        if type(size) is not int or size < 1 or type(doc['observed_count']) is not int or doc['observed_count'] != size:
            return hold('coverage')
        if not isinstance(doc['signals'], list) or len(doc['signals']) > size:
            return hold('signals')
        ids = []
        for item in doc['signals']:
            code = item['code']
            if not ID.fullmatch(code) or item['signal_id'] != signal_id(doc, code):
                return hold('identity')
            ids.append(item['signal_id'])
        if len(ids) != len(set(ids)):
            return hold('duplicate')
        if previous is not None:
            if any(previous[k] != scope[k] for k in FIELDS) or previous['schema'] != SCHEMA:
                return hold('scope')
            if previous['session'] >= day or stamp(previous['available_at']) >= available:
                return hold('revision' if previous['session'] == day and rev != previous['source_revision']
                            else 'already_seen')
        return doc, tuple(ids), 'accepted'
    except (KeyError, ValueError, TypeError, IndexError, AttributeError, OverflowError):
        return hold('invalid')


def replay(snapshot, market, observed_at, revision):
    """Convert existing private rs-1 panels. Observation time is never backdated."""
    block = snapshot['markets'][market]
    if snapshot['schema'] != 2 or snapshot['version'] != VERSION or market not in PANELS:
        raise ValueError('wrong input')
    rows = block['rows']
    if len(rows) != len(PANELS[market]) or {x['id'] for x in rows} != set(PANELS[market]):
        raise ValueError('pool mismatch')
    if stamp(observed_at) < close(market, block['date']):
        raise ValueError('not closed')
    doc = dict(schema=SCHEMA, market=market, session=block['date'], available_at=observed_at,
               universe_id='fixed-'+market+'-1', benchmark_id=BENCH[market], rule_version=VERSION,
               source_revision=revision, data_status='replay', expected_count=len(PANELS[market]),
               observed_count=len(rows), signals=[])
    doc['signals'] = [dict(code=x['id'], signal_id=signal_id(doc, x['id'])) for x in rows
                      if x['age'] == 0 and x['signal'] == block['date']]
    return doc


def choose(ranked, blocked, evidence, as_of, k):
    """G2-01 sensitivity only. Require both point-in-time theme and member proof."""
    known, uncertain = {}, set()
    for entry in evidence:
        if stamp(entry['available_at']) > stamp(as_of):
            continue
        code = entry['code']
        value = (entry.get('theme'), entry.get('members_digest'))
        if not all(value) or (code in known and known[code] != value):
            uncertain.add(code)
        else:
            known[code] = value

    def key(code):
        if code not in known or code in uncertain:
            uncertain.add(code)
            return ('code', code)
        return ('theme', *known[code])

    used = {key(code) for code in blocked}
    picked = []
    for code in ranked:
        group = key(code)
        if group not in used and len(picked) < k:
            picked.append(code)
            used.add(group)
    return picked, sorted(uncertain)


def admit(previous, doc, scope, decision_at, *, manifest, observation):
    """Integration boundary. Supply two independent trusted records, never fields from doc."""
    checked = accept(previous,doc,scope,decision_at)
    if checked[2] != 'accepted':
        return checked
    try:
        if (manifest['universe_id'] != scope['universe_id'] or manifest['market'] != scope['market']
                or not manifest['valid_from'] <= doc['session'] <= manifest['valid_until']
                or stamp(manifest['available_at']) > stamp(decision_at)):
            return previous, (), 'manifest'
        approved, observed = manifest['codes'], observation['codes']
        if (not isinstance(approved,list) or not isinstance(observed,list)
                or len(set(approved)) != len(approved) or set(approved) != set(observed)
                or len(observed) != len(approved) or len(approved) != doc['expected_count']
                or any(item['code'] not in approved for item in doc['signals'])):
            return previous, (), 'universe'
        if (any(observation[k] != doc[k] for k in (*FIELDS,'session','source_revision'))
                or observation['data_status'] != 'official'
                or stamp(observation['received_at']) != stamp(doc['available_at'])
                or {x['code'] for x in doc['signals']} != set(observation['triggered_codes'])):
            return previous, (), 'observation'
    except (KeyError, ValueError, TypeError, AttributeError, OverflowError):
        return previous, (), 'unverified'
    return checked
