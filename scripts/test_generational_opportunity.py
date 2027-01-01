"""Synthetic fixtures test rule boundaries, not historical investment performance."""
import io
import json
import unittest
from contextlib import redirect_stdout
from datetime import date, datetime, timedelta, timezone
from unittest.mock import patch

import generational_opportunity as g


def prices(values, start=date(2024,1,2), crypto=False):
    rows=[]
    d=start
    for p in values:
        while not crypto and d.weekday()>=5:
            d+=timedelta(days=1)
        rows.append({"date":d.isoformat(),"close":p,"segment":0,"available_at":None})
        d+=timedelta(days=1)
    return rows


def base_index():
    return {"ntm_pe":16,"historical_pe_mean":20,"historical_pe_years":10,"pe_comparable":True,
            "structural_ok":True,"debt_crisis":False,"hy_oas_bp":449,"hy_oas_20d_change_bp":50}


class Price(unittest.TestCase):
    def test_thresholds_and_frozen_peak(self):
        r=prices([100]*252+[85,80,70,60]+[62]*12+[78]*12+[100]*25)
        x=g.price_cycles("NDX",r)
        c=next(c for c in x["cycles"] if c["kind"]=="P1")
        self.assertEqual(c["start"],r[253]["date"])
        self.assertEqual(c["frozen_high"],100)
        self.assertEqual(c["signals"]["D1"]["date"],r[254]["date"])
        self.assertEqual(c["signals"]["D2"]["date"],r[255]["date"])
        self.assertIn("P2",c["signals"])
        self.assertIn("P4",c["signals"])
        self.assertEqual(c["end_reason"],"reset")
        self.assertEqual(x["cycles"][0]["start"],r[252]["date"])
        self.assertEqual(len({e["id"] for group in x["events"] for e in group["signals"]}),
                         sum(len(group["signals"]) for group in x["events"]))

    def test_same_day_levels(self):
        r=prices([100]*252+[60])
        x=g.price_cycles("NDX",r)
        self.assertEqual({e["stage"] for e in x["events"][-1]["signals"]},{"P0-D","P1","D1","D2"})

    def test_crypto_has_no_p0(self):
        r=prices([100]*365+[60,50,40],crypto=True)
        x=g.price_cycles("BTC",r)
        self.assertEqual({c["kind"] for c in x["cycles"]},{"P1"})
        self.assertEqual(set(x["cycles"][0]["signals"]),{"P1","D1","D2"})

    def test_frozen_depth_survives_rolling_peak(self):
        r=prices([100]*252+[69]*252+[59])
        x=g.price_cycles("SOX",r)
        # Rolling peak can fall as the old high leaves the window. Reset might already have occurred:
        # if the cycle is retained the only allowed deep reference remains its original H.
        c=x["cycles"][0]
        self.assertEqual(c["frozen_high"],100)
        for e in c["signals"].values():self.assertEqual(e["frozen_high"],100)

    def test_gap_ends_and_rewarms(self):
        r=prices([100]*252+[79,78,79])
        r[-1]["segment"]=1
        x=g.price_cycles("NDX",r)
        c=next(c for c in x["cycles"] if c["kind"]=="P1")
        self.assertEqual(c["end_reason"],"missing_data")
        self.assertEqual(x["current"]["status"],"warmup")
        self.assertFalse(x["active"])
        self.assertIsNone(g.paper_outcome(r,c,{"P1":1},1))

    def test_paper_next_close_cash_and_mae(self):
        r=prices([100]*252+[79,80,60,100])
        x=g.price_cycles("NDX",r)
        c=next(c for c in x["cycles"] if c["kind"]=="P1")
        o=g.paper_outcome(r,c,{"P1":1},2)
        self.assertAlmostEqual(o["return_pct"],25)
        self.assertAlmostEqual(o["mae_pct"],-25)
        o=g.paper_outcome(r,c,{"P2":1},2)
        self.assertEqual(o["return_pct"],0)
        self.assertEqual(o["invested_fraction"],0)
        self.assertIsNone(g.paper_outcome(r,c,{"P1":1},3))

    def test_prefix_causality(self):
        r=prices([100]*252+[80,70,55]+[65]*30)
        first=g.price_cycles("NDX",r[:255])["events"]
        later=g.price_cycles("NDX",r)["events"]
        self.assertEqual(first,[x for x in later if x["date"]<=r[254]["date"]])

    def test_point_in_time_requires_arrival_calendar(self):
        d={"basis":"price_index","source":"public","revision":"sample","calendar":["2026-01-05"],
           "bars":[{"date":"2026-01-05","close":100,"available_at":"2026-01-05T16:01:00-05:00"}]}
        at=g.stamp("2026-01-05T16:02:00-05:00")
        self.assertEqual(len(g.normalize_prices("NDX",d,at,"point_in_time")),1)
        with self.assertRaises(ValueError):g.normalize_prices("NDX",d,g.stamp("2026-01-05T16:00:00-05:00"),"point_in_time")
        del d["calendar"]
        with self.assertRaises(ValueError):g.normalize_prices("NDX",d,at,"point_in_time")


class VF(unittest.TestCase):
    def test_v_mean_not_percentile_and_exact_cutoffs(self):
        v=base_index()
        v.update(actual_eps_yoy_pct=0,actual_eps_same_basket=True)
        self.assertEqual(g.evaluate_vf("NDX",v)["state"],"BUY-R")
        v["hy_oas_bp"]=450
        self.assertEqual(g.evaluate_vf("NDX",v)["state"],"veto")
        v["hy_oas_bp"]=449
        v["ntm_pe"]=18
        self.assertEqual(g.evaluate_vf("NDX",v)["state"],"P0-V")
        v["ntm_pe"]=20.1
        self.assertEqual(g.evaluate_vf("NDX",v)["state"],"unconfirmed")
        v["pe_percentile_10y"]=30
        v["percentile_comparable"]=True
        self.assertEqual(g.evaluate_vf("NDX",v)["state"],"BUY-R")

    def test_provisional_is_not_strict(self):
        v=base_index()
        v.update(mixed_disclosed_weight_pct=90,mixed_eps_yoy_pct=1,mixed_same_basket=True)
        x=g.evaluate_vf("NDX",v)
        self.assertEqual(x["state"],"BUY-R-P")
        self.assertIsNone(x["F"])
        v["mixed_disclosed_weight_pct"]=89.9
        self.assertEqual(g.evaluate_vf("NDX",v)["state"],"P0-V")
        del v["hy_oas_bp"]
        self.assertNotIn(g.evaluate_vf("NDX",v)["state"],{"BUY-R","BUY-R-P"})

    def test_company_and_crypto_strict(self):
        v=base_index()
        v.update(ttm_operating_profit=100,ttm_fcf=1,quarter_operating_profit_yoy_pct=-20)
        self.assertEqual(g.evaluate_vf("NVDA",v)["state"],"BUY-R")
        v["guidance_revision_pct"]=-5
        self.assertEqual(g.evaluate_vf("NVDA",v)["state"],"veto")
        v={"mvrv_30d_min":1,"sopr_7d_mean":1.01,"spot_etf_exists":True,
           "spot_etf_5d_net_flow":1,"structural_ok":True,"crypto_risk_ok":True}
        self.assertEqual(g.evaluate_vf("BTC",v)["state"],"BUY-R")
        self.assertEqual(g.evaluate_vf("ETH",v)["state"],"unconfirmed")
        v.update(fee_revenue_30d_change_pct=0,value_capture_ok=True)
        self.assertEqual(g.evaluate_vf("ETH",v)["state"],"BUY-R")
        del v["spot_etf_5d_net_flow"]
        self.assertNotEqual(g.evaluate_vf("ETH",v)["state"],"BUY-R")

    def test_confirmed_local_and_crypto_risk_veto_not_unknown(self):
        v={"mvrv_30d_min":1,"sopr_7d_mean":1.01,"spot_etf_exists":True,
           "spot_etf_5d_net_flow":1,"structural_ok":True,"crypto_risk_ok":False}
        self.assertEqual(g.evaluate_vf("BTC",v)["risk"],"veto")
        self.assertEqual(g.evaluate_vf("BTC",v)["state"],"veto")
        del v["crypto_risk_ok"]
        self.assertEqual(g.evaluate_vf("BTC",v)["risk"],"unknown")
        v=base_index()
        v.update(actual_eps_yoy_pct=5,actual_eps_same_basket=True,local_risk_ok=False,
                 orders_profit_collection_ok=True)
        self.assertEqual(g.evaluate_vf("159558",v)["risk"],"veto")
        self.assertEqual(g.evaluate_vf("159558",v)["state"],"veto")
        del v["local_risk_ok"]
        self.assertEqual(g.evaluate_vf("159558",v)["risk"],"unknown")

    def test_same_asset_and_future_evidence(self):
        d={"asset":"NDX","as_of":"2026-01-05","available_at":"2026-01-06T15:00:00+00:00",
           "source":"primary","revision":"v1","value":10}
        at=g.stamp("2026-01-06T16:00:00+00:00")
        self.assertEqual(g.evidence_values("NDX",{"val":d},at)[0],{"val":10})
        with self.assertRaises(ValueError):g.evidence_values("SPX",{"val":d},at)
        with self.assertRaises(ValueError):g.evidence_values("NDX",{"val":d},g.stamp("2026-01-06T14:00:00+00:00"))
        d["proxy"]=True
        self.assertEqual(g.evidence_values("NDX",{"val":d},at)[0],{})


class Overall(unittest.TestCase):
    def test_missing_weights_do_not_reweight(self):
        x=g.score_ab({"ndx_ath_drawdown_pct":30,"vix_20d_peak":35})
        self.assertEqual(x["A"]["score"],15)
        self.assertEqual(x["A"]["measured_max"],25)
        self.assertEqual(x["A"]["range"],[15,40])
        self.assertEqual(x["stage"],"L0")
        self.assertIsNone(x["A"]["scores"]["A2"])

    def test_b3_stability_is_half_improvement_required_for_full(self):
        v=dict(ai_gap_narrowed=True,ai_fcf_stable=True,ai_long_term_demand_ok=True)
        self.assertEqual(g.score_parts(v)["B3"],5)
        v["ai_fcf_improved"]=False
        self.assertEqual(g.score_parts(v)["B3"],5)
        v["ai_fcf_improved"]=True
        self.assertEqual(g.score_parts(v)["B3"],10)
        v["ai_long_term_demand_ok"]=False
        self.assertEqual(g.score_parts(v)["B3"],5)
        self.assertEqual(g.score_parts(dict(ai_gap_narrowed=False,ai_fcf_stable=False,ai_fcf_improved=False))["B3"],0)
        self.assertIsNone(g.score_parts(dict(ai_gap_narrowed=True))["B3"])

    def test_full_gate_requires_prior_and_economics(self):
        v=dict(ndx_ath_drawdown_pct=40,ndx_pe_percentile_10y=20,ndx_percentile_comparable=True,
          hy_oas_60d_peak_bp=600,vix_20d_peak=40,hy_oas_peak_fall_bp=100,
          eps_4w_change_pct=2,eps_positive_two_periods=True,eps_comparable=True,
          ai_gap_narrowed=True,ai_fcf_stable=True,ai_fcf_improved=True,ai_long_term_demand_ok=True,
          ndx_above_ma50=True,ndx_breadth_50d_delta_20d_pp=10,
          real_rate_noncrisis_easing=True,nfci_noncrisis_easing=True,long_term_economics_ok=True)
        self.assertEqual(g.score_ab(v)["stage"],"L3")
        v["prior_l4_confirmation_sessions"]=5
        self.assertEqual(g.score_ab(v)["stage"],"L4")
        v["long_term_economics_ok"]=False
        self.assertEqual(g.score_ab(v)["stage"],"L2")

    def test_old_snapshot_does_not_become_new(self):
        row={"asset":"NDX","as_of":"2026-12-15","available_at":"2026-12-18T12:00:00+00:00",
             "source":"public","revision":"v1","value":18}
        d={"decision_at":"2027-01-02T04:00:00+00:00","previous_decision_at":"2027-01-01T04:00:00+00:00",
           "assets":{"NDX":{"evidence":{"ntm_pe":row}}}}
        f=g.evaluate(d)["assets"]["NDX"]["fundamentals"]
        self.assertEqual(f["newly_available_metrics"],[])
        self.assertTrue(f["baseline_only"])
        self.assertEqual(f["evidence"]["ntm_pe"]["as_of"],"2026-12-15")
        row["available_at"]="2027-01-02T03:00:00+00:00"
        f=g.evaluate(d)["assets"]["NDX"]["fundamentals"]
        self.assertEqual(f["newly_available_metrics"],["ntm_pe"])
        self.assertFalse(f["baseline_only"])
        self.assertFalse(g.evaluate(d)["notification"])

    def test_cli_no_notification_or_publish(self):
        payload={"decision_at":"2027-01-02T04:00:00+00:00","assets":{"NDX":{"evidence":{}}}}
        b=io.StringIO()
        with patch("sys.stdin",io.StringIO(json.dumps(payload))),redirect_stdout(b):g.main(["--input","-"])
        out=json.loads(b.getvalue())
        self.assertEqual(out["schema"],g.SCHEMA)
        self.assertFalse(out["publish"])
        self.assertFalse(out["notification"])
        self.assertEqual(out["overall"]["A"]["range"],[0,50])


if __name__=="__main__":
    unittest.main()
