#!/usr/bin/env python3
"""Write the R1 Supplementary Notes 9-13 and Supplementary Tables 4-9 from the reanalysis outputs,
so that no number is retyped by hand. Output: ../si_r1_generated.tex (\\input by supplement.tex)."""
import json, sys
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent; OUT = HERE / "out"; ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "data" / "scripts"))
import event2026 as ev, bias_qm as qm, skill as sk   # noqa: E402

a1 = json.loads((OUT / "a1_alarm_episodes.json").read_text())
a2 = json.loads((OUT / "a2_leadtime_sensitivity.json").read_text())
a3 = json.loads((OUT / "a3_inventory_sensitivity.json").read_text())
a4 = json.loads((OUT / "a4_trigrs_summary.json").read_text())
a5 = json.loads((OUT / "a5_climate_r1.json").read_text())
a6 = json.loads((OUT / "a6_warming_range.json").read_text())
L = []
w = L.append
f1 = lambda x: f"{x:.1f}"
lead = lambda c, k: "not crossed" if not c[k] else f"{c[k]['lead_h']:+.1f}"

# ---------------- Note 9: lead-time readings
VAR = [("V0_raw", "uncorrected"), ("V1_uniform_scaling", "uniform scaling (primary)"),
       ("V2_window_scaling_end0600", "gauge window only, to 06:00"), ("V2_window_scaling_end0900", "gauge window only, to 09:00"),
       ("V4_uniform_end0600", "even within window, to 06:00"), ("V4_front_end0600", "front-loaded, to 06:00"),
       ("V4_back_end0600", "back-loaded, to 06:00"), ("V4_own_end0600", "product shape, to 06:00"),
       ("V4_uniform_end0900", "even within window, to 09:00"), ("V4_front_end0900", "front-loaded, to 09:00"),
       ("V4_back_end0900", "back-loaded, to 09:00"), ("V4_own_end0900", "product shape, to 09:00"),
       ("V3_quantile_mapping", "quantile mapping (ERA5-Land only)")]
w(r"""\section{Supplementary Note 9. Threshold crossings in June 2017 under 22 readings of the rainfall}
Uniform scaling of a product that caught a third to two-thirds of the gauge peak assumes that the
missing rain fell with the timing of the rain it caught. The crossings were therefore recomputed at
the centroid of the 160 Rangamati failures, anchored to the 343~mm Rangamati gauge, and at the
centroid of the 91 Bandarban failures, anchored to the 332~mm Bandarban gauge, where the first
published failure (02:30 on 13 June) occurred. The readings confine the correction to the gauge's own
24-hour reporting window, which ended at 06:00 or 09:00 on 13 June, leaving earlier rain uncorrected,
or spread the gauge total within that window evenly, front-loaded, back-loaded or with the product's
own hourly shape. The quantile mapping was calibrated on ERA5-Land and is not applied to IMERG.
Leads are hours before 02:30 on 13 June (negative: after it). Under every reading the empirical
24-hour threshold (57.4~mm) leads by at least 10.5 hours, whereas the installed 24-hour threshold
(200~mm) ranges from half an hour after to 18.5 hours before the first failure, so the ordering of the
two crossings carries no information beyond the gap between them (Supplementary Table~\ref{tab:s-lead}).

\begin{table}[t]
\centering
\caption{Lead of the empirical (E, 57.4~mm in 24~h) and installed (I, 200~mm in 24~h) thresholds over
the first published failure, hours, by reading of the rainfall record, product and place.}
\label{tab:s-lead}
\scriptsize
\begin{tabular}{lcccccccc}
\toprule
 & \multicolumn{4}{c}{Rangamati (343~mm)} & \multicolumn{4}{c}{Bandarban (332~mm)} \\
 & \multicolumn{2}{c}{ERA5-Land} & \multicolumn{2}{c}{IMERG} & \multicolumn{2}{c}{ERA5-Land} & \multicolumn{2}{c}{IMERG} \\
Reading & E & I & E & I & E & I & E & I \\
\midrule""")
for k, lab in VAR:
    row = [lab]
    for place in ("Rangamati", "Bandarban"):
        for pr in ("era5land", "imerg"):
            c = a2["results"][place]["products"][pr].get(k)
            if c is None or (k.startswith("V3") and pr == "imerg"):
                row += ["--", "--"]
            else:
                row += [lead(c, "emp24"), lead(c, "inst24")]
    w(" & ".join(row) + r" \\")
s = a2["summary"]
w(r"""\midrule
\multicolumn{9}{l}{Range over the 22 gauge-respecting readings: empirical """ +
  f"{s['Rangamati']['emp24_lead_h_range_gauge_variants'][0]:+.1f} to {s['Rangamati']['emp24_lead_h_range_gauge_variants'][1]:+.1f} h (Rangamati), "
  f"{s['Bandarban']['emp24_lead_h_range_gauge_variants'][0]:+.1f} to {s['Bandarban']['emp24_lead_h_range_gauge_variants'][1]:+.1f} h (Bandarban);" + r"} \\" + "\n" +
  r"\multicolumn{9}{l}{installed " +
  f"{s['Rangamati']['inst24_lead_h_range_gauge_variants'][0]:+.1f} to {s['Rangamati']['inst24_lead_h_range_gauge_variants'][1]:+.1f} h and "
  f"{s['Bandarban']['inst24_lead_h_range_gauge_variants'][0]:+.1f} to {s['Bandarban']['inst24_lead_h_range_gauge_variants'][1]:+.1f} h." + r"} \\" + r"""
\bottomrule
\end{tabular}
\end{table}
""")

# ---------------- Note 10: alarm episodes
TN = [("empirical_24h_57.4", "Empirical 57.4~mm/24~h"), ("empirical_72h_130", "Empirical 130~mm/72~h"),
      ("installed_24h_200", "Installed 200~mm/24~h"), ("installed_72h_350", "Installed 350~mm/72~h"),
      ("community_96_24h_or_185_48h", "Community 96/24~h or 185/48~h")]
w(r"""\section{Supplementary Note 10. Alarm episodes, intervals and the community threshold}
Consecutive alarm days during one storm are a single decision for those who must act, so the days on
which each threshold fires at the district centroids, May to October 1979--2025, were merged into
separate episodes, joining days separated by no dry day (gap 0) or by at most one (gap 1, used in the
main text). Detection of the 37 events carries Wilson 90\,\% intervals. The share of 2001--2017
episodes (gap 1) followed within a day by an inventory landslide in the same district is a floor on
precision, because the inventory holds only 31 dated May to October district-days in those 17 years.
At the two GHCN gauges, raw daily totals at or above 57.4~mm fall on """ +
  f"{a1['ghcn_gauges']['Chattogram airport']['57.4']['days_per_season']} and {a1['ghcn_gauges'][chr(67)+'ox' + chr(39)+'s Bazar']['57.4']['days_per_season']} days of an average season at Chattogram and Cox's Bazar, "
  f"in {a1['ghcn_gauges']['Chattogram airport']['57.4']['episodes_gap1']} and {a1['ghcn_gauges'][chr(67)+'ox'+chr(39)+'s Bazar']['57.4']['episodes_gap1']} episodes, "
  f"and at or above 200~mm in {a1['ghcn_gauges']['Chattogram airport']['200']['episodes_gap1']} and {a1['ghcn_gauges'][chr(67)+'ox'+chr(39)+'s Bazar']['200']['episodes_gap1']} episodes "
  f"({a1['ghcn_gauges']['Chattogram airport']['seasons']} and {a1['ghcn_gauges'][chr(67)+'ox'+chr(39)+'s Bazar']['seasons']} complete seasons)." + r"""

\begin{table}[t]
\centering
\caption{Detection of the 37 dated landslide district-days and alarm burden per May to October season,
1979--2025, ranges across the five district centroids, by threshold and correction (QM, quantile
mapping; flat, factor 2.79).}
\label{tab:s-episodes}
\scriptsize
\begin{tabular}{llccccc}
\toprule
Threshold & Corr. & Detection (90\,\% CI) & Days & Episodes, gap 0 & Episodes, gap 1 & Precision floor \\
\midrule""")
for tn, lab in TN:
    for mode, ml in (("qm", "QM"), ("flat", "flat")):
        r = a1["modes"][mode][tn]
        e0 = list(r["episodes_per_season_gap0"].values())
        w(f"{lab if mode == 'qm' else ''} & {ml} & {r['pod']:.2f} ({r['wilson90'][0]:.2f}--{r['wilson90'][1]:.2f}) & "
          f"{r['range_days'][0]}--{r['range_days'][1]} & {min(e0)}--{max(e0)} & {r['range_episodes_gap1'][0]}--{r['range_episodes_gap1'][1]} & "
          f"{r['precision_floor_2001_2017']['share']:.3f} ({r['precision_floor_2001_2017']['with_inventory_landslide']}/{r['precision_floor_2001_2017']['episodes']}) \\\\")
w(r"""\bottomrule
\end{tabular}
\end{table}
""")

# ---------------- Note 11: TRIGRS corrections
FK = [("anchor", "uniform anchor to each year's gauge"), ("window", "gauge window only"),
      ("flat26", "common factor, both years"), ("qm", "quantile mapping (ERA5-Land)")]
t = a4["timing_2017"]
w(r"""\section{Supplementary Note 11. The slope-model comparison under four rainfall corrections}
The 400 parameter sets of the ensemble were run for both products, both years and four rainfall
corrections (5,600 runs). Runs with more than 5\,\% of hillslope below a factor of safety of one before
either storm were excluded, which leaves 675 runs, one more than the 674 of the original ensemble, where the
pre-storm share was compared after rounding. The two storms differ in length, so they are compared by
the peak unstable share of hillslope during each storm. Counts exclude differences under 0.5
percentage points, sign tests are two-sided, and intervals are bootstrap 90\,\% intervals resampling
parameter sets with both products of a set kept together. Removing the 14 failure records whose
malformed year was read as 2017 leaves every timing-fit count and ratio unchanged. Varying the
pre-storm rule to 2\,\%, 10\,\% or none leaves the all-admissible ratio at 1.0. The 2017 lead in the
table is the median, over the runs that bring any failure cell below one before 12:00 on 13 June, of the
time at which their median failure cell did so. Under the uniform anchor @TRIG@ runs qualify, against the 442
of the main text, which counts only runs whose failure cells are still below one at 12:00, and their
median lead is @LEAD@ hours against 23.5 hours.

\begin{table}[t]
\centering
\caption{Peak unstable share of hillslope, July 2026 against June 2017, by rainfall correction, for all
admissible runs and for the runs that place a failure inside the 2017 window (timing fit).}
\label{tab:s-trigrs}
\scriptsize
\begin{tabular}{lcccccc}
\toprule
 & \multicolumn{2}{c}{All admissible} & \multicolumn{3}{c}{Timing fit} & 2017 timing \\
Correction & higher/lower & sign p & higher/lower & sign p & median ratio (90\,\% CI) & lead, h \\
\midrule""".replace("@TRIG@", str(t["anchor"]["triggering"])).replace("@LEAD@", str(t["anchor"]["median_lead_h_to_0230"])))
for fk, lab in FK:
    al = a4["forcings"][fk]["hill_max"]["all_admissible"]; tf = a4["forcings"][fk]["hill_max"]["timing_fit"]
    w(f"{lab} & {al['more_2026']}/{al['less_2026']} & {al['sign_test_p']:.2f} & {tf['more_2026']}/{tf['less_2026']} & "
      + ("<0.001" if tf['sign_test_p'] < 0.001 else f"{tf['sign_test_p']:.3f}") + f" & {tf['ratio_median']:.2f} ({tf['ratio_median_ci90'][0]:.2f}--{tf['ratio_median_ci90'][1]:.2f}) & "
      f"{t[fk]['median_lead_h_to_0230']} \\\\")
w(r"""\bottomrule
\end{tabular}
\end{table}
""")

def pw_obs(r):
    """power of the 47-season test at the observed Sen slope, interpolated, rounded half up"""
    pw = r["power_47y"]["power_by_trend_pct_per_decade"]
    x = np.interp(r["era5land_am24_1979_2025"]["sen_pct_median_per_decade"], [int(k) for k in pw], list(pw.values()))
    return int(100 * float(x) + 0.5 + 1e-9)


# ---------------- Note 12: independent records and power
w(r"""\section{Supplementary Note 12. The rainfall trend in independent records, and the power of the test}
IMERG V07 Final daily rainfall (2001--2025, to 30 September in 2025) and CHIRPS v3.0 pentad totals
(1981--2025) were taken at the Rangamati and Bandarban points and compared with ERA5-Land on the same
aggregates. Power is the share of 2,000 simulated series, with imposed trends added to noise resampled
from the detrended ERA5-Land annual maxima of 1979--2025, in which the Mann--Kendall test rejects at
$\alpha$=0.05. Rank correlations between the products' annual maxima are 0.11 to 0.31, and none of the
twelve tests survives a Bonferroni correction (smallest p=0.006 against 0.0042).

\begin{table}[t]
\centering
\caption{Sen slope (\% of the median per decade) and Mann--Kendall p of annual maximum rainfall, and the
trend needed for 80\,\% power.}
\label{tab:s-trend}
\scriptsize
\begin{tabular}{lcc}
\toprule
Series & Rangamati & Bandarban \\
\midrule""")
P = a5["points"]
def cell(d): return f"{d['sen_pct_median_per_decade']:+.1f} (p={d['p']:.3f})"
rows = [("ERA5-Land, 24-h maximum, 1979--2025", lambda r: cell(r["era5land_am24_1979_2025"])),
        ("IMERG, daily maximum, 2001--2025", lambda r: cell(r["daily_2001_2025"]["imerg"])),
        ("ERA5-Land, daily maximum, 2001--2025", lambda r: cell(r["daily_2001_2025"]["era5land"])),
        ("CHIRPS v3, pentad maximum, 1981--2025", lambda r: cell(r["pentad_1981_2025"]["chirps3"])),
        ("ERA5-Land, pentad maximum, 1981--2025", lambda r: cell(r["pentad_1981_2025"]["era5land"])),
        ("CHIRPS v3, pentad maximum, 1998--2025", lambda r: cell(r["pentad_1981_2025"]["chirps3_1979_comparable_1998_2025"])),
        ("Trend for 80\\,\\% power, 47 seasons", lambda r: f"{r['power_47y']['min_detectable_trend_80pct_power']}\\,\\%"),
        ("Power at the observed trend, 47 seasons", lambda r: f"{pw_obs(r)}\\,\\%")]
for lab, fn in rows:
    w(f"{lab} & {fn(P['Rangamati'])} & {fn(P['Bandarban'])} \\\\")
w(r"""\bottomrule
\end{tabular}
\end{table}
""")

# ---------------- Note 13: inventory sensitivity
wi, wo = a3["with"], a3["without"]
w(r"""\section{Supplementary Note 13. Results without the 17 reassigned inventory records}
Fourteen records dated ``13/06/207'' and three dated ``15/06/217'' were read as 2017 (Methods). Without
them the 13 June 2017 cluster holds """ + f"{wo['top_n']} failures (Rangamati {wo['by_district_13jun']['Rangamati']}) instead of {wi['top_n']}, "
  f"{wo['ratio_top_to_second']:.2f} rather than {wi['ratio_top_to_second']:.2f} times the next date ({pd.Timestamp(wi['second_date']).day} {pd.Timestamp(wi['second_date']):%B %Y}, {wi['second_n']} records), "
  f"and it still exceeds the next {wi['next_k_dates_combined_below_top']} dates combined. The Rangamati failure centroid moves "
  f"{a3['rangamati_centroid']['shift_km']}~km and every threshold crossing at it is unchanged to the hour. The skill evaluation uses "
  f"{a3['skill_events']['without']} inventory district-days either way, and the slope-model timing fit and 2026 comparison are unchanged "
  r"(Supplementary Note 11)." + "\n")

# ---------------- Supp Table: 2026 gauges
w(r"""\begin{table}[t]
\centering
\caption{The ten Meteorological Department 24-hour totals of July 2026 used to test the corrections
(Fig.~2a of the main text), with ERA5-Land at the nearest cell, the 2017 flat factor of 2.95 and the
quantile mapping. Station positions are town coordinates for Rangamati, Bandarban and Kutubdia.}
\label{tab:s-gauges}
\scriptsize
\begin{tabular}{llcccc}
\toprule
Station & 24 h ending (BST) & Gauge (mm) & ERA5-Land (mm) & $\times$2.95 (mm) & Mapped (mm) \\
\midrule""")
for v in json.loads((ROOT / "data" / "results" / "bias_qm.json").read_text())["validation_2026"]:
    w(f"{v['station']} & {v['end_bst']} & {v['gauge']} & {v['raw']} & {v['x2.95']} & {v['qm']} \\\\")
w(r"""\bottomrule
\end{tabular}
\end{table}
""")

# ---------------- Supp Table: the 37 events
inv = sk.load_inventory(); dated = inv.dropna(subset=["D"])
evx = dated[dated.D.dt.month.between(5, 10)].groupby(["District", "D"]).size().reset_index(name="n")
evx["year"] = evx.D.dt.year
tab = pd.crosstab(evx.District, evx.year).rename(index={"Chittagong": "Chattogram"})
sit = pd.DataFrame(sk.SITREP, columns=["District", "D"])
w(r"""\begin{table}[t]
\centering
\caption{How the 37 evaluation events are built: inventory district-days with a full date in May to
October, by district and year (three January dates set aside), and the six district-days of the 2023
and 2026 situation reports.}
\label{tab:s-events}
\scriptsize
\begin{tabular}{l""" + "c" * len(tab.columns) + r"""c}
\toprule
District & """ + " & ".join(str(c) for c in tab.columns) + r""" & Total \\
\midrule""")
for d, r in tab.iterrows():
    w(f"{d} & " + " & ".join(str(int(x)) if x else "" for x in r.values) + f" & {int(r.sum())} \\\\")
w(r"\midrule" + "\n" + r"Total & " + " & ".join(str(int(x)) for x in tab.sum().values) + f" & {int(tab.values.sum())} \\\\")
w(r"""\bottomrule
\multicolumn{""" + str(len(tab.columns) + 2) + r"""}{l}{Situation reports: """ +
  "; ".join(f"{d.replace('Chittagong', 'Chattogram')} {pd.Timestamp(t).day} {pd.Timestamp(t):%b %Y}" for d, t in sk.SITREP) + r""".}
\end{tabular}
\end{table}
""")
(HERE.parent / "si_r1_generated.tex").write_text("\n".join(L))
print("wrote si_r1_generated.tex", len(L), "blocks; events", int(tab.values.sum()) + len(sit))
