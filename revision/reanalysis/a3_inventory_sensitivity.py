#!/usr/bin/env python3
"""R1 analysis A3 — do any results rest on the 17 records whose malformed dates were reassigned to
June 2017 (14 x '13/06/207', 3 x '15/06/217')? (answers R1-2.6, R1-4.6)
Recomputes, without them: the size of the 13 June 2017 cluster and its rank against other dates, the
Rangamati failure centroid and its gauge-anchored threshold crossings, and the skill event list.
(The TRIGRS consequences are in a4: failure mask without the 14 Manikchhari records.)
Writes reanalysis/out/a3_inventory_sensitivity.json."""
import json, sys
from pathlib import Path
import numpy as np, pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "data" / "scripts")); sys.path.insert(0, str(Path(__file__).resolve().parent))
import rain_analysis as ra, skill as sk   # noqa: E402
import a2_leadtime_sensitivity as a2       # noqa: E402

OUT = Path(__file__).resolve().parent / "out"


def clusters(inv):
    c = inv.dropna(subset=["D"]).groupby("D").size().sort_values(ascending=False)
    top = c.iloc[0]; nxt = c.iloc[1:]
    k = int(np.searchsorted(nxt.cumsum().values, top, side="left"))   # how many next dates sum to < top
    return {"top_date": str(c.index[0].date()), "top_n": int(top), "second_date": str(nxt.index[0].date()),
            "second_n": int(nxt.iloc[0]), "ratio_top_to_second": round(float(top / nxt.iloc[0]), 2),
            "next_k_dates_combined_below_top": k, "sum_next_k": int(nxt.iloc[:k].sum()),
            "next_12": {str(d.date()): int(n) for d, n in nxt.iloc[:12].items()},
            "by_district_13jun": inv[inv.D == "2017-06-13"].District.value_counts().to_dict()}


def main():
    inv = sk.load_inventory()
    raw = inv.Date.astype(str).str.strip()
    reas = raw.isin(list(ra.DATE_FIXES))
    out = {"reassigned": {k: int((raw == k).sum()) for k in ra.DATE_FIXES}}
    without = inv[~reas].copy()
    out["with"] = clusters(inv); out["without"] = clusters(without)
    # Rangamati centroid of 13 June failures and the uniform-anchor crossings at it
    _, hourly = ra.era5land_hourly()
    cen = {}
    for lab, d in (("with", inv), ("without", without)):
        p = d[(d.D == "2017-06-13") & (d.District == "Rangamati")]
        la, lo = float(p.lat.mean()), float(p.lon.mean())
        e = ra.point(hourly, la, lo, "valid_time").loc["2017-06-09 01:00":"2017-06-14 12:00"].fillna(0)
        i = ra.imerg_hourly_point(la, lo).loc["2017-06-09 01:00":"2017-06-14 12:00"].fillna(0)
        row = {"n": int(len(p)), "centroid": [round(la, 4), round(lo, 4)]}
        for pn, s in (("era5land", e), ("imerg", i)):
            k = 343.0 / float(s.rolling(24, min_periods=1).sum().max())
            c = a2.cross(s * k)
            row[pn] = {"K": round(k, 3), "emp24": c["emp24"], "inst24": c["inst24"]}
        cen[lab] = row
    a, b = cen["with"]["centroid"], cen["without"]["centroid"]
    cen["shift_km"] = round(float(np.hypot((a[0] - b[0]) * 111, (a[1] - b[1]) * 111 * np.cos(np.radians(a[0])))), 2)
    out["rangamati_centroid"] = cen
    # skill events: May-Oct district-dates
    def ev(d):
        x = d.dropna(subset=["D"]); x = x[x.D.dt.month.between(5, 10)]
        return set(zip(x.District, x.D))
    e1, e0 = ev(inv), ev(without)
    out["skill_events"] = {"with": len(e1), "without": len(e0),
                           "lost": sorted(f"{d} {t.date()}" for d, t in e1 - e0)}
    (OUT / "a3_inventory_sensitivity.json").write_text(json.dumps(out, indent=1, default=str))
    return out


if __name__ == "__main__":
    print(json.dumps(main(), indent=1, default=str))
