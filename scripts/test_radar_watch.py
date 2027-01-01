import tempfile
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch
from urllib.error import HTTPError

import radar_watch as w


def comment(n=77,task='L8-COVERAGE',text=None):
    at='2027-01-01T00:00:00Z'
    return dict(user=dict(login='Yeoninm',id=w.OWNER_ID),issue_url=w.API+'/issues/2',
                author_association='OWNER',created_at=at,updated_at=at,id=n,
                body=text or f'[Dot][{task}][queued] example')


def cards(*rows):
    return {i:(comment(i),list(rows) if i==2 else []) for i in (1,2,3,4)}


class Watch(TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.con=w.open_state(Path(tmp.name))
        self.addCleanup(self.con.close)
        self.t=w.epoch(comment()['created_at'])

    def test_long_ids_and_priority_not_commands(self):
        rows=[comment(1,'L5-RELEASE-02'),comment(2,'L9-V1-FRESHNESS'),comment(),
              comment(78,text='[Dot][L8-COVERAGE][priority / implementation-ready] never run me')]
        jobs=w.queue(rows,self.t)
        self.assertEqual([j['task'] for j in jobs],['L5-RELEASE-02','L9-V1-FRESHNESS','L8-COVERAGE'])
        self.assertEqual(jobs[-1]['priority'],78)
        self.assertNotIn('never run me',str(jobs))

    def test_product_review_stays_open(self):
        rows=[comment(1,text='[Dot][L9-PRODUCT-01][P0 / implementation-ready] gate'),
              comment(2,'RADAR-ACCEPT-01'),comment(3,'RADAR-OTHER-01'),
              comment(4,text='[Local Codex][L9-PRODUCT-01][engineering-ready] pending audit')]
        self.assertEqual([(r['task'],r['status']) for r in w.queue(rows,self.t)],
                         [('L9-PRODUCT-01','engineering-ready'),('RADAR-ACCEPT-01','queued')])

    def test_return_replaces_pending_receipt_and_scope_is_attached(self):
        rows=[comment(1,text='[Dot][L9-PRODUCT-01][P0 / implementation-ready] gate'),
              comment(2,text='[Local Codex][L9-PRODUCT-01][engineering-ready] candidate'),
              comment(3,text='[Dot][L9-PRODUCT-01][reviewed-fail / implementation-ready] retry'),
              comment(4,text='[Dot][L9-EXISTING-QUALITY-01][priority / scope restriction] defect'),
              comment(5,text='[Dot][L9-EXISTING-QUALITY-01][scope clarified] same work'),
              comment(6,text='[Local Codex][L9-PRODUCT-01][claimed] gate\n'
                             '[Local Codex][L9-EXISTING-QUALITY-01][claimed] history')]
        self.assertEqual(w.tick(self.con,self.t,lambda:cards(*rows[:2])),'ok')
        self.assertEqual(w.tick(self.con,self.t+60,lambda:cards(*rows),force=True),'ok')
        work=sorted(w.current(self.con)['open'],key=lambda j:j['comment'])
        self.assertEqual([(j['comment'],j['status']) for j in work],[(3,'claimed'),(4,'claimed')])
        self.assertEqual(work[-1]['scope'],5)
        self.assertEqual(w.queue(rows,self.t)[0]['returned_by'],3)

    def test_return_with_explicit_input_does_not_reopen_other_versions(self):
        v='\ninput='+'a'*40
        rows=[comment(1,text='[Dot][L9-R2][queued] original'+v),
              comment(2,text='[Local Codex][L9-R2][engineering-ready] sent'+v),
              comment(3,text='[Dot][L9-R2][queued] another\ninput='+'b'*40),
              comment(4,text='[Dot][L9-R2][reviewed-fail / implementation-ready] retry'+v),
              comment(5,text='[Local Codex][L9-R2][claimed] repair'+v)]
        jobs=w.queue(rows,self.t)
        self.assertEqual([j['status'] for j in jobs],['claimed','queued'])
        self.assertEqual(jobs[0]['returned_by'],4)
        self.assertNotIn('returned_by',jobs[1])

    def test_owner_handoff_and_invalid_returns(self):
        a=comment(1,'L9-CURRENT')
        b=comment(2,text='[Dot][L9-CURRENT][claimed] taken')
        c=comment(3,text='[Dot][L9-CURRENT][reviewed-fail / implementation-ready] retry')
        self.assertEqual(w.queue([a,b],self.t)[0]['status'],'dot-owned')
        self.assertEqual(w.queue([a,dict(b,author_association='MEMBER')],self.t)[0]['status'],'queued')
        self.assertFalse(w.queue([dict(c,issue_url='elsewhere')],self.t))
        self.assertFalse(w.queue([comment(4,text='[Dot][L9][scope clarified] context only')],self.t))
        edited=dict(c,updated_at='2027-01-01T00:10:00Z')
        self.assertEqual(w.queue([edited],self.t)[0]['status'],'review')

    def test_scope_and_edited(self):
        row=comment()
        bad=[dict(row,author_association='MEMBER'),dict(row,issue_url='other'),dict(row,user=dict(id=0,login='Yeoninm')),
             comment(2,'L1-../'),comment(3,text='[Dot][L8][queued]invalid'),comment(4,text='[Dot][L9][fixture] data')]
        self.assertFalse(w.queue(bad,self.t))
        edited=dict(row,updated_at='2027-01-01T00:10:00Z')
        self.assertEqual(w.queue([edited],self.t+601)[0]['status'],'review')

    def test_recovery_and_revisions(self):
        for state,new in [('claimed','check-progress'),('blocked','retry-review')]:
            rows=[comment(),comment(79,text='[Local Codex][L8-COVERAGE]['+state+'] ok')]
            self.assertEqual(w.queue(rows,self.t)[0]['status'],state)
            self.assertEqual(w.queue(rows,self.t+7201)[0]['status'],new)
            rows.append(comment(80,text='[Local Codex][L8-COVERAGE][ready] sent'))
            self.assertEqual(w.queue(rows,self.t+9999)[0]['status'],'ready')
            self.assertEqual(w.queue(rows+[comment(81)],self.t+9999)[1]['status'],'queued')

    def test_versions_and_receipts(self):
        pattern='[Dot][L9-R2][queued] example\ninput='
        a=comment(1,text=pattern+'a'*40)
        b=comment(2,text=pattern+'a'*40)
        c=comment(3,text=pattern+'b'*40)
        ready=comment(4,text='[Local Codex][L9-R2][ready] test\ninput='+'a'*40)
        self.assertEqual(len(w.queue([a,b],self.t)),1)
        self.assertEqual([v['status'] for v in w.queue([a,b,c,ready],self.t)],['ready','queued'])

    def test_throttle_no_side_effects(self):
        def fail():
            self.fail('duplicate network request')
        self.assertEqual(w.tick(self.con,self.t,lambda:cards()),'ok')
        self.assertEqual(w.tick(self.con,self.t+12,fail),'not-due')
        data=w.current(self.con)
        self.assertEqual((data['models'],data['executions'],data['open']),(0,0,[]))

    def test_partial_failure_preserves_state(self):
        w.tick(self.con,self.t,lambda:cards(comment()))
        initial=w.current(self.con)
        def offline():
            raise HTTPError('secret',403,'redacted',None,None)
        self.assertEqual(w.tick(self.con,self.t+7200,offline),'http-403')
        self.assertEqual(w.current(self.con)['open'],initial['open'])
        self.assertEqual(w.tick(self.con,self.t+7250,offline,True),'not-due')
        self.assertEqual(w.tick(self.con,self.t+8100,lambda:{}),'invalid')
        self.assertEqual(w.current(self.con)['last_success'],self.t)
        self.assertNotIn('secret',str(w.current(self.con)))
        self.assertEqual(w.tick(self.con,self.t+14400,lambda:cards(comment())),'ok')
        self.assertEqual(len(w.current(self.con)['open']),1)

    def test_reject_inconsistent_api(self):
        issue=dict(comment(),number=1,repository_url=w.API,state='open',comments=1)
        with patch.object(w,'read_api',side_effect=[issue,[]]), self.assertRaises(ValueError):
            w.collect()
        with patch.object(w,'read_api',return_value=dict(issue,repository_url='wrong')), self.assertRaises(ValueError):
            w.collect()

    def test_priority_queue_is_visible_once_and_never_executes_text(self):
        task='L10-BACKTEST-01'
        rows=[comment(1,text=f'[Dot][{task}][priority / queued] private input'),
              comment(2,text=f'[Local Codex][{task}][claimed] in progress'),
              comment(3,text=f'[Dot][{task}][priority / queued] update')]
        self.assertEqual(w.tick(self.con,self.t,lambda:cards(*rows)),'ok')
        state=w.current(self.con)
        self.assertEqual([(a['task'],a['comment'],a['status'],a['priority']) for a in state['open']],
                         [(task,1,'claimed',3)])
        self.assertNotIn('private input',str(state))
        self.assertEqual((state['models'],state['executions']),(0,0))

    def test_rate_limit_reset_preserves_state_and_cannot_be_forced(self):
        self.assertEqual(w.tick(self.con,self.t,lambda:cards(comment())),'ok')
        previous=w.current(self.con)['open']
        now=self.t+7200
        headers={'X-RateLimit-Remaining':'0','X-RateLimit-Reset':str(now+1800),'Retry-After':'600'}
        def limited():
            raise HTTPError(w.API,403,'limit',headers,None)
        self.assertEqual(w.tick(self.con,now,limited),'http-403')
        self.assertEqual(w.current(self.con)['latest'][3],now+1805)
        self.assertEqual(w.tick(self.con,now+900,limited,True),'not-due')
        self.assertEqual(w.current(self.con)['open'],previous)
        self.assertEqual(w.tick(self.con,now+1805,lambda:cards(comment())),'ok')
        self.assertEqual(w.current(self.con)['latest'][2],0)
