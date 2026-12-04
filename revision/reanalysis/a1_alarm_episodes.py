#!/usr/bin/env python3
"""R1 analysis A1 — threshold skill revisited (answers R1-2.4, R1-3.6, R2-L5).

Builds on data/scripts/skill.py (same events, centroids and corrections) and adds:
  1. Alarm EPISODES: consecutive alarm days merged into one episode (gap 0), and episodes separated
     by at most one or two dry days merged (gap 1, gap 2). Days per season are kept for comparison.
  2. The same day/episode counts at the two GHCN gauges (raw daily totals, no reanalysis).
  3. Uncertainty: Wilson 90 % intervals on detection; bootstrap 90 % bands on the 24-h sweep
     (events resampled for detection, seasons resampled for alarm counts).
  4. The community-based Cox's Bazar threshold (96 mm in 24 h OR 185 mm in 48 h).
  5. A LOWER BOUND on precision: the share of alarm episodes in 2001-2017 (inventory span) during
     which the inventory records at least one landslide in that district within the episode or the
     day after. The inventory misses most landslides, so this is a floor, not an estimate.
Writes reanalysis/out/a1_alarm_episodes.json."""
import json, sys
from pathlib import Path
import numpy as np, pandas as pd
from scipy import stats

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "data" / "scripts"))
import climatology as cl, skill as sk, bias_qm as qm   # noqa: E402

OUT = Path(__file__).resolve().parent / "out"; OUT.mkdir(exist_ok=True)
THRESH = [("empirical_24h_57.4", 24, 57.4), ("empirical_72h_130", 72, 130.0),
          ("installed_24h_200", 24, 200.0), ("installed_72h_350", 72, 350.0)]
COMMUNITY = ("community_96_24h_or_185_48h", ((24, 96.0), (48, 185.0)))
Y0, Y1 = 1979, 2025
rng = np.random.default_rng(20261203)


def wilson(k, n, conf=0.90):
    z = stats.norm.ppf(0.5 + conf / 2); p = k / n
    c = (p + z * z / (2 * n)) / (1 + z * z / n); h = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return [round(c - h, 2), round(c + h, 2)]


def alarm_days(flag_hourly):
    """Boolean hourly series -> boolean daily series (May-Oct days only)."""
    d = flag_hourly.groupby(flag_hourly.index.normalize()).any()
    return d[d.index.month.isin(range(5, 11))]


def episodes(days, gap):
    """Start dates of episodes: runs of alarm days, merging runs separated by <= gap dry days.
    Never merges across seasons."""
    starts = []
    for y, dy in days.groupby(days.index.year):
        dy = dy.reindex(pd.date_range(f"{y}-05-01", f"{y}-10-31", freq="D"), fill_value=False)
        on = dy[dy].index
        last = None
        for t in on:
            if last is None or (t - last).days > gap + 1:
                starts.append(t)
            last = t
    return pd.DatetimeIndex(starts)


def per_season(index_or_days, years):
    s = pd.Series(1, index=index_or_days) if not isinstance(index_or_days, pd.Series) else index_or_days.astype(int)
    c = s.groupby(s.index.year).sum().reindex(years, fill_value=0)
    return c


def main():
    hourly = cl.load_hourly()
    tq = pd.read_csv(sk.RES / "qm_transfer.csv"); x, y = tq.era5land_mm.values, tq.gauge_mm.values
    inv = sk.load_inventory()
    cent = inv.groupby("District")[["lat", "lon"]].mean()
    dated = inv.dropna(subset=["D"])
    ev = dated[dated.D.dt.month.between(5, 10)].groupby(["District", "D"]).size().reset_index(name="n")
    ev["source"] = "inventory"
    extra = pd.DataFrame([{"District": d, "D": pd.Timestamp(t), "n": np.nan, "source": "sitrep"} for d, t in sk.SITREP])
    events = pd.concat([ev, extra], ignore_index=True)
    series = {dist: cl.point_series(hourly, r.lat, r.lon) for dist, r in cent.iterrows()}
    years = list(range(Y0, Y1 + 1))
    out = {"n_events": int(len(events)), "years": [Y0, Y1], "modes": {}}

    for mode in ("raw", "qm", "flat"):
        cs = {d: sk.corrected(s, x, y, mode) for d, s in series.items()}
        roll = {d: {h: s.rolling(h, min_periods=h).sum() for h in (24, 48, 72)} for d, s in cs.items()}
        flags = {}
        for tn, hrs, thr in THRESH:
            flags[tn] = {d: roll[d][hrs] >= thr for d in cs}
        tn, rules = COMMUNITY
        flags[tn] = {d: (roll[d][rules[0][0]] >= rules[0][1]) | (roll[d][rules[1][0]] >= rules[1][1]) for d in cs}
        res = {}
        for tn, fl in flags.items():
            # detection, same rule as skill.py
            hits = []
            for _, e in events.iterrows():
                w = fl[e.District].loc[e.D - pd.Timedelta(days=1): e.D + pd.Timedelta(hours=23)]
                if len(w): hits.append(bool(w.any()))
            hits = np.array(hits); k, n = int(hits.sum()), len(hits)
            row = {"pod": round(k / n, 2), "k": k, "n": n, "wilson90": wilson(k, n)}
            # alarm days and episodes per season, per district, 1979-2025
            dd, ep = {}, {g: {} for g in (0, 1, 2)}
            mean_len = {}
            for d, f in fl.items():
                f = f[(f.index.year >= Y0) & (f.index.year <= Y1)]
                days = alarm_days(f)
                dd[d] = round(float(per_season(days, years).mean()), 1)
                for g in (0, 1, 2):
                    st = episodes(days, g)
                    ep[g][d] = round(float(per_season(st, years).mean()), 1)
                n_ep0 = len(episodes(days, 0))
                mean_len[d] = round(float(days.sum() / n_ep0), 2) if n_ep0 else None
            row["alarm_days_per_season"] = dd
            row["episodes_per_season_gap0"] = ep[0]; row["episodes_per_season_gap1"] = ep[1]; row["episodes_per_season_gap2"] = ep[2]
            row["mean_days_per_episode_gap0"] = mean_len
            row["range_days"] = [min(dd.values()), max(dd.values())]
            row["range_episodes_gap1"] = [min(ep[1].values()), max(ep[1].values())]
            # precision floor, 2001-2017 (inventory span), gap-1 episodes
            hit_ep, all_ep = 0, 0
            for d, f in fl.items():
                f = f[(f.index.year >= 2001) & (f.index.year <= 2017)]
                days = alarm_days(f)
                inv_days = set(ev[(ev.District == d) & (ev.D.dt.year <= 2017)].D)
                starts = episodes(days, 1)
                on = days[days].index
                for s0 in starts:
                    # episode = alarm days from s0 until a gap of more than one day
                    seg = [s0]
                    for t in on[on > s0]:
                        if (t - seg[-1]).days <= 2: seg.append(t)
                        else: break
                    span = pd.date_range(seg[0], seg[-1] + pd.Timedelta(days=1), freq="D")
                    all_ep += 1; hit_ep += bool(inv_days & set(span))
            row["precision_floor_2001_2017"] = {"episodes": all_ep, "with_inventory_landslide": hit_ep,
                                                "share": round(hit_ep / all_ep, 3) if all_ep else None}
            if row["precision_floor_2001_2017"]["share"]:
                p_, r_ = row["precision_floor_2001_2017"]["share"], row["pod"]
                row["f1_floor"] = round(2 * p_ * r_ / (p_ + r_), 3)
            res[tn] = row
        # bootstrap bands for the 24-h sweep (pooled districts, as Fig 2b)
        if mode in ("qm", "flat"):
            sweep = []
            for thr in list(range(40, 101, 10)) + list(range(120, 301, 20)):
                hv = []
                for _, e in events.iterrows():
                    w = roll[e.District][24].loc[e.D - pd.Timedelta(days=1): e.D + pd.Timedelta(hours=23)]
                    if len(w): hv.append(bool((w >= thr).any()))
                hv = np.array(hv, float)
                ad_y, ep_y = [], []
                for d in cs:
                    r = roll[d][24]; r = r[(r.index.year >= Y0) & (r.index.year <= Y1)]
                    days = alarm_days(r >= thr)
                    ad_y.append(per_season(days, years).values)
                    ep_y.append(per_season(episodes(days, 1), years).values)
                ad_y = np.mean(ad_y, axis=0); ep_y = np.mean(ep_y, axis=0)       # pooled per season
                bp = [rng.choice(hv, len(hv)).mean() for _ in range(2000)]
                bi = rng.integers(0, len(years), (2000, len(years)))
                ba, be = ad_y[bi].mean(axis=1), ep_y[bi].mean(axis=1)
                q = lambda a: [round(float(np.percentile(a, 5)), 2), round(float(np.percentile(a, 95)), 2)]
                sweep.append({"thr_24h_mm": thr, "pod": round(float(hv.mean()), 2), "pod_band90": q(bp),
                              "alarm_days": round(float(ad_y.mean()), 1), "alarm_days_band90": q(ba),
                              "episodes_gap1": round(float(ep_y.mean()), 1), "episodes_gap1_band90": q(be)})
            res["sweep_24h"] = sweep
        out["modes"][mode] = res

    # gauges: raw daily totals, no reanalysis
    g = {}
    for sid, (name, _, _) in qm.GHCN.items():
        p = qm.ghcn(sid)
        yrs = sorted(set(p.index.year))
        row = {"seasons": len(yrs), "years": [yrs[0], yrs[-1]]}
        for lab, thr in (("57.4", 57.4), ("96", 96.0), ("200", 200.0)):
            days = (p >= thr)
            row[lab] = {"days_per_season": round(float(per_season(days[days].index, yrs).mean()), 1),
                        "episodes_gap0": round(float(per_season(episodes(days, 0), yrs).mean()), 1),
                        "episodes_gap1": round(float(per_season(episodes(days, 1), yrs).mean()), 1)}
        g[name] = row
    out["ghcn_gauges"] = g
    (OUT / "a1_alarm_episodes.json").write_text(json.dumps(out, indent=1))
    return out


if __name__ == "__main__":
    r = main()
    for m, res in r["modes"].items():
        for tn, row in res.items():
            if tn == "sweep_24h": continue
            print(f"{m:5s} {tn:30s} POD {row['pod']:.2f} {row['wilson90']}  days {row['range_days']}  "
                  f"episodes(g1) {row['range_episodes_gap1']}  prec_floor {row['precision_floor_2001_2017']['share']}")
    print(json.dumps(r["ghcn_gauges"], indent=1))
