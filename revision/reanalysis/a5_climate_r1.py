#!/usr/bin/env python3
"""R1 analysis A5 — the trend test with independent records and its power (R1-2.7, R2-L10, R4.5).

1. Power: Monte Carlo power of the two-sided Mann-Kendall test (alpha 0.05) on 47 seasons
   (1979-2025) of ERA5-Land annual maximum 24-h rain, for imposed trends of 0-20 % of the median per
   decade, with noise resampled from the detrended series; gives the minimum detectable trend at
   80 % power. Same for 25 seasons (IMERG span) and 45 (CHIRPS span).
2. ERA5-Land vs IMERG Final vs CHIRPS v3 on comparable aggregates, at the Rangamati and Bandarban
   points: annual maximum DAILY (UTC-day) total for ERA5-Land and IMERG, 2001-2025; annual maximum
   PENTAD total for ERA5-Land and CHIRPS, 1981-2025 (CHIRPS calendar pentads: days 1-5, 6-10, ...,
   26-end). Mann-Kendall p and Sen slope (% of median per decade) for each, plus the correlation of
   the annual maxima between products.
3. GHCN Chattogram / Cox's Bazar: number of complete seasons, to document why they cannot carry a
   trend test.
Writes reanalysis/out/a5_climate_r1.json."""
import json, sys
from pathlib import Path
import numpy as np, pandas as pd
from scipy import stats

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "data" / "scripts"))
import climatology as cl, bias_qm as qm   # noqa: E402

HERE = Path(__file__).resolve().parent; OUT = HERE / "out"; DATA = HERE / "data"
PTS = {"Rangamati": cl.RANGAMATI, "Bandarban": cl.BANDARBAN}
rng = np.random.default_rng(7)


def mk(x):
    r = cl.mann_kendall(np.asarray(x, float))
    return {"p": round(r["p"], 3), "sen_pct_median_per_decade": round(100 * 10 * r["sen_slope_per_year"] / float(np.median(x)), 1)}


def power(series, trends, n_years, sims=2000):
    x = np.asarray(series, float); t = np.arange(len(x))
    b = np.polyfit(t, x, 1); resid = x - np.polyval(b, t); med = np.median(x)
    out = {}
    for tr in trends:
        rej = 0
        tt = np.arange(n_years)
        for _ in range(sims):
            y = med * (1 + tr / 100 * tt / 10) + rng.choice(resid, n_years)
            rej += cl.mann_kendall(y)["p"] < 0.05
        out[tr] = round(rej / sims, 2)
    mdt = next((tr for tr in trends if out[tr] >= 0.8), None)
    return {"power_by_trend_pct_per_decade": out, "min_detectable_trend_80pct_power": mdt}


def pentad_index(idx):
    d = idx.day
    p = np.minimum((d - 1) // 5 + 1, 6)
    return pd.MultiIndex.from_arrays([idx.year, idx.month, p], names=["year", "month", "pentad"])


def main():
    hourly = cl.load_hourly()
    res = {"points": {}}
    trends = [0, 2, 4, 6, 8, 10, 12, 14, 16, 18, 20, 25, 30]
    im = pd.read_csv(DATA / "imerg_daily_points.csv", parse_dates=["date"]).dropna(subset=["version"]).set_index("date").sort_index() \
        if (DATA / "imerg_daily_points.csv").exists() else None
    ch = pd.read_csv(DATA / "chirps3_pentads_points.csv").dropna() if (DATA / "chirps3_pentads_points.csv").exists() else None
    for nm, (la, lo) in PTS.items():
        s = cl.point_series(hourly, la, lo)
        r24 = s.rolling("24h", min_periods=24).sum()
        am24 = r24.groupby(r24.index.year).max().loc[1979:2025]
        row = {"era5land_am24_1979_2025": mk(am24.values),
               "power_47y": power(am24.values, trends, 47), "power_25y": power(am24.values, trends, 25),
               "power_45y": power(am24.values, trends, 45)}
        # ERA5-Land UTC-day totals (BST index -> shift back 6 h)
        eday = s.shift(-6, freq="h").resample("D").sum()
        eday = eday[eday.index.month.isin(range(5, 11))]
        if im is not None and nm in im:
            i = im[nm]; yrs = sorted(set(i.index.year) & set(range(2001, 2026)))
            n_ok = i.groupby(i.index.year).size()
            yrs = [y for y in yrs if n_ok.get(y, 0) >= 150]          # 2025 ends 30 Sep in IMERG Final
            ai = i.groupby(i.index.year).max().loc[yrs]; ae = eday.groupby(eday.index.year).max().loc[yrs]
            row["daily_2001_2025"] = {"years": len(yrs), "imerg": mk(ai.values), "era5land": mk(ae.values),
                                      "spearman_imerg_era5land": round(float(stats.spearmanr(ai, ae)[0]), 2),
                                      "median_am_mm": {"imerg": round(float(ai.median()), 1), "era5land": round(float(ae.median()), 1)}}
        if ch is not None and nm in ch:
            c = ch.astype({"year": int, "month": int, "pentad": int}).set_index(["year", "month", "pentad"])[nm]
            pi = pentad_index(eday.index); ep = eday.groupby([pi.get_level_values(0), pi.get_level_values(1), pi.get_level_values(2)]).sum()
            yrs = sorted(int(y) for y in set(c.index.get_level_values(0)) & set(range(1981, 2026)))
            ac = c.groupby(level=0).max().loc[yrs]; ae = ep.groupby(level=0).max().loc[yrs]
            row["pentad_1981_2025"] = {"years": len(yrs), "chirps3": mk(ac.values), "era5land": mk(ae.values),
                                       "chirps3_1979_comparable_1998_2025": mk(ac.loc[1998:].values),
                                       "spearman_chirps_era5land": round(float(stats.spearmanr(ac, ae)[0]), 2),
                                       "median_am_mm": {"chirps3": round(float(ac.median()), 1), "era5land": round(float(ae.median()), 1)},
                                       "event_years_pentad_max": {str(y): {"chirps3": round(float(ac.get(y, np.nan)), 1),
                                                                            "era5land": round(float(ae.get(y, np.nan)), 1)} for y in (2017, 2023)}}
        res["points"][nm] = row
    g = {}
    for sid, (name, _, _) in qm.GHCN.items():
        p = qm.ghcn(sid); g[name] = {"complete_seasons_ge170_days": int(p.index.year.nunique()),
                                    "years": sorted(int(y) for y in set(p.index.year))}
    res["ghcn"] = g
    (OUT / "a5_climate_r1.json").write_text(json.dumps(res, indent=1))
    return res


if __name__ == "__main__":
    print(json.dumps(main(), indent=1))
