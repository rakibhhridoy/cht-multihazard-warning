#!/usr/bin/env python3
"""R1 analysis A5 (fetch) — independent rainfall records for the trend test (R1-2.7).

1. IMERG V07 Final DAILY (GPM_3IMERGDF.07), May-October 2001-2025, by OPeNDAP subset of a small box
   holding the Rangamati and Bandarban points (Earthdata login via ~/.netrc). UTC calendar days.
2. CHIRPS v3.0 PENTAD totals (station-blended; the daily CHIRPS v3 is only these pentads split by
   ERA5 or IMERG timing, so it is not used), May-October 1981-2025, read from the global COGs by
   HTTP range request.
Both are cached to reanalysis/data/ and the fetch resumes where it stopped.
Usage: a5_fetch_independent_rain.py imerg|chirps"""
import sys, time, re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import numpy as np, pandas as pd, requests

D = Path(__file__).resolve().parent / "data"; D.mkdir(exist_ok=True)
PTS = {"Rangamati": (22.5954, 92.1431), "Bandarban": (22.1953, 92.2184)}
IM = "https://gpm1.gesdisc.eosdis.nasa.gov/opendap/GPM_L3/GPM_3IMERGDF.07/{y}/{m:02d}/3B-DAY.MS.MRG.3IMERG.{d}-S000000-E235959.V07{v}.nc4"
# IMERG grid: lon -179.95..179.95 (3600), lat -89.95..89.95 (1800), variable precipitation[time][lon][lat]
LI = lambda lon: int(round((lon + 179.95) / 0.1)); LJ = lambda lat: int(round((lat + 89.95) / 0.1))
I0, I1 = min(LI(p[1]) for p in PTS.values()), max(LI(p[1]) for p in PTS.values())
J0, J1 = min(LJ(p[0]) for p in PTS.values()), max(LJ(p[0]) for p in PTS.values())


def imerg_day(day, s):
    for v in ("B", "C", "A"):
        u = IM.format(y=day.year, m=day.month, d=day.strftime("%Y%m%d"), v=v) + f".ascii?precipitation[0][{I0}:{I1}][{J0}:{J1}]"
        for attempt in range(4):
            try:
                r = s.get(u, timeout=120)
            except requests.RequestException:
                time.sleep(5 * (attempt + 1)); continue
            if r.status_code == 404: break
            if r.status_code != 200: time.sleep(5 * (attempt + 1)); continue
            rows = [l for l in r.text.splitlines() if l.startswith("precipitation.precipitation[")]
            vals = np.array([[float(x) for x in l.split(",")[1:]] for l in rows])       # [lon][lat]
            out = {"date": day.strftime("%Y-%m-%d"), "version": v}
            for nm, (la, lo) in PTS.items():
                out[nm] = float(vals[LI(lo) - I0, LJ(la) - J0])
            return out
    return {"date": day.strftime("%Y-%m-%d"), "version": None}


def fetch_imerg():
    f = D / "imerg_daily_points.csv"
    done = set(pd.read_csv(f).date) if f.exists() else set()
    days = [d for y in range(2001, 2026) for d in pd.date_range(f"{y}-05-01", f"{y}-10-31")]
    todo = [d for d in days if d.strftime("%Y-%m-%d") not in done]
    print(f"IMERG: {len(todo)} of {len(days)} days to fetch", flush=True)
    s = requests.Session()
    with ThreadPoolExecutor(2) as ex:
        buf = []
        for k, r in enumerate(ex.map(lambda d: imerg_day(d, s), todo)):
            buf.append(r)
            if len(buf) >= 200 or k + 1 == len(todo):
                pd.DataFrame(buf).to_csv(f, mode="a", header=not f.exists(), index=False); buf = []
                print(f"  {k+1}/{len(todo)}", flush=True)


def chirps_one(key):
    # Returns a row without values if every attempt fails; resume refetches those rows.
    import rasterio
    y, m, p = key
    u = f"/vsicurl/https://data.chc.ucsb.edu/products/CHIRPS/v3.0/pentads/global/cogs/chirps-v3.0.{y}.{m:02d}.{p}.cog"
    for attempt in range(4):
        try:
            with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", CPL_VSIL_CURL_USE_HEAD="NO"):
                with rasterio.open(u) as src:
                    out = {"year": y, "month": m, "pentad": p}
                    for nm, (la, lo) in PTS.items():
                        r, c = src.index(lo, la)
                        out[nm] = float(src.read(1, window=((r, r + 1), (c, c + 1)))[0, 0])
                    return out
        except Exception:
            time.sleep(5 * (attempt + 1))
    return {"year": y, "month": m, "pentad": p}


def fetch_chirps():
    f = D / "chirps3_pentads_points.csv"
    done = set(map(tuple, pd.read_csv(f).dropna()[["year", "month", "pentad"]].values)) if f.exists() else set()   # empty rows are refetched
    keys = [(y, m, p) for y in range(1981, 2026) for m in range(5, 11) for p in range(1, 7)]
    todo = [k for k in keys if k not in done]
    print(f"CHIRPS: {len(todo)} of {len(keys)} pentads to fetch", flush=True)
    with ThreadPoolExecutor(2) as ex:
        buf = []
        for k, r in enumerate(ex.map(chirps_one, todo)):
            buf.append(r)
            if len(buf) >= 100 or k + 1 == len(todo):
                pd.DataFrame(buf).to_csv(f, mode="a", header=not f.exists(), index=False); buf = []
                print(f"  {k+1}/{len(todo)}", flush=True)


HARMONY = ("https://harmony.earthdata.nasa.gov/C2723754864-GES_DISC/ogc-api-coverages/1.0.0/collections/parameter_vars/coverage/rangeset"
           "?variable=precipitation&subset=lat(22.1:22.7)&subset=lon(92.1:92.3)"
           "&subset=time(%22{a}T00:00:00Z%22:%22{b}T23:59:59Z%22)&format=application/x-netcdf4&maxResults=400")


def fetch_imerg_harmony():
    """IMERG Final daily by NASA Harmony spatial subsetting (the GES DISC OPeNDAP host refused
    connections on 2026-12-03). One job per season; IMERG Final daily currently ends 30 Sep 2025."""
    import io, xarray as xr
    f = D / "imerg_daily_points.csv"
    done = set(pd.read_csv(f).date) if f.exists() else set()
    s = requests.Session()
    for y in range(2001, 2026):
        if sum(1 for d in done if d.startswith(str(y))) >= 150:
            continue
        def get_json(u, tries=20):
            for attempt in range(tries):                       # network to Earthdata is intermittent
                try:
                    return s.get(u, timeout=120).json()
                except Exception as e:
                    print(f"  retry {attempt+1}: {type(e).__name__}", flush=True); time.sleep(min(30 * (attempt + 1), 300))
            raise RuntimeError(f"gave up on {u}")
        j = get_json(HARMONY.format(a=f"{y}-05-01", b=f"{y}-10-31"))
        jid = j["jobID"]
        while j.get("status") not in ("successful", "failed", "complete_with_errors", "canceled"):
            time.sleep(15); j = get_json(f"https://harmony.earthdata.nasa.gov/jobs/{jid}")
        links = [l["href"] for l in j.get("links", []) if l.get("rel") == "data"]
        def one(u):
            for attempt in range(4):
                try:
                    b = s.get(u, timeout=120).content
                    ds = xr.open_dataset(io.BytesIO(b), engine="h5netcdf")
                    out = {"date": str(pd.Timestamp(ds.time.values[0]).date()), "version": "harmony"}
                    for nm, (la, lo) in PTS.items():
                        out[nm] = float(ds.precipitation.isel(time=0).sel(lat=la, lon=lo, method="nearest"))
                    return out
                except Exception:
                    time.sleep(5 * (attempt + 1))
            return None
        with ThreadPoolExecutor(2) as ex:
            rows = [r for r in ex.map(one, links) if r]
        pd.DataFrame(rows).to_csv(f, mode="a", header=not f.exists(), index=False)
        print(f"{y}: job {j['status']}, {len(links)} granules, {len(rows)} rows", flush=True)


if __name__ == "__main__":
    {"imerg": fetch_imerg, "imerg_harmony": fetch_imerg_harmony, "chirps": fetch_chirps}[sys.argv[1]]()
