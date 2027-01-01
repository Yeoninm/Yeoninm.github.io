"""L4 policy tabletop only. No worker, API client, process, timer, credentials or Git writer."""
from dataclasses import dataclass
from unittest import TestCase


@dataclass(frozen=True)
class Grant:
    task: str
    comment: int
    commit: str
    digest: str
    max_cost: int
    attempts: int


class Tabletop:
    def __init__(self,grant):
        self.grant=grant
        self.state='idle'
        self.tries=0
        self.reserved=0

    def reserve(self,request,cost):
        if self.state!='idle' or request!=self.grant:
            return False
        if (type(cost)!=int or cost<=0 or self.reserved+cost>self.grant.max_cost
                or self.tries>=self.grant.attempts):
            return False
        self.state='locked'
        self.tries+=1
        self.reserved+=cost
        return True

    def finish(self,passed,checked_sha,receipt_id):
        if self.state!='locked':
            return False
        self.state='stopped'
        if passed is True and self.grant.commit==checked_sha and type(receipt_id)==int and receipt_id>0:
            self.state='recorded'
            return True
        return False


class OfflinePolicy(TestCase):
    def setUp(self):
        self.task=Grant('test-only',123,'a'*40,'b'*64,10,1)
        self.policy=Tabletop(self.task)

    def test_no_grant_no_reservation(self):
        from dataclasses import replace
        for change in [dict(task='other'),dict(comment=2),dict(commit='c'*40),
                       dict(digest='d'*64),dict(max_cost=11),dict(attempts=2)]:
            self.assertFalse(self.policy.reserve(replace(self.task,**change),1))
        self.assertFalse(self.policy.reserve(self.task,11))
        self.assertFalse(self.policy.reserve(self.task,0))
        self.assertFalse(Tabletop(replace(self.task,attempts=0)).reserve(replace(self.task,attempts=0),1))

    def test_exclusion_failure_and_receipt(self):
        for passed,sha,receipt in [(False,'a',1),(True,'c',1),(True,'a',None),(True,'a',1)]:
            policy=Tabletop(self.task)
            self.assertTrue(policy.reserve(self.task,1))
            self.assertFalse(policy.reserve(self.task,1))
            ok=policy.finish(passed,sha*40,receipt)
            self.assertEqual(ok,passed and sha=='a' and receipt==1)
            self.assertFalse(policy.reserve(self.task,1))
            self.assertFalse(policy.finish(True,'a'*40,1))
