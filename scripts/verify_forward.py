"""Offline synthetic checks for the frozen forward study. Run explicitly with pandas/numpy."""
import unittest

import numpy as np
import pandas as pd

from radar_forward import (candidates, change, count_hits, follow, group_windows,
                           outcomes, paired, percentile, pick, strong)


def panel(n=80):
    return pd.DataFrame(100.,index=pd.date_range('2025-11-01',periods=n),
                        columns=[f'C{i:02d}' for i in range(20)])


class Prospective(unittest.TestCase):
    def test_prefix_unchanged(self):
        x = panel()
        x.iloc[:,:] = np.random.default_rng(8).lognormal(0,.007,x.shape).cumprod(axis=0)
        y = x.copy()
        y.iloc[61:,:8] *= 20
        a,p = candidates(x,.08)
        b,q = candidates(y,.08)
        for name in a:
            np.testing.assert_array_equal(pick(a[name],p['new'],3)[:61],pick(b[name],q['new'],3)[:61])
        for name in p:
            pd.testing.assert_frame_equal(p[name].iloc[:61],q[name].iloc[:61])

    def test_gap_is_not_a_hit(self):
        x = panel()
        x.iloc[41:,0] = 155.
        good,done,r,xs = outcomes(x,.08)
        self.assertTrue(done[40,0])
        self.assertEqual((r[40,0],xs[40,0]),(0,0))
        self.assertFalse(good[40,0])

    def test_exact_hold_and_truncation(self):
        x = panel()
        x.iloc[51:54,0] = [111,105,105]
        self.assertFalse(outcomes(x,.08)[0][40,0])
        x.iloc[56,0] = 104
        self.assertTrue(outcomes(x,.08)[0][40,0])
        self.assertFalse(outcomes(x.iloc[:56],.08)[1][40,0])
        x.iloc[52,0] = np.nan
        self.assertFalse(outcomes(x,.08)[1][40,0])

    def test_no_shift_or_forward_fill(self):
        x = panel()
        x.iloc[13,0] = np.nan
        self.assertTrue(np.isnan(change(x,10).iat[22,0]))
        _,pool = candidates(x,.08)
        self.assertTrue(pool['insufficient'].iat[42,0])
        self.assertTrue(pool['new'].iat[43,0])
        self.assertTrue(pool['insufficient'].iat[28,1])
        self.assertTrue(pool['new'].iat[29,1])
        self.assertTrue((sum(p.astype(int) for p in pool.values())==1).all().all())

    def test_no_future_retention_in_exclusion(self):
        x = panel()
        x.iloc[35,0] = 113
        _,p = candidates(x,.08)
        self.assertTrue(p['restart'].iat[54,0])
        self.assertTrue(p['new'].iat[55,0])

    def test_anchor_does_not_slide(self):
        win = np.zeros((65,2),bool)
        win[[1,8,21,22,40,43],0] = True
        group,refs = group_windows(win)
        self.assertEqual([d for d,c in refs],[1,22,43])
        selected = np.zeros_like(win)
        selected[[1,8,23],0] = True
        windows,(ids,indices) = count_hits(group,selected)
        self.assertEqual((windows,len(ids),indices.tolist()),(2,1,[0]))

    def test_first_credit_keeps_original_month(self):
        groups = np.array([[-1],[-1],[3],[3],[-1],[7]])
        total,(ids,positions) = count_hits(groups,np.ones_like(groups,dtype=bool))
        self.assertEqual((total,ids.tolist(),positions.tolist()),(3,[3,7],[2,5]))
        y = paired(np.array(['a','a','b','b','c','c']),1,np.bincount(positions,minlength=6),np.zeros(6))
        self.assertEqual(y['monthly'],{'a':[0,2],'b':[1,2],'c':[1,2]})

    def test_benchmark_and_ties(self):
        # The full median moves by 8%. Substituting a flat benchmark would give a false hit.
        r = pd.DataFrame([[.14]+[.08]*19])
        self.assertFalse(strong(r,.08).iat[0,0])
        self.assertEqual(percentile(r).iat[0,1],.5)
        r.iloc[0,1:] = 0
        self.assertTrue(strong(r,.08).iat[0,0])
        x = np.ones((10,2))
        ind = pick(x,x>0,1)
        self.assertEqual(np.argwhere(ind).tolist(),[[0,0],[1,1],[6,0],[7,1]])

    def test_drawdown_pairing(self):
        x = panel()
        x.iloc[10:14,0] = [90.,100.,150.,75.]
        result = follow(x,np.array([10,79]),np.array([0,0]),2)
        self.assertEqual(result['pending'],1)
        self.assertAlmostEqual(result['drawdown']['mean'],-.5)
        a = np.arange(4)
        test = paired(np.array(['a','a','b','b']),3,a,a)
        self.assertEqual(test['interval'],[0,0])


if __name__=='__main__':
    unittest.main()
