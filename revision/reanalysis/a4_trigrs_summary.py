#!/usr/bin/env python3
"""Summarise a4_trigrs_runs.csv for R1-2.2 / R4.3 / R2-L6 / R1-2.6.
Admissible = under X % of hill cells below FS 1 before the storm in BOTH years (X = 5 % as submitted;
2, 10 and no rule as sensitivity), judged on the anchored forcing of the same product.
Timing-fit = 2017 runs placing any failure cell inside 02:30-11:00 on 13 June (under the same forcing).
For each forcing: 2026/2017 ratio of the unstable hill share (end of storm as submitted, and peak during
the storm), the number of sets more / less unstable in 2026 (+-0.5 pp), a sign test, and bootstrap 90 %
intervals over parameter sets (both products of a set resampled together, so pairs stay paired).
Writes out/a4_trigrs_summary.json."""
import json
from pathlib import Path
import numpy as np, pandas as pd
from scipy import stats

OUT = Path(__file__).resolve().parent / "out"
rng = np.random.default_rng(2026)
d = pd.read_csv(OUT / "a4_trigrs_runs.csv")
d = d[d.get("error").isna()] if "error" in d else d
d = d.drop_duplicates(["i", "product", "year", "forcing"], keep="last")
d["year"] = d.year.astype(str)
pre = d[d.forcing == "anchor"].pivot_table(index=["i", "product"], columns="year", values="hill_prestorm")


def pairs(fk, rule=0.05, metric="hill_end_submitted"):
    x = d[d.forcing == fk].pivot_table(index=["i", "product"], columns="year",
                                       values=[metric, "fail_all_in_window", "fail_no_in_window", "fail_all_median_first"], aggfunc="first")
    ok = (pre["2017"] < rule) & (pre["2026"] < rule) if rule is not None else pre["2017"].notna()
    x = x[x.index.isin(ok[ok].index)]
    return pd.DataFrame({"y17": x[(metric, "2017")], "y26": x[(metric, "2026")],
                         "inwin": x[("fail_all_in_window", "2017")], "inwin_no": x[("fail_no_in_window", "2017")]}).dropna(subset=["y17", "y26"])


def stat(p):
    if not len(p):
        return None
    r = (p.y26 + 1e-4) / (p.y17 + 1e-4); diff = p.y26 - p.y17
    more, less = int((diff > 0.005).sum()), int((diff < -0.005).sum())
    sets = p.index.get_level_values(0).unique().values
    by = {s: p.xs(s, level=0) for s in sets}
    bm, bf = [], []
    for _ in range(2000):
        q = pd.concat([by[s] for s in rng.choice(sets, len(sets))])
        rq = (q.y26 + 1e-4) / (q.y17 + 1e-4); bm.append(np.median(rq)); bf.append(((q.y26 - q.y17) > 0.005).mean())
    pc = lambda a: [round(float(np.percentile(a, 5)), 2), round(float(np.percentile(a, 95)), 2)]
    return {"runs": int(len(p)), "param_sets": int(len(sets)),
            "median_2017": round(float(p.y17.median()), 3), "median_2026": round(float(p.y26.median()), 3),
            "ratio_median": round(float(np.median(r)), 2), "ratio_median_ci90": pc(bm),
            "more_2026": more, "less_2026": less, "equal": int(len(p) - more - less),
            "share_more_ci90": pc(bf),
            "sign_test_p": round(float(stats.binomtest(more, more + less).pvalue), 4) if more + less else None}


out = {"rows": int(len(d)), "forcings": {}}
for fk in ("anchor", "window", "flat26", "qm"):
    f = {}
    for metric in ("hill_end_submitted", "hill_max"):
        p = pairs(fk, 0.05, metric)
        f[metric] = {"all_admissible": stat(p), "timing_fit": stat(p[p.inwin > 0]),
                     "timing_fit_without_reassigned": stat(p[p.inwin_no > 0])}
    f["rain"] = {yr: {pr: d[(d.forcing == fk) & (d.year == yr) & (d["product"] == pr)][["rain_max24_mm", "rain_total_mm"]].iloc[0].to_dict()
                      for pr in d[(d.forcing == fk)]["product"].unique()} for yr in ("2017", "2026")}
    out["forcings"][fk] = f
out["prestorm_rule"] = {str(r): {"all": stat(pairs("anchor", r)), "timing_fit": stat(pairs("anchor", r).pipe(lambda p: p[p.inwin > 0]))}
                        for r in (0.02, 0.05, 0.10, None)}
# timing fit in 2017 under each forcing, and median lead of the first failure cell
a17 = d[(d.year == "2017")]
tf = {}
for fk, g in a17.groupby("forcing"):
    ok = g.set_index(["i", "product"]).index.isin(pre[pre["2017"] < 0.05].index)
    g = g[ok]
    med = pd.to_datetime(g.fail_all_median_first.dropna())
    tf[fk] = {"admissible": int(len(g)), "any_in_window": int((g.fail_all_in_window > 0).sum()),
              "any_in_window_without_reassigned": int((g.fail_no_in_window > 0).sum()),
              "triggering": int(len(med)),
              "median_lead_h_to_0230": round(float(((pd.Timestamp("2017-06-13 02:30") - med).dt.total_seconds() / 3600).median()), 1) if len(med) else None}
out["timing_2017"] = tf
(OUT / "a4_trigrs_summary.json").write_text(json.dumps(out, indent=1, default=str))
print(json.dumps(out["timing_2017"], indent=1))
for fk, f in out["forcings"].items():
    for m in ("hill_end_submitted", "hill_max"):
        for k in ("all_admissible", "timing_fit", "timing_fit_without_reassigned"):
            s = f[m][k]
            if s: print(f"{fk:7s} {m:18s} {k:30s} n={s['runs']:4d} 17={s['median_2017']:.3f} 26={s['median_2026']:.3f} ratio={s['ratio_median']} {s['ratio_median_ci90']} more/less={s['more_2026']}/{s['less_2026']} p={s['sign_test_p']} shareMore{s['share_more_ci90']}")
for r, v in out["prestorm_rule"].items():
    print("rule", r, {k: (v[k]['runs'], v[k]['ratio_median'], v[k]['more_2026'], v[k]['less_2026']) if v[k] else None for k in v})
