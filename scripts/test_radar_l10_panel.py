"""Boundary and causal checks for the private L10 refresh."""
import unittest
import numpy as np
import pandas as pd

from radar_l10_panel import dates
from radar_forward import candidates
from radar_reconcile import pick


class Panels(unittest.TestCase):
    def test_no_duplicate_or_gap_or_infinite(self):
        d=pd.date_range('2026-01-01',periods=6)
        p=pd.DataFrame({'a':range(6)},index=d)
        dates(p,d)
        for other in [p.drop(d[2]),p.iloc[::-1],p.assign(a=np.inf),p.assign(a=np.nan),
                      pd.concat([p,p]),pd.concat([p,p],axis=1)]:
            with self.assertRaises(ValueError):
                dates(other,d)

    def test_selection_independent_of_future(self):
        rng=np.random.default_rng(723)
        p=pd.DataFrame(np.exp(rng.normal(0,.02,(200,18)).cumsum(axis=0)))
        def run(frame):
            scores,pools=candidates(frame,.08)
            return pick(scores['R5'],pools['new'],3)
        a=run(p)
        p.iloc[117:]*=4
        np.testing.assert_array_equal(a[:117],run(p)[:117])
        self.assertTrue(a[:117].any())
