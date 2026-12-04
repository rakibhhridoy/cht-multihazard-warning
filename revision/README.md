# First-revision analyses (npj Natural Hazards, major revision of 3 December 2026)

Scripts import the pipeline in `data/scripts/` and `modelling/scripts/` and never modify it. Outputs are in `out/`, the fetched point rainfall in `data/`.

| Script | Output | What it does |
|---|---|---|
| `a1_alarm_episodes.py` | `out/a1_alarm_episodes.json` | Alarm days merged into separate episodes, Wilson intervals, bootstrap bands (seed 20261203), the community threshold, precision floor, GHCN gauge episodes |
| `a2_leadtime_sensitivity.py` | `out/a2_leadtime_sensitivity.json` | June 2017 threshold lead times under 22 gauge-respecting readings at the Rangamati and Bandarban failures |
| `a3_inventory_sensitivity.py` | `out/a3_inventory_sensitivity.json` | Results without the 17 reassigned inventory records |
| `a4_trigrs_ensemble.py`, `a4_trigrs_summary.py` | `out/a4_trigrs_runs.csv`, `out/a4_trigrs_summary.json` | TRIGRS re-ensemble: 400 Latin-hypercube sets (seed 2017) x 2 products x 2 years x 4 rainfall corrections; peak-share comparison, sign tests, bootstrap (seed 2026). Per-run timelines (1.4 GB) are regenerated, not shipped |
| `a5_fetch_independent_rain.py`, `a5_climate_r1.py` | `data/*.csv`, `out/a5_climate_r1.json` | IMERG V07 Final daily and CHIRPS v3.0 pentads at Rangamati and Bandarban; Mann-Kendall trends and test power (seed 7) |
| `a6_warming_range.py` | `out/a6_warming_range.json` | Warming sensitivity of the thresholds in days and episodes under both corrections |
| `make_si_tables.py` | `../si_r1_generated.tex` | Supplementary Notes 9-13 and their tables |

The new claims are block R1 of `review/claims-register.md`; `review/claims-register.csv` is the machine-readable form (`python3 review/register_to_csv.py`).
