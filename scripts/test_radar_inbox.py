from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import tempfile
import unittest

import radar_inbox as box


def sample(task='L4'):
    num,stamp,_ = box.APPROVED[task]
    return dict(user={'login':'Yeoninm'},author_association='OWNER',issue_url=box.API+'/issues/2',
                body=f'[Dot][{task}][queued] example',created_at=stamp,updated_at=stamp,id=num)


class ReceiverTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name)
        self.rows = [sample()]
        self.db = box.setup(self.path)
        self.addCleanup(self.db.close)

    def run_poll(self,t=0,sim=box.simulate_once,db=None,**kwargs):
        return box.tick(db or self.db,t,lambda:{2:({},self.rows)},lambda:None,sim,immediate=True,**kwargs)

    def test_authorization(self):
        s = sample()
        self.rows = [dict(s,id=3),dict(s,user={'login':'random'}),dict(s,issue_url='other'),
                     dict(s,author_association='NONE'),dict(s,updated_at='late'),
                     dict(s,body='[Dot][L99][queued] command'),dict(s,body='[Dot][L4][queued]evil')]
        self.assertEqual(self.run_poll(),dict(dry_run=True,model_calls=0,executions=0,receipts=[],poll='ok'))
        self.rows += [s,dict(s,body='[Local Codex][L2][ready] ok\n\n[Local Codex][L4][claimed] ok')]
        self.assertEqual(self.run_poll()['executions'],0)

    def test_serialized_restart(self):
        self.rows *= 2
        def process(_):
            db = box.setup(self.path)
            try:
                return self.run_poll(db=db)
            finally:
                db.close()
        with ThreadPoolExecutor(4) as pool:
            reports = list(pool.map(process,range(8)))
        self.assertEqual(sum(x['executions'] for x in reports),1)
        self.assertEqual(sum('claimed' in c for x in reports for c in x['receipts']),1)
        self.assertEqual(process(0)['executions'],0)
        self.rows.append(sample('L5-R1'))
        self.assertEqual(process(0)['executions'],1)

    def test_poll_constraints(self):
        def fail():
            raise PermissionError('private detail')
        def check(t):
            return box.tick(self.db,t,fail,lambda:None,box.simulate_once,immediate=True)['poll']
        self.assertEqual(check(0),'blocked')
        self.assertEqual(check(1),'backoff')
        for n in range(1,5):
            check(3600*n)
        self.assertEqual(self.run_poll(90000)['poll'],'paused')
        self.assertEqual(self.run_poll(90001,resume=True)['executions'],1)
        self.assertEqual(box.tick(self.db,90002,fail,fail,None)['poll'],'not_due')

    def test_job_backoff(self):
        def fail(*_):
            raise RuntimeError('sensitive')
        report = self.run_poll(0,fail)
        self.assertNotIn('sensitive',str(report))
        self.assertEqual(self.run_poll(1)['executions'],0)
        self.assertEqual(self.run_poll(301,fail)['executions'],1)
        self.assertEqual(self.run_poll(902,fail)['executions'],1)
        self.assertEqual(self.run_poll(10000)['executions'],0)
        self.assertEqual(self.run_poll(10001,resume=True)['executions'],1)
