#!/usr/bin/env python3
"""R1 analysis A2 — how much do the June 2017 lead times depend on the correction and on the
assumed hourly shape of the rain? (answers R1-2.3, R1-2.5, R1-3.8, R1-4.1)

All series are hourly, BST, labelled at hour end, at the failure-cluster centroids.
Variants of the forcing, each crossed with the 24-h and 72-h thresholds:
  V0 uncorrected product
  V1 uniform scaling of the whole series to the gauge (the submitted method)
  V2 window-local scaling: only the gauge's 24-h reporting window is scaled to the gauge total;
     rain before it stays uncorrected (the least favourable reading for early crossings)
  V3 quantile mapping (skill.py 'qm'), no event anchor
  V4 synthetic shapes inside the gauge window, 343 mm (Rangamati) or 332 mm (Bandarban) spread
     uniformly, front-loaded (linear decreasing), back-loaded (linear increasing), or the product's
     own hourly shape; rain before the window uncorrected.
The gauge window: the 343 mm was reported on the morning of 13 June; BMD 24-h totals end at
06:00 or 09:00 BST depending on the bulletin, so both end times are tried.
Two places: Rangamati failure centroid (160 failures) with the Rangamati 343 mm gauge, and the
Bandarban failure centroid (91 failures) with the FFWC Bandarban 332 mm gauge, where the first
published failure (02:30, 13 June) actually occurred, so that lead time compares like with like.
Also reported: the gap between the empirical and installed 24-h crossings (the informative part of
'ordering'), and what a gauge read every 3, 6 or 24 h would have shown.
Writes reanalysis/out/a2_leadtime_sensitivity.json."""
import json, sys
from pathlib import Path
import numpy as np, pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "data" / "scripts"))
import rain_analysis as ra, skill as sk, bias_qm as qm   # noqa: E402

OUT = Path(__file__).resolve().parent / "out"; OUT.mkdir(exist_ok=True)
FIRST = pd.Timestamp("2017-06-13 02:30"); LATEST = pd.Timestamp("2017-06-13 11:00")
TH = [("emp24", 24, 57.4), ("emp72", 72, 130.0), ("inst24", 24, 200.0), ("inst72", 72, 350.0)]
GAUGE = {"Rangamati": 343.0, "Bandarban": 332.0}


def cross(s):
    out = {}
    for n, h, v in TH:
        r = s.rolling(h, min_periods=1).sum(); t = r[r >= v].index.min()
        out[n] = None if pd.isna(t) else {"time": str(t), "lead_h": round((FIRST - t).total_seconds() / 3600, 1)}
    e, i = out["emp24"], out["inst24"]
    out["gap_emp24_inst24_h"] = None if not (e and i) else round((pd.Timestamp(i["time"]) - pd.Timestamp(e["time"])).total_seconds() / 3600, 1)
    # trailing 24-h total read every k hours (readings at 00, k, 2k ... BST)
    r24 = s.rolling(24, min_periods=1).sum()
    for k in (3, 6, 24):
        rd = r24[(r24.index.hour % k == (6 if k == 24 else 0) % k)]
        t = rd[rd >= 57.4].index.min()
        out[f"emp24_read_every_{k}h_lead"] = None if pd.isna(t) else round((FIRST - t).total_seconds() / 3600, 1)
    return out


def shape(kind, n, own=None):
    if kind == "uniform": w = np.ones(n)
    elif kind == "front": w = np.linspace(2, 0, n) + 1e-6
    elif kind == "back": w = np.linspace(0, 2, n) + 1e-6
    elif kind == "own": w = np.asarray(own, float) + 1e-9
    return w / w.sum()


def main():
    _, hourly = ra.era5land_hourly()
    inv = sk.load_inventory()
    j13 = inv[inv.D == pd.Timestamp("2017-06-13")]
    tq = pd.read_csv(sk.RES / "qm_transfer.csv"); x, y = tq.era5land_mm.values, tq.gauge_mm.values
    res = {}
    for place, g in GAUGE.items():
        pts = j13[j13.District == place]
        la, lo = float(pts.lat.mean()), float(pts.lon.mean())
        prods = {"era5land": ra.point(hourly, la, lo, "valid_time").loc["2017-06-06":"2017-06-16"]}
        cell_km = round(ra.point.last_km, 1)
        prods["imerg"] = ra.imerg_hourly_point(la, lo).loc["2017-06-10":"2017-06-14 12:00"]
        pr = {"centroid": [round(la, 4), round(lo, 4)], "n_failures": int(len(pts)), "gauge_mm": g,
              "era5land_cell_offset_km": cell_km, "products": {}}
        for pn, s in prods.items():
            s = s.loc["2017-06-09 01:00":"2017-06-14 12:00"].fillna(0.0)
            r24 = s.rolling(24, min_periods=1).sum(); mx = float(r24.max()); k = g / mx
            v = {"max24_raw_mm": round(mx, 1), "max24_end": str(r24.idxmax()), "K": round(k, 3)}
            v["V0_raw"] = cross(s)
            v["V1_uniform_scaling"] = cross(s * k)
            q = sk.corrected(s, x, y, "qm"); v["V3_quantile_mapping"] = cross(q)
            v["V3_qm_max24_mm"] = round(float(q.rolling(24, min_periods=1).sum().max()), 1)
            for wend in ("2017-06-13 06:00", "2017-06-13 09:00"):
                we = pd.Timestamp(wend); win = (s.index > we - pd.Timedelta(hours=24)) & (s.index <= we)
                tag = wend[-5:].replace(":", "")
                tot = float(s[win].sum())
                s2 = s.copy(); s2[win] = s[win] * (g / tot) if tot > 0 else g / win.sum()
                v[f"V2_window_scaling_end{tag}"] = cross(s2)
                for kind in ("uniform", "front", "back", "own"):
                    s4 = s.copy(); s4[win] = g * shape(kind, int(win.sum()), s[win].values)
                    v[f"V4_{kind}_end{tag}"] = cross(s4)
            pr["products"][pn] = v
        res[place] = pr

    # summary ranges across every variant that applies the gauge total
    def collect(place, key, pick):
        vals = []
        for pn, v in res[place]["products"].items():
            for vk, c in v.items():
                if vk.startswith(("V1", "V2", "V4")) and isinstance(c, dict):
                    x_ = pick(c)
                    if x_ is not None: vals.append(x_)
        return [min(vals), max(vals)] if vals else None
    summ = {}
    for place in res:
        summ[place] = {
            "emp24_lead_h_range_gauge_variants": collect(place, "emp24", lambda c: c["emp24"]["lead_h"] if c["emp24"] else None),
            "inst24_lead_h_range_gauge_variants": collect(place, "inst24", lambda c: c["inst24"]["lead_h"] if c["inst24"] else None),
            "gap_h_range": collect(place, "gap", lambda c: c["gap_emp24_inst24_h"]),
            "inst24_never_crossed_before_first_failure": sum(
                1 for v in res[place]["products"].values() for vk, c in v.items()
                if vk.startswith(("V1", "V2", "V4")) and isinstance(c, dict) and (not c["inst24"] or c["inst24"]["lead_h"] < 0)),
            "n_gauge_variants": sum(1 for v in res[place]["products"].values() for vk in v if vk.startswith(("V1", "V2", "V4")))}
    out = {"first_failure": str(FIRST), "results": res, "summary": summ}
    (OUT / "a2_leadtime_sensitivity.json").write_text(json.dumps(out, indent=1))
    return out


if __name__ == "__main__":
    r = main()
    for place, pr in r["results"].items():
        print(f"== {place} centroid {pr['centroid']} n={pr['n_failures']} gauge {pr['gauge_mm']} cell offset {pr['era5land_cell_offset_km']} km")
        for pn, v in pr["products"].items():
            print(f"  {pn}: max24 raw {v['max24_raw_mm']} K={v['K']} qm max24 {v['V3_qm_max24_mm']}")
            for vk, c in v.items():
                if isinstance(c, dict) and "emp24" in c:
                    f = lambda t: "never" if not c[t] else f"{c[t]['time'][5:16]} ({c[t]['lead_h']:+.1f}h)"
                    print(f"    {vk:28s} emp24 {f('emp24'):22s} inst24 {f('inst24'):22s} gap {c['gap_emp24_inst24_h']}  read3/6/24 "
                          f"{c['emp24_read_every_3h_lead']}/{c['emp24_read_every_6h_lead']}/{c['emp24_read_every_24h_lead']}")
    print(json.dumps(r["summary"], indent=1))
