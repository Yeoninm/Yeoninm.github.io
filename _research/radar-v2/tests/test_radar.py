"""Offline regression checks for the price-only and augmented daily radar."""
import unittest
from types import SimpleNamespace
import numpy as np
import pandas as pd
from engine import radar


def panel(n=82, width=10):
    return pd.DataFrame(0., index=pd.bdate_range("2024-01-01", periods=n),
                        columns=[f"s{i:02d}" for i in range(width)])


def evaluate(r, events):
    f = radar.features(r, {}, .08)
    return radar.evaluate(r, {}, f, events, r.index[25], 1, .08, "test")


class RadarTests(unittest.TestCase):
    def test_future_perturbation_preserves_choices_and_mature_events(self):
        rng = np.random.default_rng(131)
        r = panel(126, 22)
        r[:] = rng.normal(.001, .028, r.shape)
        b = r.copy()
        b[:] = rng.uniform(size=r.shape)
        cutoff = 83
        changed, changed_b = r.copy(), b.copy()
        changed.iloc[cutoff:] = rng.normal(.04, .18, changed.iloc[cutoff:].shape)
        changed_b.iloc[cutoff:] = 1 - b.iloc[cutoff:]
        outputs = []
        for returns, breadth in ((r,b), (changed,changed_b), (r.iloc[:cutoff], b.iloc[:cutoff])):
            f = radar.features(returns, {"breadth":breadth, "other":breadth**2}, .08)
            choices = {"mix":radar.mix(f,3)}
            for mask in ("valid","early","quiet"):
                for key,score in f.scores.items():
                    choices[mask,key] = radar.picks(score,getattr(f,mask),3)
            outputs.append((choices,radar.labels(returns,f,.08)))
        first, labels = outputs[0]
        self.assertTrue(labels[:cutoff-5].any())
        for choices, events in outputs[1:]:
            for key in first:
                np.testing.assert_array_equal(first[key][:cutoff], choices[key][:cutoff])
            np.testing.assert_array_equal(labels[:cutoff-5], events[:cutoff-5])

    def test_cooldown_and_slot_budget(self):
        scores = pd.DataFrame([[3.,2.,np.nan]]*14)
        mask = pd.DataFrame(True, index=scores.index, columns=scores.columns)
        mask.iloc[6,0] = False
        pick = radar.picks(scores,mask,1)
        self.assertEqual(np.where(pick[:,0])[0].tolist(), [0,7,13])
        self.assertEqual(np.where(pick[:,1])[0].tolist(), [1,8])
        self.assertFalse(pick[:,2].any())
        self.assertTrue((pick.sum(axis=1) <= 1).all())

    def test_mix_does_not_backfill_or_double_count(self):
        score = pd.DataFrame([[5.,4.,3.,2.]]*13)
        valid = score.notna()
        quiet = valid.copy()
        quiet.iloc[:,:] = False
        quiet.iloc[0,0] = True
        quiet.iloc[6,[0,2]] = True
        f = SimpleNamespace(ret={3:score,5:score}, valid=valid, quiet=quiet)
        pick = radar.mix(f,3)
        self.assertEqual(np.where(pick[0])[0].tolist(), [0,1])
        self.assertEqual(np.where(pick[6])[0].tolist(), [0,1])
        self.assertFalse(radar.mix(f,1)[1:6].any())
        for j in range(4):
            self.assertTrue((np.diff(np.where(pick[:,j])[0])>5).all())

    def test_relative_strength_needs_persistence_and_complete_tail(self):
        def marked(n, reversal=None):
            r = panel(n)
            r.iloc[60,0] = .105
            if reversal is not None:
                r.iloc[reversal,0] = -.12
            return np.where(radar.labels(r, radar.features(r,{},.08),.08))[0].tolist()
        self.assertEqual(marked(82,63), [])       # 2 qualifying follow-through days
        self.assertEqual(marked(82,64), [60])    # 3 qualifying days
        self.assertEqual(marked(65), [])         # still one session short
        self.assertEqual(marked(66), [60])

    def test_event_dedup_is_per_code_and_excludes_20_subsequent_days(self):
        r = panel(114, 25)
        r.iloc[20:,0:2] = .012
        events = radar.labels(r, radar.features(r,{},.08),.08)
        for j in (0,1):
            self.assertEqual(np.where(events[:,j])[0].tolist(), [26,47,68,89])
        self.assertFalse(events[:,2:].any())

    def test_recall_and_alert_denominators_and_boundaries(self):
        # With ties the stable sort picks codes 0..5 cyclically from session 19.
        # Score event dates [35,76] and completed alert windows [25,66].
        r = panel()
        events = np.zeros(r.shape,bool)
        for i,j in ((34,5),(35,0),(39,9),(65,2),(76,4),(77,1)):
            events[i,j] = True
        ev,perf,ledger,_ = evaluate(r,events)
        p = perf.set_index("rule").loc["R5_raw"]
        self.assertEqual((p.events,p.hits,p.recall,p.lead), (4,3,75.,8))
        self.assertEqual(ev.R5_raw_lead.tolist(), [10,0,8,5])
        self.assertEqual((p.early_hits,p.early_n), (2,2))
        self.assertEqual((p.alarms,p.true_alerts), (42,5))
        self.assertEqual(p.fdr, round(100*37/42,3))
        # 420 eligible pairs, 40 within ten days of an event, 37 false alerts.
        self.assertEqual(p.fpr, round(100*37/380,3))
        dates = ledger.loc[ledger.rule=="R5_raw","date"]
        self.assertEqual((dates.min(),dates.max()),tuple(r.index[[25,66]].strftime("%Y-%m-%d")))

    def test_forward_diagnostic_ignores_first_session_after_alert(self):
        for jump in (26,27,36,37):
            r = panel()
            r.iloc[jump,0] = .20
            _,perf,ledger,_ = evaluate(r,np.zeros(r.shape,bool))
            row = ledger.loc[ledger.rule=="R5_raw"].iloc[0]
            self.assertEqual(row.code, "s00")
            self.assertAlmostEqual(row.future_r10,.20 if jump in (27,36) else 0.)
            self.assertTrue(pd.isna(perf.set_index("rule").loc["R5_raw","recall"]))

    def test_missing_return_breaks_full_lookback(self):
        r = panel()
        r.iloc[29,0] = np.nan
        f = radar.features(r,{},.08)
        self.assertTrue(f.valid.iloc[28,0])
        self.assertFalse(f.valid.iloc[29:49,0].any())
        self.assertTrue(f.valid.iloc[49,0])
        for invalid in (-1.,np.inf):
            r.iloc[29,0] = invalid
            with self.assertRaises(ValueError):
                radar.features(r,{},.08)


if __name__ == "__main__":
    unittest.main()
