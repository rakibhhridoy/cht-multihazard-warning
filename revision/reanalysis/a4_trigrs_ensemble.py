#!/usr/bin/env python3
"""R1 analysis A4 — the TRIGRS ensemble re-run for the revision (answers R1-2.2, R1-2.6, R2-L6, R4.3).

Same 400 Latin-hypercube parameter sets (seed 2017) and the same Rangamati domain as the submitted
ensemble (modelling/scripts/ensemble_trigrs.py); TRIGRS runs on the one-row slope lookup exactly as
there, but the landscape metrics are computed here from slopes held in memory, which makes a run
about a second. Each set is run for both products, both years and four forcings:

  anchor   uniform scaling of the whole series to the gauge (submitted: 343 mm 2017, 287 mm 2026)
  window   only the gauge's 24-h reporting window scaled to the gauge total, rain outside it
           uncorrected (24 h to 06:00 on 13 Jun 2017 / 8 Jul 2026)
  flat26   both years scaled by the same climatological factor, the 2026 median gauge ratio
           (ERA5-Land 2.79, IMERG Late 2.06), so neither year is tuned to its own gauge
  qm       ERA5-Land quantile-mapped onto the GHCN gauges (skill.py); ERA5-Land only

Per run: pre-storm unstable hill share (admissibility, < 5 %), hill share at the submitted end time
(13 Jun 12:00 / 14 Jul 18:00), the MAXIMUM hill share during the storm, unstable-share-hours over the
storm, and for the failure cells the share first failing inside the 02:30-11:00 window and the median
first failure time, for two failure masks: all 160 failures (155 cells) and without the 14 records
whose malformed year 13/06/207 was read as 2017.
Writes reanalysis/out/a4_trigrs_runs.csv and a4_trigrs_timelines.npz."""
import json, os, shutil, subprocess, sys, time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import numpy as np, pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "modelling" / "scripts")); sys.path.insert(0, str(ROOT / "data" / "scripts"))
import run_trigrs as rt, ensemble_trigrs as et   # noqa: E402

OUT = Path(__file__).resolve().parent / "out"; OUT.mkdir(exist_ok=True)
WORK = Path(os.environ.get("A4_WORK", "/tmp/a4_trigrs"))
INP = ROOT / "modelling" / "inputs"
K_ANCHOR = {"2017": {"era5land": 2.948, "imerg": 1.592},      # june2017_crossings.json K_high
            "2026": {"era5land": 2.697, "imerg": 2.186}}      # rangamati2026/forcing.json
FLAT26 = {"era5land": 2.79, "imerg": 2.06}                    # event2026: median gauge ratios
GAUGE = {"2017": (343.0, "2017-06-13 06:00"), "2026": (287.0, "2026-07-08 06:00")}
T0 = {"2017": pd.Timestamp("2017-06-10 00:00"), "2026": pd.Timestamp("2026-07-01 00:00")}
OUTT = {"2017": pd.DatetimeIndex([pd.Timestamp("2017-06-10 01:00")]).append(pd.date_range("2017-06-12 00:00", "2017-06-14 00:00", freq="h")),
        "2026": pd.DatetimeIndex([pd.Timestamp("2026-07-01 01:00")]).append(pd.date_range("2026-07-03 00:00", "2026-07-14 18:00", freq="3h"))}
END_SUBMITTED = {"2017": pd.Timestamp("2017-06-13 12:00"), "2026": pd.Timestamp("2026-07-14 18:00")}
WIN = (pd.Timestamp("2017-06-13 02:30"), pd.Timestamp("2017-06-13 11:00"))


def forcings():
    import skill as sk
    tq = pd.read_csv(sk.RES / "qm_transfer.csv"); x, y = tq.era5land_mm.values, tq.gauge_mm.values
    F = {}
    for yr, folder in (("2017", "rangamati2017"), ("2026", "rangamati2026")):
        anchored = pd.read_csv(INP / folder / "forcing_mm_per_h.csv", index_col=0, parse_dates=True)
        for prod in ("era5land", "imerg"):
            raw = anchored[prod] / K_ANCHOR[yr][prod]
            F[(yr, prod, "anchor")] = anchored[prod]
            g, wend = GAUGE[yr]; we = pd.Timestamp(wend)
            win = (raw.index > we - pd.Timedelta(hours=24)) & (raw.index <= we)
            w = raw.copy(); w[win] = raw[win] * g / raw[win].sum(); F[(yr, prod, "window")] = w
            F[(yr, prod, "flat26")] = raw * FLAT26[prod]
            if prod == "era5land":
                F[(yr, prod, "qm")] = sk.corrected(raw, x, y, "qm")
    return F


def masks():
    import skill as sk
    f = pd.read_csv(INP / "rangamati2017" / "failures.csv")
    inv = sk.load_inventory()
    bad = inv[inv.Date.astype(str).str.strip() == "13/06/207"][["lat", "lon"]]
    key = lambda d: set(zip(d.lat.round(6), d.lon.round(6)))
    reas = f.apply(lambda r: (round(r.lat, 6), round(r.lon, 6)) in key(bad), axis=1)
    m_all = np.load(INP / "rangamati2017" / "failure_mask.npy").astype(bool)
    m_no = np.zeros_like(m_all); keep = f[~reas]; m_no[keep.row.values, keep.col.values] = True
    return m_all, m_no, int(reas.sum())


_G = {}


def init():
    slope = rt.read_asc(INP / "rangamati2017" / "slope.asc")
    m_all, m_no, _ = masks()
    _G.update(hill=slope[(slope >= 5.0) & ~m_all], f_all=slope[m_all], f_no=slope[m_no], F=forcings())


def one(job):
    i, q, prod, yr, fk = job
    F = _G["F"].get((yr, prod, fk))
    if F is None:
        return None
    p = {"c": q["c"], "phi": q["phi"], "uws": q["uws"], "Ks": q["Ks"], "D0": q["Ks"] * q["D0_Ks"],
         "zmax": q["zmax"], "dwt": q["zmax"] * q["dwt_f"], "rizero": q["rizero"]}
    d = WORK / f"w{os.getpid()}"; (d / "out").mkdir(parents=True, exist_ok=True)
    for g in list((d / "out").glob("TR*")) + [d / "TRgrid_size.txt"]:
        g.unlink(missing_ok=True)
    sf, df = rt.write_lut(d)
    for name, val in (("zones.asc", 1), ("zmax.asc", p["zmax"]), ("depthwt.asc", p["dwt"]), ("rizero.asc", p["rizero"])):
        rt.write_const(d / name, df, val)
    ot = OUTT[yr]
    rates = (F.values / 1000.0 / 3600.0).tolist()
    (d / "tr_in.txt").write_text(rt.tr_in(p, f"{yr}{prod}{fk}{i}", rates, sf, df, T0[yr], ot))
    log = subprocess.run([str(rt.TRG)], cwd=d, capture_output=True, text=True)
    if "TRIGRS finished" not in log.stdout:
        return {"i": i, "product": prod, "year": yr, "forcing": fk, "error": log.stdout[-200:]}
    lut = np.stack([np.atleast_2d(rt.read_asc(d / "out" / f"TRfs_min_r_{k+1}.asc"))[0] for k in range(len(ot))])
    lut = np.where(lut < 0, np.nan, lut)
    below = lambda s: np.stack([np.interp(s, rt.LUT, f) < 1.0 for f in lut])     # [T, cells]
    hb = below(_G["hill"]).mean(axis=1)
    storm = ot > ot[0]
    dt_h = np.r_[0, np.diff(ot.values).astype("timedelta64[m]").astype(float) / 60.0]
    row = {"i": i, "product": prod, "year": yr, "forcing": fk, **q,
           "rain_total_mm": round(float(F.sum()), 1), "rain_max24_mm": round(float(F.rolling(24, min_periods=1).sum().max()), 1),
           "hill_prestorm": round(float(hb[0]), 4),
           "hill_end_submitted": round(float(hb[ot.get_loc(END_SUBMITTED[yr])]), 4),
           "hill_max": round(float(hb[storm].max()), 4),
           "hill_share_hours": round(float((hb * dt_h)[storm].sum()), 2)}
    for mk in ("all", "no"):
        fb = below(_G[f"f_{mk}"])
        cap = ot <= END_SUBMITTED[yr]                     # first-failure timing up to the submitted end time
        fbc = fb[cap]
        first = np.where(fbc.any(axis=0), fbc.argmax(axis=0), -1)
        tf = pd.Series([ot[k] for k in first if k > 0], dtype="datetime64[ns]")
        n = fb.shape[1]
        row[f"fail_{mk}_share_max"] = round(float(fb[storm].mean(axis=1).max()), 4)
        row[f"fail_{mk}_median_first"] = str(tf.median()) if len(tf) else None
        if yr == "2017":
            row[f"fail_{mk}_in_window"] = round(float(((tf >= WIN[0].floor("h")) & (tf <= WIN[1])).sum() / n), 4)
            row[f"fail_{mk}_before_window"] = round(float((tf < WIN[0].floor("h")).sum() / n), 4)
    return row, (i, prod, yr, fk, hb.astype(np.float16))


if __name__ == "__main__":
    # Checkpointed: each finished run is appended to a4_trigrs_runs.csv and its hill-share timeline
    # saved to out/a4_tl/, so a killed job resumes where it stopped.
    WORK.mkdir(parents=True, exist_ok=True)
    TL = OUT / "a4_tl"; TL.mkdir(exist_ok=True)
    csv = OUT / "a4_trigrs_runs.csv"
    done = set()
    if csv.exists():
        d = pd.read_csv(csv); done = set(zip(d.i, d["product"], d.year.astype(str), d.forcing))
    params = et.sample(400, 2017)
    jobs = [(i, q, prod, yr, fk) for i, q in enumerate(params) for prod in ("era5land", "imerg")
            for yr in ("2017", "2026") for fk in ("anchor", "window", "flat26", "qm")
            if not (fk == "qm" and prod == "imerg") and (i, prod, yr, fk) not in done]
    print(f"{len(done)} done, {len(jobs)} to run", flush=True)
    t0 = time.time()
    with ProcessPoolExecutor(max_workers=7, initializer=init) as ex:
        for k, r in enumerate(ex.map(one, jobs, chunksize=2)):
            if r is None: continue
            row = r if isinstance(r, dict) else r[0]
            pd.DataFrame([row]).to_csv(csv, mode="a", header=not csv.exists(), index=False)
            if not isinstance(r, dict):
                i, prod, yr, fk, hb = r[1]; np.save(TL / f"{yr}_{prod}_{fk}_{i:04d}.npy", hb)
            if (k + 1) % 100 == 0:
                print(f"{k+1}/{len(jobs)} {time.time()-t0:.0f}s", flush=True)
    np.save(OUT / "a4_times_2017.npy", OUTT["2017"].astype(str).values)
    np.save(OUT / "a4_times_2026.npy", OUTT["2026"].astype(str).values)
    _, _, nre = masks()
    (OUT / "a4_meta.json").write_text(json.dumps({"reassigned_in_domain": nre, "last_session_seconds": round(time.time() - t0)}, indent=1))
    print("done", f"{time.time()-t0:.0f}s")
