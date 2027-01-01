"""Market isolation and immutable observations. No quotes, network, writes to the site or notifications."""
import copy
from datetime import datetime, timezone
import json
from pathlib import Path
import tempfile
import unittest

from radar_current import append, expires, lifespan, local, verify, validate_fields, install

DATA = Path(__file__).resolve().parents[1]/'assets'/'data'
NOW = datetime(2026,12,31,8,0,tzinfo=timezone.utc)


def load(key):
    return json.loads((DATA/('radar-current-'+key.lower()+'.json')).read_text(encoding='utf-8'))


def entry(doc):
    row=copy.deepcopy(doc['records'][-1])
    for k in ['issuedAt','validUntil']:
        del row[k]
    return row


class Current(unittest.TestCase):
    def test_published_order_and_gaps(self):
        for key in ('CN','US','CRYPTO'):
            doc=load(key)
            r=verify(doc,key,datetime.now(timezone.utc))['records'][-1]
            if key=='CN':
                self.assertEqual(r['change']['from'],doc['records'][-2]['issuedAt'])
                self.assertEqual(len(r['core']),1)
            else:
                self.assertLessEqual(len(r['core']),3)
                if r['change'] is not None:
                    self.assertEqual(r['change']['from'],doc['records'][-2]['issuedAt'])
            self.assertLessEqual(len(r['watch']),2)

    def test_known_sessions(self):
        self.assertEqual(lifespan('CN','2026-12-17','2026-12-31','2026-12-31'),(11,10))
        self.assertEqual(lifespan('CRYPTO','2026-12-26','2026-12-27','2026-12-31'),(6,1))
        self.assertEqual(expires('CN',local('2026-12-31T15:00:00+08:00','CN')),'2027-01-04T15:00:00+08:00')
        self.assertEqual(expires('US',local('2026-03-06T16:00:00-05:00','US')),'2026-03-09T16:00:00-04:00')
        self.assertEqual(expires('CRYPTO',local('2026-12-31T07:10:00+00:00','CRYPTO')),'2027-01-01T00:00:00+00:00')

    def test_publication_windows(self):
        from radar_current import validate_expiry
        for market,observed,issued,valid,bad in [
                ('US','2026-12-31T16:00:00-05:00','2027-01-01T09:45:01-05:00',
                 '2027-01-04T17:00:00-05:00','2027-01-04T17:00:01-05:00'),
                ('CRYPTO','2027-01-01T12:57:46+00:00','2027-01-01T14:45:01+00:00',
                 '2027-01-01T20:00:00+00:00','2027-01-02T00:00:01+00:00')]:
            times=[local(x,market) for x in (observed,issued)]
            validate_expiry(market,*times,valid)
            for value in (issued,bad):
                with self.assertRaises(ValueError):
                    validate_expiry(market,*times,value)

    def test_no_comparison_on_first_or_false_previous(self):
        d=load('CN')
        for wrong in [None,'2026-12-30T15:00:00+08:00']:
            d['records'][-1]['change']['from']=wrong
            with self.assertRaises(ValueError):
                verify(d,'CN',NOW)
        d['records']=d['records'][1:]
        with self.assertRaises(ValueError):
            verify(d,'CN',NOW)

    def test_limits_replay_and_private_fields(self):
        for field,value in [('status','replay'),('status','missing'),('method','model'),
                            ('issuedAt','2026-12-31T18:00:00+08:00'),('private',1),
                            ('asOf','2026-12-31T07:00:00+00:00'),('context','')]:
            d=load('CN')
            d['records'][-1][field]=value
            with self.assertRaises(ValueError):
                verify(d,'CN',NOW)
        for key in ['US','CN']:
            d=load(key)
            r=d['records'][-1]
            for k in ['core','watch']:
                r[k]*=4
            with self.assertRaises(ValueError):
                verify(d,key,NOW)

    def test_roles_and_first_record(self):
        for k,v in [('days',9),('lag',9),('alertedAt','2026-12-30'),('representatives',[]),
                    ('first','2026-12-30T11:42:07+08:00'),('link','file:///tmp')]:
            d=load('CN')
            d['records'][-1]['core'][0][k]=v
            with self.assertRaises(ValueError):
                verify(d,'CN',NOW)

    def test_failures_do_not_replace_prior(self):
        with tempfile.TemporaryDirectory() as name:
            path=Path(name)/'radar-current-crypto.json'
            original=load('CRYPTO')
            original['records']=original['records'][:1]
            r=entry(original)
            path.write_text(json.dumps(original),encoding='utf-8')
            with self.assertRaisesRegex(ValueError,'unreviewed'):
                install(path,'CRYPTO',original,NOW)
            saved=path.read_bytes()
            for bad in [r,dict(r,asOf='2026-12-30T07:00:00+00:00'),dict(r,status='missing')]:
                with self.assertRaises(ValueError):
                    append(path,'CRYPTO',bad,NOW)
                self.assertEqual(path.read_bytes(),saved)
            with self.assertRaises(ValueError):
                append(path,'US',entry(load('US')),NOW)
            self.assertEqual(path.read_bytes(),saved)

    def test_install_only_next_reviewed_record(self):
        with tempfile.TemporaryDirectory() as name:
            path=Path(name)/'radar-current-cn.json'
            doc=load('CN')
            install(path,'CN',doc,NOW)
            self.assertEqual(json.loads(path.read_text()),doc)
            with self.assertRaisesRegex(ValueError,'not the next'):
                install(path,'CN',doc,NOW)

    def test_verified_empty_market_does_not_invent_a_leader(self):
        d=load('US')
        d['records']=d['records'][:1]
        d['records'][0]['watch']=[]
        self.assertEqual(validate_fields(d,'US',NOW)['records'][0]['core'],[])
        with self.assertRaisesRegex(ValueError,'unreviewed'):
            verify(d,'US',NOW)
        with self.assertRaises(ValueError):
            verify(d,'CRYPTO',NOW)


if __name__=='__main__':
    unittest.main()
