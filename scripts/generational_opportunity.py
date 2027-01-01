"""Frozen opportunity research rules v1 / v1.1 / v1.2. No network, orders or notifications."""
from __future__ import annotations

import argparse
import json
import math
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from statistics import mean
from zoneinfo import ZoneInfo

VERSION = "1.2"
SCHEMA = "generational-opportunity/1.2"
INDEXES = {"NDX", "SPX", "SOX"}
STOCKS = {"NVDA", "GOOGL", "MSFT", "AMZN", "META", "AVGO", "TSM"}
ETF = "159558"
CRYPTO = {"BTC", "ETH"}
ASSETS = INDEXES | STOCKS | {ETF} | CRYPTO
A_WEIGHTS = {"A1": 15, "A2": 15, "A3": 10, "A4": 10}
B_WEIGHTS = {"B1": 10, "B2": 15, "B3": 10, "B4": 10, "B5": 5}


def day(s):
    d = date.fromisoformat(s)
    if d.isoformat() != s:
        raise ValueError("date must be YYYY-MM-DD")
    return d


def stamp(s):
    d = datetime.fromisoformat(s.replace("Z", "+00:00"))
    if d.tzinfo is None:
        raise ValueError("time must carry offset")
    return d


def numeric(x):
    return type(x) in (int, float) and math.isfinite(x)


def ge(x, threshold):
    return x > threshold or math.isclose(x, threshold, rel_tol=0, abs_tol=1e-10)


def le(x, threshold):
    return x < threshold or math.isclose(x, threshold, rel_tol=0, abs_tol=1e-10)


def truth(x):
    return x if type(x) is bool else None


def logical_and(*xs):
    if any(x is False for x in xs):
        return False
    return True if all(x is True for x in xs) else None


def logical_or(*xs):
    if any(x is True for x in xs):
        return True
    return False if all(x is False for x in xs) else None


def cmp(x, op, threshold):
    return op(x, threshold) if numeric(x) else None


@dataclass(frozen=True)
class Config:
    threshold: float
    lookback: int
    ma: int
    lag: int
    reset: int
    ma3: int
    lag3: int
    gap: int
    early: float | None


def config(asset):
    if asset not in ASSETS:
        raise ValueError("unsupported asset")
    if asset in CRYPTO:
        return Config(40 if asset == "BTC" else 50, 365, 30, 14, 30, 60, 28, 3, None)
    large = asset in {"NDX", "SPX"}
    return Config(20 if large else 30, 252, 20, 10, 20, 50, 20, 8, 15 if large else 25)


def local_zone(asset):
    return ZoneInfo("UTC" if asset in CRYPTO else "Asia/Shanghai" if asset == ETF else "America/New_York")


def drawdown_pct(price, high):
    return max(0., 100 * (1 - price/high))


def market_close(asset, session):
    """Conservative normal close; exact historical early close is supplied by upstream availability."""
    if asset in CRYPTO:
        return datetime.combine(session + timedelta(days=1), datetime.min.time(), timezone.utc)
    return datetime.combine(session, datetime.min.time(), local_zone(asset)) + timedelta(hours=15 if asset == ETF else 16)


def normalize_prices(asset, payload, decision, mode):
    """Accept one validated price basis and ordered observations, never fill missing data."""
    cfg = config(asset)
    basis = {"price_index"} if asset in INDEXES else {"split_adjusted_close"} if asset in STOCKS else {"adjusted_etf_close"} if asset == ETF else {"fixed_daily_reference"}
    if payload.get("basis") not in basis or not payload.get("source") or not payload.get("revision"):
        raise ValueError("price basis, source and revision required")
    if mode not in {"point_in_time", "retrospective"}:
        raise ValueError("invalid mode")
    calendar = payload.get("calendar")
    cal_index = None
    if calendar is not None:
        cal = [day(x) for x in calendar]
        if cal != sorted(set(cal)):
            raise ValueError("calendar must be sorted and unique")
        if any(x.weekday() >= 5 for x in cal) and asset not in CRYPTO:
            raise ValueError("stock calendar includes weekend")
        cal_index = {x:i for i,x in enumerate(cal)}
    if mode == "point_in_time" and asset not in CRYPTO and cal_index is None:
        raise ValueError("point-in-time equities require a verified exchange calendar")
    rows = []
    previous_day = None
    previous_available = None
    segment = 0
    for item in payload.get("bars", []):
        d = day(item["date"])
        p = item["close"]
        if not numeric(p) or p <= 0 or previous_day is not None and d <= previous_day:
            raise ValueError("prices must be positive, sorted and unique")
        if asset not in CRYPTO and d.weekday() >= 5:
            raise ValueError("remove non-session observations before replay")
        if cal_index is not None and d not in cal_index:
            raise ValueError("observation not in supplied calendar")
        av = stamp(item["available_at"]) if item.get("available_at") else None
        cutoff = stamp(item["closed_at"]) if item.get("closed_at") else market_close(asset, d)
        if cutoff.astimezone(local_zone(asset)).date() not in ({d, d+timedelta(days=1)} if asset in CRYPTO else {d}):
            raise ValueError("close clock and date mismatch")
        if asset not in CRYPTO and d > decision.astimezone(local_zone(asset)).date():
            raise ValueError("future price date")
        if mode == "point_in_time":
            if av is None or av < cutoff or av > decision:
                raise ValueError("price not available on decision")
            if previous_available is not None and av < previous_available:
                raise ValueError("revision/backfill cannot masquerade as a timely observation")
        else:
            if d > decision.astimezone(local_zone(asset)).date():
                raise ValueError("future date in retrospective replay")
        if previous_day is not None:
            elapsed = (d - previous_day).days
            if elapsed > cfg.gap or (cal_index is not None and cal_index[d] != cal_index[previous_day] + 1):
                segment += 1
            elif asset in CRYPTO and elapsed != 1 and mode == "point_in_time":
                segment += 1
        rows.append({"date":d.isoformat(), "close":float(p), "segment":segment,
                     "available_at": av.isoformat() if av else None})
        previous_day = d
        previous_available = av
    return rows


def price_cycles(asset, rows, *, early_enabled=True, override_threshold=None):
    """One forward walk. Price regression/strategy outcomes are computed separately."""
    cfg = config(asset)
    threshold = cfg.threshold if override_threshold is None else override_threshold
    if not numeric(threshold) or not 0 < threshold < 100:
        raise ValueError("bad threshold")
    levels = {"P1": threshold}
    if cfg.early is not None and early_enabled:
        levels["P0-D"] = cfg.early
    cycles, events = [], []
    active = {name:None for name in levels}
    windows = []
    segment = None
    current = None

    def emit(cycle, name, i, dd, mean_price=None):
        row = rows[i]
        signal = {"id":f"{asset}/{name}/{row['date']}", "asset":asset, "stage":name,
                  "date":row["date"], "index":i, "close":row["close"],
                  "drawdown_pct":dd, "available_at":row["available_at"], "mean":mean_price,
                  "cycle_start":cycle["start"], "frozen_high":cycle["frozen_high"]}
        cycle["signals"][name] = signal
        events.append(signal)

    for i, row in enumerate(rows):
        if row["segment"] != segment:
            for c in active.values():
                if c is not None:
                    c["end_reason"] = "missing_data"
                    c["end_index"] = i - 1
            active = {name:None for name in levels}
            windows = []
            segment = row["segment"]
        p = row["close"]
        windows.append(p)
        if len(windows) < cfg.lookback:
            current = {"date":row["date"], "close":p, "drawdown_pct":None,
                       "rolling_high":None, "status":"warmup", "available_at":row["available_at"]}
            continue
        high = max(windows[-cfg.lookback:])
        dd = drawdown_pct(p, high)
        ma = mean(windows[-cfg.ma:])
        current = {"date":row["date"], "close":p, "drawdown_pct":dd, "rolling_high":high,
                   "mean":ma, "status":"evaluated", "available_at":row["available_at"]}
        for start_name, cutoff in levels.items():
            c = active[start_name]
            if c is None and ge(dd, cutoff):
                c = {"kind":start_name, "start":row["date"], "start_index":i,
                     "frozen_high":high, "low":p, "low_index":i, "recovery":0,
                     "signals":{}, "end_reason":None, "end_index":None}
                active[start_name] = c
                cycles.append(c)
                emit(c, start_name, i, dd)
            if c is None:
                continue
            if p < c["low"]:
                if "P2" in c["signals"] and "P2-low-breached" not in c["signals"]:
                    # Page does not quantify "material deterioration"; report breach, not confirmed invalidation.
                    emit(c, "P2-low-breached", i, dd)
                c["low"], c["low_index"] = p, i
            lag = (day(row["date"]) - day(rows[c["low_index"]]["date"])).days if asset in CRYPTO else i - c["low_index"]
            c["recovery"] = c["recovery"] + 1 if dd < cutoff/2 and not ge(dd,cutoff/2) else 0
            repair = "P2" if start_name == "P1" else "P0-R"
            if repair not in c["signals"] and p > ma and lag >= cfg.lag and ge(dd, cutoff/2):
                emit(c, repair, i, dd, ma)
            if start_name == "P1":
                frozen_dd = drawdown_pct(p, c["frozen_high"])
                for deep, extra in (("D1",10),("D2",20)):
                    if deep not in c["signals"] and ge(frozen_dd, cutoff + extra):
                        emit(c, deep, i, frozen_dd)
                if "P2" in c["signals"] and lag >= cfg.lag3:
                    for name, n, needs_dd in (("P3",cfg.ma3,True),("P4",200,False)):
                        m = mean(windows[-n:])
                        if name not in c["signals"] and p > m and (not needs_dd or ge(dd, cutoff/2)):
                            emit(c, name, i, dd, m)
            if c["recovery"] >= cfg.reset:
                c["end_reason"] = "reset"
                c["end_index"] = i
                active[start_name] = None
    # Multiple stages may happen on one date; retain unique IDs in one date group.
    grouped = []
    for evt in events:
        if not grouped or grouped[-1]["date"] != evt["date"]:
            grouped.append({"date":evt["date"],"signals":[]})
        grouped[-1]["signals"].append(evt)
    return {"current":current, "events":grouped, "cycles":cycles,
            "active":{k:v for k,v in active.items() if v is not None}}


STRATEGIES = {
    "P1": {"P1":1}, "P2":{"P2":1}, "P3":{"P3":1},
    "P1/P2/P3":{"P1":.25,"P2":.25,"P3":.50},
    "P1/D1/D2/P3":{"P1":.25,"D1":.25,"D2":.25,"P3":.25},
    "P1/D1/D2/P4":{"P1":.25,"D1":.25,"D2":.25,"P4":.25}
}


def paper_outcome(rows, cycle, allocations, horizon):
    """P1-next-close shared start; next-bar fills; no missing-segment crossing; MAE vs initial cash."""
    start = cycle["start_index"] + 1
    end = start + horizon
    if end >= len(rows) or rows[cycle["start_index"]]["segment"] != rows[end]["segment"]:
        return None
    if not numeric(sum(allocations.values())) or not math.isclose(sum(allocations.values()),1) or min(allocations.values()) < 0:
        raise ValueError("paper allocations must sum to one")
    trades = {}
    for stage, weight in allocations.items():
        evt = cycle["signals"].get(stage)
        if evt is not None and start <= evt["index"]+1 <= end:
            j = evt["index"] + 1
            trades[j] = trades.get(j,0.) + weight
    cash, units, mae = 1., 0., 0.
    for j in range(start,end+1):
        p = rows[j]["close"]
        if j in trades:
            cash -= trades[j]
            units += trades[j]/p
        net = cash + units*p
        mae = min(mae, net-1)
    return {"start":rows[start]["date"],"end":rows[end]["date"],
            "return_pct":100*(net-1),"mae_pct":100*mae,
            "invested_fraction":1-cash,"filled_stages":len(trades)}


def replay_outcomes(asset, rows, cycles):
    horizons = (182,365,1095) if asset in CRYPTO else (126,252,756)
    output = []
    for c in cycles:
        if c["kind"] != "P1":
            continue
        output.append({"start":c["start"],"strategies":{
            name:{str(n):paper_outcome(rows,c,allocation,n) for n in horizons}
            for name,allocation in STRATEGIES.items()}})
    return output


def evidence_values(asset, records, decision, *, include_proxy=False):
    """Every metric is an upstream evaluated record, with provenance and an arrival clock.
    Unknown/missing is not zero; wrong asset, future or inconsistent date never accepted.
    """
    out, accepted, missing = {}, {}, []
    for k, item in records.items():
        if item is None:
            missing.append(k)
            continue
        if not isinstance(item,dict) or item.get("asset") != asset:
            raise ValueError("evidence asset mismatch: "+k)
        if not item.get("source") or not item.get("revision"):
            raise ValueError("evidence provenance missing: "+k)
        observed = day(item["as_of"])
        av = stamp(item["available_at"])
        if observed > av.astimezone(local_zone(asset)).date() or av > decision:
            raise ValueError("future or backdated evidence: "+k)
        if item.get("proxy",False) and not include_proxy:
            missing.append(k)
            continue
        val = item.get("value")
        if val is not None and not numeric(val) and type(val) is not bool:
            raise ValueError("evidence must be finite value, boolean, or null: "+k)
        if val is None:
            missing.append(k)
            continue
        out[k] = val
        accepted[k] = {key:item[key] for key in ("source","revision","as_of","available_at")}
        if item.get("proxy",False):
            accepted[k]["proxy"] = True
    return out, accepted, missing


def valuation(asset, v):
    if asset in CRYPTO:
        return cmp(v.get("mvrv_30d_min"),le,1), None, None
    pe, avg = v.get("ntm_pe"), v.get("historical_pe_mean")
    ratio = pe/avg if numeric(pe) and numeric(avg) and pe>0 and avg>0 and v.get("pe_comparable") is True and v.get("historical_pe_years") in (5,10) else None
    q = v.get("pe_percentile_10y")
    q = q if numeric(q) and 0 <= q <= 100 and v.get("percentile_comparable") is True else None
    pe_path = logical_or(cmp(ratio,le,.80),cmp(q,le,30))
    early_pe = logical_or(cmp(ratio,le,.90),cmp(q,le,40))
    fcf_path = None
    if asset in STOCKS:
        y, bond = v.get("fcf_yield_pct"),v.get("local_10y_yield_pct")
        if numeric(y) and numeric(bond) and v.get("fcf_yield_same_currency") is True:
            fcf_path = logical_and(ge(y-bond,2),truth(v.get("fcf_sustainable")))
    if v.get("valuation_conflict") is True:
        return None, None, ratio
    viable = logical_or(pe_path,fcf_path) if asset in STOCKS else pe_path
    return viable,early_pe,ratio


def fundamental_status(asset, v):
    if asset in CRYPTO:
        etf = v.get("spot_etf_exists")
        flows = cmp(v.get("spot_etf_5d_net_flow"),lambda x,y:x>y,0) if etf is True else True if etf is False else None
        f = logical_and(cmp(v.get("sopr_7d_mean"),lambda x,y:x>y,1),flows)
        if asset=="ETH":
            f=logical_and(f,cmp(v.get("fee_revenue_30d_change_pct"),ge,0),truth(v.get("value_capture_ok")))
        return f,None
    if asset in STOCKS:
        positive=logical_and(cmp(v.get("ttm_operating_profit"),lambda x,y:x>y,0),
          logical_or(cmp(v.get("ttm_fcf"),lambda x,y:x>y,0),
                      logical_and(cmp(v.get("ttm_operating_cash_flow"),lambda x,y:x>y,0),truth(v.get("fcf_margin_improved_two_quarters")))),
          cmp(v.get("quarter_operating_profit_yoy_pct"),ge,-20))
        return positive,None
    actual=logical_and(cmp(v.get("actual_eps_yoy_pct"),ge,0),truth(v.get("actual_eps_same_basket")))
    forward=logical_and(cmp(v.get("ntm_eps_4w_change_pct"),ge,0),truth(v.get("eps_same_basket_horizon")))
    f=logical_or(actual,forward)
    provisional=None
    if asset in INDEXES:
        provisional=logical_and(cmp(v.get("mixed_disclosed_weight_pct"),ge,90),
                   cmp(v.get("mixed_eps_yoy_pct"),lambda x,y:x>y,0),truth(v.get("mixed_same_basket")))
    return f,provisional


def evaluate_vf(asset,v):
    V, early, ratio = valuation(asset,v)
    F, mixed = fundamental_status(asset,v)
    # Missing consensus does not negate complete reported company F, but known adverse guidance does.
    guidance = v.get("guidance_revision_pct")
    adverse = v.get("structural_ok") is False or v.get("debt_crisis") is True or (numeric(guidance) and le(guidance,-5))
    if asset in CRYPTO:
        adverse = adverse or v.get("crypto_risk_ok") is False
        risk_clear = logical_and(truth(v.get("structural_ok")),truth(v.get("crypto_risk_ok")))
    elif asset == ETF:
        adverse = adverse or v.get("local_risk_ok") is False
        risk_clear = logical_and(truth(v.get("structural_ok")),truth(v.get("local_risk_ok")),
                                 truth(v.get("orders_profit_collection_ok")))
    else:
        hy, change = v.get("hy_oas_bp"), v.get("hy_oas_20d_change_bp")
        credit_veto = numeric(hy) and numeric(change) and ge(hy,450) and ge(change,50)
        adverse = adverse or credit_veto
        risk_clear = logical_and(truth(v.get("structural_ok")),truth(v.get("debt_crisis")) is False if type(v.get("debt_crisis")) is bool else None,
                                 not credit_veto if numeric(hy) and numeric(change) else None)
    if adverse:
        return {"V":V,"F":F,"mixed_F":mixed,"risk":"veto","state":"veto","pe_ratio":ratio,"P0_V":False}
    risk = "clear" if risk_clear is True else "unknown"
    p0 = ((early is True and (F is True or mixed is True and F is None)) or (ratio is not None and le(ratio,.8) and F is None)) and (ratio is None or le(ratio,1))
    state = ("BUY-R" if V is True and F is True and risk_clear is True else
             "BUY-R-P" if V is True and F is None and mixed is True and risk_clear is True else
             "P0-V" if p0 else "unconfirmed")
    return {"V":V,"F":F,"mixed_F":mixed,"risk":risk,"state":state,"pe_ratio":ratio,"P0_V":p0}


def tier(x, thresholds, values):
    if not numeric(x):
        return None
    for t, val in zip(thresholds,values):
        if ge(x,t):
            return val
    return 0.


def score_parts(v):
    """Raw v1 scores. A2 is a percentile, never the PE/mean ratio."""
    a1=tier(v.get("ndx_ath_drawdown_pct"),[40,30,20],[15,10,5])
    q=v.get("ndx_pe_percentile_10y")
    a2=(15 if le(q,20) else 7.5 if le(q,40) else 0) if numeric(q) and 0<=q<=100 and v.get("ndx_percentile_comparable") is True and v.get("ndx_valuation_conflict") is not True else None
    a3=tier(v.get("hy_oas_60d_peak_bp"),[600,450],[10,5])
    a4=tier(v.get("vix_20d_peak"),[40,30],[10,5])
    b1=tier(v.get("hy_oas_peak_fall_bp"),[100,50],[10,5])
    now,prev=v.get("eps_4w_change_pct"),v.get("eps_previous_4w_change_pct")
    b2=None
    if numeric(now) and v.get("eps_comparable") is True:
        if now>0 and v.get("eps_positive_two_periods") is True:b2=15
        elif now<0 and numeric(prev) and prev<now:b2=7.5
        elif now==0 or now<0 and numeric(prev) or now>0 and type(v.get("eps_positive_two_periods")) is bool:b2=0
    gap,stable,improved,demand=(truth(v.get(k)) for k in ("ai_gap_narrowed","ai_fcf_stable","ai_fcf_improved","ai_long_term_demand_ok"))
    fcf=logical_or(stable,improved)
    if gap is None or fcf is None:
        b3=None
    elif gap and improved is True and demand is True:b3=10
    elif gap or fcf:b3=5
    else:b3=0
    half=logical_and(truth(v.get("ndx_above_ma20")),truth(v.get("ndx_no_new_low_10d")))
    full=logical_and(truth(v.get("ndx_above_ma50")),cmp(v.get("ndx_breadth_50d_delta_20d_pp"),ge,10))
    b4=10 if full is True else 5 if half is True else 0 if half is False and full is False else None
    rate,nfci=(truth(v.get(k)) for k in ("real_rate_noncrisis_easing","nfci_noncrisis_easing"))
    b5=2.5*(int(rate)+int(nfci)) if rate is not None and nfci is not None else None
    return dict(A1=a1,A2=a2,A3=a3,A4=a4,B1=b1,B2=b2,B3=b3,B4=b4,B5=b5)


def dimension(scores,weights):
    measured=sum(weights[k] for k in weights if scores[k] is not None)
    total=sum(scores[k] for k in weights if scores[k] is not None)
    return {"scores":{k:scores[k] for k in weights},"score":total,"measured_max":measured,
            "coverage_pct":measured*2,"range":[total,total+50-measured]}


def score_ab(v):
    scores=score_parts(v)
    A,B=dimension(scores,A_WEIGHTS),dimension(scores,B_WEIGHTS)
    sa,sb=A["score"],B["score"]
    stage="L0" if sa<20 else "L1" if sa<30 else "L2"
    required=(sa>=30 and sb>=25 and (scores["A1"] or 0)>=10 and (scores["A2"] or 0)>=7.5
              and A["coverage_pct"]>=80 and B["coverage_pct"]>=80 and v.get("long_term_economics_ok") is True)
    if required:
        stage="L3"
        prior=v.get("prior_l4_confirmation_sessions")
        if sa>=40 and sb>=35 and scores["A2"]==15 and numeric(prior) and ge(prior,5):
            stage="L4"
    return {"A":A,"B":B,"stage":stage,"L3_required":required}


def evaluate(payload):
    decision=stamp(payload["decision_at"])
    mode=payload.get("mode","point_in_time")
    if mode not in {"point_in_time","retrospective"}:
        raise ValueError("invalid mode")
    previous=stamp(payload["previous_decision_at"]) if payload.get("previous_decision_at") else None
    if previous is not None and previous>=decision:
        raise ValueError("previous decision must precede current decision")
    assets={}
    for asset,data in payload.get("assets",{}).items():
        cfg=config(asset)
        price=data.get("price")
        p=None
        if price is not None:
            rows=normalize_prices(asset,price,decision,mode)
            p=price_cycles(asset,rows)
            p["source"],p["revision"],p["basis"]=price["source"],price["revision"],price["basis"]
            if payload.get("paper_replay") is True:
                if mode!="retrospective":raise ValueError("paper replay must use retrospective mode")
                p["paper"]=replay_outcomes(asset,rows,p["cycles"])
        fv,proof,missing=evidence_values(asset,data.get("evidence",{}),decision)
        fundamental=evaluate_vf(asset,fv)
        fundamental["evidence"]=proof
        fundamental["missing_explicit"]=missing
        # Newly arrived evidence is not itself a crossing. Initial run is always baseline.
        fundamental["newly_available_metrics"] = [k for k,x in proof.items()
            if previous is not None and previous < stamp(x["available_at"]) <= decision]
        fundamental["latest_evidence_available_at"] = max((x["available_at"] for x in proof.values()),
            key=stamp,default=None)
        fundamental["baseline_only"] = previous is None or not fundamental["newly_available_metrics"]
        assets[asset]={"price":p,"fundamentals":fundamental}
    # Macro A/B metrics are explicitly scoped NDX (not SPX or any unrelated asset).
    strict,proof,missing=evidence_values("NDX",payload.get("overall_evidence",{}),decision)
    overall=score_ab(strict)
    overall["evidence"]=proof
    overall["missing_explicit"]=missing
    proxy,proxy_proof,_=evidence_values("NDX",payload.get("overall_evidence",{}),decision,include_proxy=True)
    if proxy!=strict:
        overall["preliminary_with_proxy"]=score_ab(proxy)
        overall["preliminary_with_proxy"]["evidence"]=proxy_proof
        # Proxy scores do not grant formal L3/L4 or replace strict.
        overall["preliminary_with_proxy"]["stage"]=None
    return {"schema":SCHEMA,"mode":mode,"decision_at":decision.isoformat(),"previous_decision_at":previous.isoformat() if previous else None,"assets":assets,
            "overall":overall,"publish":False,"notification":False}


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, help="JSON file or - for stdin")
    args=parser.parse_args(argv)
    import sys
    payload=json.load(sys.stdin) if args.input=="-" else json.loads(Path(args.input).read_text(encoding="utf8"))
    print(json.dumps(evaluate(payload),ensure_ascii=False,allow_nan=False,indent=2))


if __name__=="__main__":
    main()
