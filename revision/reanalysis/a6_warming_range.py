#!/usr/bin/env python3
"""R1 analysis A6 — the warming sensitivity, reported as a range across corrections and in alarm
episodes as well as alarm days (R1-2.7, R4.5, R2-L10).
Same scaling as data/scripts/warming.py (7 % per degree, uniform), applied to the uncorrected,
quantile-mapped and flat-factor series; alarm days and gap-1 episodes per season 1979-2025 at the
district centroids, and detection of the 37 events. Also the equivalent threshold reduction
(scaling rain by f equals lowering the threshold to thr/f).
Writes reanalysis/out/a6_warming_range.json."""
import json, sys
from pathlib import Path
import numpy as np, pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "data" / "scripts")); sys.path.insert(0, str(Path(__file__).resolve().parent))
import climatology as cl, skill as sk   # noqa: E402
from a1_alarm_episodes import alarm_days, episodes, per_season   # noqa: E402

OUT = Path(__file__).resolve().parent / "out"
CC = 0.07; DT = [0, 1, 2, 3]; YRS = list(range(1979, 2026))
TH = [("empirical_24h_57.4", 57.4), ("installed_24h_200", 200.0)]


def main():
    hourly = cl.load_hourly()
    tq = pd.read_csv(sk.RES / "qm_transfer.csv"); x, y = tq.era5land_mm.values, tq.gauge_mm.values
    inv = sk.load_inventory(); cent = inv.groupby("District")[["lat", "lon"]].mean()
    dated = inv.dropna(subset=["D"])
    ev = dated[dated.D.dt.month.between(5, 10)].groupby(["District", "D"]).size().reset_index(name="n")
    events = pd.concat([ev[["District", "D"]], pd.DataFrame([{"District": d, "D": pd.Timestamp(t)} for d, t in sk.SITREP])], ignore_index=True)
    series = {d: cl.point_series(hourly, r.lat, r.lon) for d, r in cent.iterrows()}
    out = {"cc_per_degree": CC, "equivalent_threshold_mm": {tn: {f"+{dt}C": round(thr / (1 + CC * dt), 1) for dt in DT} for tn, thr in TH},
           "modes": {}}
    for mode in ("raw", "qm", "flat"):
        base = {d: sk.corrected(s, x, y, mode) for d, s in series.items()}
        res = {}
        for dt in DT:
            f = 1 + CC * dt
            roll = {d: (s * f).rolling(24, min_periods=24).sum() for d, s in base.items()}
            row = {}
            for tn, thr in TH:
                ad, ep = [], []
                for d, r in roll.items():
                    r2 = r[(r.index.year >= 1979) & (r.index.year <= 2025)]
                    days = alarm_days(r2 >= thr)
                    ad.append(per_season(days, YRS).mean()); ep.append(per_season(episodes(days, 1), YRS).mean())
                hits = [bool((roll[e.District].loc[e.D - pd.Timedelta(days=1): e.D + pd.Timedelta(hours=23)] >= thr).any()) for _, e in events.iterrows()]
                row[tn] = {"alarm_days": round(float(np.mean(ad)), 2), "episodes": round(float(np.mean(ep)), 2), "pod": round(float(np.mean(hits)), 2)}
            res[f"+{dt}C"] = row
        for tn, _ in TH:
            b = res["+0C"][tn]
            for dt in DT[1:]:
                r = res[f"+{dt}C"][tn]
                r["days_change_pct"] = round(100 * (r["alarm_days"] / b["alarm_days"] - 1), 0) if b["alarm_days"] else None
                r["episodes_change_pct"] = round(100 * (r["episodes"] / b["episodes"] - 1), 0) if b["episodes"] else None
        out["modes"][mode] = res
    (OUT / "a6_warming_range.json").write_text(json.dumps(out, indent=1))
    return out


if __name__ == "__main__":
    r = main()
    for m, res in r["modes"].items():
        for tn, _ in TH:
            print(m, tn, [(k, res[k][tn]) for k in res])
