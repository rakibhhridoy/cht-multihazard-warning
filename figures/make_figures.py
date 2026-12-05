#!/usr/bin/env python3
"""Build the six manuscript figures (version 2, Nature/npj style).

File names follow the rendered figure numbers:
  fig1_june2017_hourly  - study area and the June 2017 storm (Section 3)
  fig2_skill            - correcting the reanalysis and the cost of the thresholds (Section 3)
  fig3_three_events     - the three compound events (Section 4)
  fig4_rangamati        - Rangamati 2017 against 2026, and where the 2026 deaths fell (Section 5)
  fig5_climatology      - 1950-2025 annual maxima (Section 5)
  fig6_models           - TRIGRS timing and the 2026 replay (Section 6)

Rainfall: ERA5-Land hourly from the Copernicus CDS and IMERG V07 half-hourly, processed by
data/scripts/rain_analysis.py (de-accumulation, local time, gauge anchoring).
Terrain: Copernicus GLO-90 tiles in data/dem/cop90/. Districts: geoBoundaries ADM2 in data/admin/.
Both, and the camp outlines, are fetched by data/scripts/fetch_public_inputs.py. The map figures also
need geopandas, shapely and rasterio.
Camps: ISCG/RRRC A1 camp outlines (12 Apr 2023). Failures: Rabby & Li inventory, 13 Jun 2017.
Event facts are taken from review/claims-register.md (IDs noted inline).
The version-1 figures and script are kept in figures/_v1_2026-10-08/.
"""
import json, math, urllib.request, urllib.parse, time, sys
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
import matplotlib.patheffects as pe
from matplotlib.lines import Line2D
from matplotlib.patches import Rectangle

# The same file runs from the public repository (figures/) and from the manuscript tree
# (manuscript/figures/), so the project root is the nearest ancestor holding data/.
ROOT = next(p for p in Path(__file__).resolve().parents if (p / "data" / "scripts").is_dir())
# outputs of the first-revision analyses: revision/reanalysis/out in the public repository,
# npjRevision_R1/reanalysis/out in the working tree
REAN = next((d for d in (ROOT / "revision" / "reanalysis" / "out", ROOT / "npjRevision_R1" / "reanalysis" / "out") if d.is_dir()),
            ROOT / "revision" / "reanalysis" / "out")
CACHE = ROOT / "data" / "figdata"; CACHE.mkdir(parents=True, exist_ok=True)
OUT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "data" / "scripts"))

# ---- validated palette (dataviz reference, light; all checks pass) ------------------------
RAIN, SLIDE, FLOOD, WARN = "#2a78d6", "#eb6834", "#1baf7a", "#eda100"
INK, INK2, MUTED, GRID, BAND = "#0b0b0b", "#0b0b0b", "#8a8984", "#e6e5e1", "#f0efec"   # INK2 set to black (R1 author request: no grey text)
SLIDE_T, WARN_T, SEA = "#fbe1d6", "#fcefcc", "#e4ecf2"

# ---- typography: Nature style, sans-serif, 5-7 pt, TrueType embedded ---------------------
plt.rcParams.update({
    "font.family": "sans-serif", "font.sans-serif": ["Arial", "Helvetica", "DejaVu Sans"],
    "font.size": 7, "axes.titlesize": 7, "axes.labelsize": 7,
    "xtick.labelsize": 6.5, "ytick.labelsize": 6.5, "legend.fontsize": 6.5,
    "axes.edgecolor": INK2, "axes.labelcolor": INK, "xtick.color": INK2, "ytick.color": INK2,
    "axes.spines.top": False, "axes.spines.right": False,
    "axes.linewidth": 0.5, "xtick.major.width": 0.5, "ytick.major.width": 0.5,
    "xtick.major.size": 2.5, "ytick.major.size": 2.5, "lines.linewidth": 1.0,
    "pdf.fonttype": 42, "ps.fonttype": 42, "svg.fonttype": "none",
    "savefig.facecolor": "white", "figure.facecolor": "white", "savefig.dpi": 300,
})
HALO = [pe.withStroke(linewidth=2.2, foreground="white")]
W2 = 7.09                                   # double-column width, 180 mm


def letter(ax, s, x=-0.02, y=1.0, fig=None):
    """Bold lower-case panel letter, Nature style, at the top-left of an axes."""
    ax.text(x, y, s, transform=ax.transAxes, fontsize=8, fontweight="bold", color=INK,
            ha="right", va="bottom")


def heading(ax, s, pad=4):
    ax.set_title(s, loc="left", fontsize=7, color=INK, pad=pad, fontweight="normal")


def grid(ax, axis="y"):
    ax.grid(axis=axis, color=GRID, lw=0.45); ax.set_axisbelow(True)


def save(fig, stem):
    fig.savefig(OUT / f"{stem}.pdf", bbox_inches="tight")
    fig.savefig(OUT / f"{stem}.png", dpi=300, bbox_inches="tight")
    plt.close(fig)


# ======================================================================================
# data helpers (unchanged from version 1)
# ======================================================================================
def hourly(lat, lon, start, end, tag):
    f = CACHE / f"{tag}.csv"
    if f.exists():
        return pd.read_csv(f, parse_dates=["time"])
    q = urllib.parse.urlencode({"latitude": lat, "longitude": lon, "start_date": start, "end_date": end,
                                "hourly": "precipitation", "timezone": "Asia/Dhaka"})
    for i in range(4):
        try:
            d = json.load(urllib.request.urlopen("https://archive-api.open-meteo.com/v1/archive?" + q, timeout=60))
            break
        except Exception:
            time.sleep(3 * (i + 1))
    df = pd.DataFrame({"time": pd.to_datetime(d["hourly"]["time"]), "mm": d["hourly"]["precipitation"]}).fillna(0)
    df.to_csv(f, index=False)
    return df


import rain_analysis as ra
_ERA = None
def era5land_point(lat, lon, start, end):
    """Hourly ERA5-Land at a point, cached to data/figdata/ so the figure rebuilds without the
    raw NetCDF. Delete the cache file to re-derive the series from source."""
    f = CACHE / ("era5land_%s_%s_%s.csv" % (lat, lon, start[:10]))
    if f.exists():
        return pd.read_csv(f, index_col=0, parse_dates=True).iloc[:, 0]
    global _ERA
    if _ERA is None:
        _ERA = ra.era5land_hourly()[1]
    s = ra.point(_ERA, lat, lon, "valid_time").loc[start:end]
    if s.index.max() < pd.Timestamp(end):
        # The event files stop on 14 July 2026; the season file of the climatology archive
        # gives identical hourly values at this cell (checked to 4e-6 mm) and runs further.
        import climatology as cl
        season = sorted((cl.ARCHIVE).glob("era5land_tp_%s.nc" % start[:4]))
        _glob, cl.glob.glob = cl.glob.glob, (lambda p: [str(x) for x in season])
        try:
            ext = cl.point_series(cl.load_hourly(), lat, lon)
        finally:
            cl.glob.glob = _glob
        s = pd.concat([s, ext.loc[s.index.max() + pd.Timedelta(hours=1):end]])
    s.to_csv(f)
    return s


BANDARBAN = (22.1953, 92.2184)      # Bandarban town, where the 2017 gauge peak was reported
RANGAMATI = (22.5954, 92.1431)      # centroid of the 160 Rangamati failures, 13 Jun 2017

# ======================================================================================
# map layers
# ======================================================================================
ADM2 = ROOT / "data" / "admin" / "bgd_adm2.geojson"          # geoBoundaries ADM2, data/scripts/fetch_public_inputs.py
CAMPS = ROOT / "data" / "camps" / "20230412_A1_Camp_Outlines.shp"
DEM90 = ROOT / "data" / "dem" / "cop90"
REGION = ["Rangamati", "Bandarban", "Khagrachhari", "Chittagong", "Cox's Bazar"]
# BMD rain gauges (town coordinates, as data/scripts/event2026.py) and FFWC river gauges
# (as data/scripts/shared_clock.py)
RAIN_GAUGES = {"Rangamati": (22.64, 92.20), "Bandarban": (22.20, 92.22), "Chattogram": (22.35, 91.82),
               "Cox's Bazar": (21.43, 91.93), "Kutubdia": (21.82, 91.85)}
RIVER_GAUGES = {"Sangu": (22.195, 92.218), "Matamuhuri": (21.78, 92.19)}


def layers():
    import geopandas as gpd
    adm = gpd.read_file(ADM2).to_crs(4326)
    adm["geometry"] = adm.geometry.simplify(0.001, preserve_topology=True)   # ~100 m, far below print size
    camps = gpd.read_file(CAMPS).to_crs(4326)
    inv = pd.read_csv(ROOT / "data" / "rabby_li_inventory" / "inventory_wgs84.csv")
    inv["Date"] = inv["Date"].astype(str).str.strip().replace(ra.DATE_FIXES)
    f17 = inv[inv.Date == "13/06/2017"]                                   # Q2: 257 points
    assert len(f17) == 257, len(f17)
    return adm, camps, f17


def hillshade(bounds, res=0.0022):
    """Merged GLO-90 elevation and a multidirectional hillshade on a lon/lat grid, cached."""
    f = CACHE / ("hillshade_%.2f_%.2f_%.2f_%.2f_%g.npz" % (*bounds, res))
    if f.exists():
        z = np.load(f); return z["hs"], z["elev"], tuple(z["ext"])
    import rasterio
    from rasterio.merge import merge
    srcs = [rasterio.open(p) for p in sorted(DEM90.glob("Copernicus_*.tif"))]
    elev, tr = merge(srcs, bounds=bounds, res=res, nodata=-9999, resampling=rasterio.enums.Resampling.average)
    elev = elev[0].astype(float); elev[elev == -9999] = np.nan
    lat0 = (bounds[1] + bounds[3]) / 2
    dy = res * 111_320; dx = dy * math.cos(math.radians(lat0))
    z = np.nan_to_num(elev, nan=0.0) * 2.0                                  # mild exaggeration
    gy, gx = np.gradient(z, dy, dx)
    slope = np.arctan(np.hypot(gx, gy)); aspect = np.arctan2(-gx, gy)
    hs = np.zeros_like(z)
    for az, w in [(315, 0.5), (270, 0.25), (360, 0.25)]:
        a, alt = math.radians(az), math.radians(40)
        hs += w * (np.sin(alt) * np.cos(slope) + np.cos(alt) * np.sin(slope) * np.cos(a - aspect))
    ext = (bounds[0], bounds[2], bounds[1], bounds[3])
    np.savez_compressed(f, hs=hs, elev=elev, ext=np.array(ext))
    return hs, elev, ext


def basemap(ax, adm, bounds, region_fade=True):
    """Hillshaded terrain, sea, Bangladesh districts; terrain outside Bangladesh is faded."""
    from matplotlib.colors import LinearSegmentedColormap
    hs, elev, ext = hillshade(bounds)
    ax.set_facecolor(SEA)
    land = np.isfinite(elev) & (elev > 0.5)
    shade = LinearSegmentedColormap.from_list("hs", ["#7f7c75", "#c9c6bf", "#fbfaf7"])
    rgba = shade(np.clip((hs - 0.45) / 0.5, 0, 1))
    rgba[..., 3] = np.where(land, 1.0, 0.0)
    ax.imshow(rgba, extent=ext, origin="upper", interpolation="bilinear", zorder=0)
    # fade terrain outside Bangladesh by drawing a white veil with Bangladesh cut out
    import shapely
    bd = adm.union_all() if hasattr(adm, "union_all") else adm.unary_union
    box = shapely.box(bounds[0], bounds[1], bounds[2], bounds[3])
    outside = box.difference(bd)
    import geopandas as gpd
    gpd.GeoSeries([outside]).plot(ax=ax, color="white", alpha=0.62, lw=0, zorder=1)
    import shapely
    adm = adm.clip(shapely.box(bounds[0] - 0.1, bounds[1] - 0.1, bounds[2] + 0.1, bounds[3] + 0.1))
    adm.boundary.plot(ax=ax, color="white", lw=0.9, zorder=2)
    adm.boundary.plot(ax=ax, color="#7d7a73", lw=0.35, zorder=2)
    gpd.GeoSeries([bd]).boundary.plot(ax=ax, color=INK2, lw=0.6, zorder=2)
    ax.set_xlim(bounds[0], bounds[2]); ax.set_ylim(bounds[1], bounds[3])
    ax.set_aspect(1 / math.cos(math.radians((bounds[1] + bounds[3]) / 2)))
    ax.set_xticks([]); ax.set_yticks([])
    for s in ax.spines.values():
        s.set_visible(True); s.set_color(INK2); s.set_linewidth(0.5)


def scalebar(ax, lon, lat, km=20):
    dlon = km / (111.32 * math.cos(math.radians(lat)))
    ax.plot([lon, lon + dlon], [lat, lat], color=INK, lw=1.4, solid_capstyle="butt", zorder=6)
    ax.text(lon + dlon / 2, lat + 0.03, f"{km} km", ha="center", va="bottom", fontsize=6.0, color=INK, zorder=6,
            path_effects=HALO)


def north(ax, lon, lat):
    ax.annotate("N", xy=(lon, lat + 0.09), xytext=(lon, lat), ha="center", va="bottom", fontsize=6,
                fontweight="bold", color=INK, zorder=6,
                arrowprops=dict(arrowstyle="-|>", lw=0.6, color=INK, shrinkA=6, shrinkB=0))


# ======================================================================================
# Figure 1 - where, and the June 2017 storm hour by hour
# ======================================================================================
def fig1():
    adm, camps, f17 = layers()
    reg = adm[adm.shapeName.isin(REGION)]
    d = pd.read_csv(ROOT / "data" / "results" / "june2017_hourly_rangamati.csv", index_col=0, parse_dates=True)
    prods = [("ERA5-Land", "era5land_raw", RAIN), ("IMERG", "imerg_raw", SLIDE)]
    t0, t1 = pd.Timestamp("2017-06-10 12:00"), pd.Timestamp("2017-06-14 00:00")
    win = (pd.Timestamp("2017-06-13 02:30"), pd.Timestamp("2017-06-13 11:00"))      # Q4, published clock times

    fig = plt.figure(figsize=(W2, 4.35))
    gs = fig.add_gridspec(2, 2, width_ratios=[0.78, 2.0], height_ratios=[1, 1.75],
                          wspace=0.16, hspace=0.12, left=0.01, right=0.99, top=0.95, bottom=0.11)
    m = fig.add_subplot(gs[:, 0]); a = fig.add_subplot(gs[0, 1]); b = fig.add_subplot(gs[1, 1], sharex=a)

    # ---- (a) map ----
    bounds = (91.68, 20.72, 92.70, 23.20)
    basemap(m, adm, bounds)
    camps.plot(ax=m, color=INK, lw=0, zorder=3)
    m.scatter(f17.lon, f17.lat, s=3.2, color=SLIDE, lw=0.15, edgecolor="white", zorder=4)
    for nm, (la, lo) in RAIN_GAUGES.items():
        m.scatter(lo, la, s=13, marker="s", facecolor="white", edgecolor=RAIN, lw=0.9, zorder=5)
    for nm, (la, lo) in RIVER_GAUGES.items():
        m.scatter(lo + 0.035, la, s=15, marker="^", color=FLOOD, edgecolor="white", lw=0.4, zorder=5)
    lab = {"Rangamati": (92.30, 22.86), "Bandarban": (92.40, 21.98), "Chittagong": (91.86, 22.66),
           "Cox's Bazar": (92.05, 21.62), "Khagrachhari": (92.02, 23.10)}
    show = {"Chittagong": "Chattogram"}
    for k, (lo, la) in lab.items():
        m.text(lo, la, show.get(k, k), fontsize=6, color=INK2, ha="center", style="italic", zorder=6, path_effects=HALO)
    m.text(91.80, 21.25, "Bay of\nBengal", fontsize=6.0, color=INK, ha="center", style="italic", zorder=6)
    m.annotate("Rohingya\ncamps", xy=(92.15, 21.12), xytext=(91.80, 20.92), fontsize=6.0, color=INK, ha="center",
               zorder=6, path_effects=HALO, arrowprops=dict(arrowstyle="-", lw=0.5, color=INK, shrinkB=2))
    scalebar(m, 91.74, 20.80); north(m, 92.62, 22.98)
    hd = [Line2D([], [], ls="", marker="o", ms=3.2, mfc=SLIDE, mec="white", mew=0.2, label="failure, 13 Jun 2017 (n = 257)"),
          Line2D([], [], ls="", marker="s", ms=3.6, mfc="white", mec=RAIN, mew=0.9, label="rain gauge (BMD)"),
          Line2D([], [], ls="", marker="^", ms=4, mfc=FLOOD, mec="white", mew=0.3, label="river gauge (FFWC)"),
          Line2D([], [], ls="", marker="s", ms=4, mfc=INK, mec=INK, label="refugee camp")]
    m.legend(handles=hd, loc="upper left", bbox_to_anchor=(0.0, -0.005), frameon=False, fontsize=6.0,
             handletextpad=0.3, borderaxespad=0.2, labelspacing=0.35)
    letter(m, "a", x=0.0, y=1.01)
    # inset: where the region sits in Bangladesh
    ins = m.inset_axes([0.70, 0.015, 0.29, 0.20])
    adm.simplify(0.02).plot(ax=ins, color="#d9d7d0", lw=0)
    reg.simplify(0.02).plot(ax=ins, color=INK, lw=0)
    ins.set_xlim(88.0, 92.75); ins.set_ylim(20.6, 26.7); ins.set_aspect(1.08)
    ins.set_xticks([]); ins.set_yticks([]); ins.set_facecolor("white")
    for s in ins.spines.values():
        s.set_visible(True); s.set_color(INK); s.set_linewidth(0.5)

    # ---- (b) hourly intensity, gauge-corrected ----
    hits = {57.4: [], 200.0: []}; plabs = []
    for ax in (a, b):
        ax.axvspan(*win, color=SLIDE_T, lw=0, zorder=0)
        grid(ax)
    for lab_, col_raw, colr in prods:
        raw = d[col_raw].loc[t0 - pd.Timedelta(hours=24):t1]
        K = 343.0 / raw.rolling(24, min_periods=1).sum().max()                     # gauge anchor (A1)
        corr = raw * K
        a.step(corr.index, corr.values, where="post", color=colr, lw=0.9)
        r24 = corr.rolling(24, min_periods=1).sum(); r24raw = raw.rolling(24, min_periods=1).sum()
        b.plot(r24raw.index, r24raw.values, color=colr, lw=0.7, ls=(0, (2.5, 1.8)), alpha=0.55)
        b.plot(r24.index, r24.values, color=colr, lw=1.6, solid_capstyle="round")
        plabs.append(Line2D([], [], color=colr, lw=1.6, label=f"{lab_} (×{K:.2f} to gauge)"))
        for val in hits:
            h = r24[r24 >= val].index.min(); hits[val].append(h)
            b.plot([h], [val], marker="o", ms=4.6, color=colr, mec="white", mew=0.8, zorder=5)
    a.set_ylim(0, 40); a.set_yticks([0, 20, 40])
    a.set_ylabel("Hourly rain (mm)")
    a.tick_params(axis="x", labelbottom=False)
    a.text(win[0] + (win[1] - win[0]) / 2, 39, "failures", ha="center", va="top", fontsize=6.3, color=SLIDE,
           fontweight="bold")
    heading(a, "June 2017 storm at the Rangamati failure cluster, gauge-corrected")
    letter(a, "b", x=-0.075)

    # ---- (c) rolling 24-h total, thresholds and how much warning each would have given ----
    for val, lab_ in [(57.4, "empirical threshold 57.4 mm"), (200, "installed threshold 200 mm")]:
        b.axhline(val, color=INK, lw=0.6, ls=(0, (1, 1.6)), zorder=1)
        b.text(t0 + pd.Timedelta(hours=1), val + 6, lab_, fontsize=6.2, color=INK2, va="bottom")
        h0, h1 = min(hits[val]), max(hits[val])
        l0, l1 = [(win[0] - h).total_seconds() / 3600 for h in (h1, h0)]
        y = val + (26 if val < 100 else -26)
        b.annotate("", xy=(win[0], y), xytext=(h0, y),
                   arrowprops=dict(arrowstyle="-|>", lw=0.8, color=INK, mutation_scale=6, shrinkA=0, shrinkB=0))
        b.plot([h0, h0], [val, y], color=INK, lw=0.5)
        b.text(h0 + (win[0] - h0) / 2, y + (5 if val < 100 else -5),
               f"{math.floor(l0)}–{math.ceil(l1)} h lead", fontsize=6.5, fontweight="bold", color=INK,
               ha="center", va="bottom" if val < 100 else "top", path_effects=HALO)
    b.set_ylabel("Rolling 24-h rain (mm)"); b.set_ylim(0, 400)
    b.set_xlim(t0, t1)
    b.xaxis.set_major_locator(mdates.HourLocator(byhour=[0, 12]))
    b.xaxis.set_major_formatter(mdates.DateFormatter("%d Jun\n%H:%M"))
    b.set_xlabel("Bangladesh Standard Time (UTC+6)")
    b.legend(handles=plabs + [Line2D([], [], color=INK, lw=1.6, label="gauge-corrected"),
                      Line2D([], [], color=INK, lw=0.7, ls=(0, (2.5, 1.8)), label="uncorrected")],
             loc="upper left", frameon=False, handlelength=1.8)
    letter(b, "c", x=-0.075)
    save(fig, "fig1_june2017_hourly")
    return {v: [str(x) for x in h] for v, h in hits.items()}


# ======================================================================================
# Figure 2 - correcting the reanalysis, and what each threshold would cost
# ======================================================================================
def fig2():
    res = ROOT / "data" / "results"
    g = json.loads((res / "event2026.json").read_text())["gauge_check"]
    sk = json.loads((res / "skill.json").read_text())
    tq = pd.read_csv(res / "qm_transfer.csv")
    fig, (a, b) = plt.subplots(1, 2, figsize=(W2, 2.75), gridspec_kw={"width_ratios": [1, 1.45], "wspace": 0.28})
    fig.subplots_adjust(left=0.07, right=0.99, top=0.9, bottom=0.16)
    # ---- (a) gauge check ----
    era = np.array([r["era5land_mm"] for r in g["pairs"]]); gau = np.array([r["gauge_mm"] for r in g["pairs"]])
    xs = np.linspace(0, 130, 50)
    a.fill_between(xs, xs, 2.95 * xs, color=BAND, lw=0, zorder=0)
    a.plot(xs, xs, color=INK, lw=0.6, ls=(0, (1, 1.5)))
    a.plot(xs, 2.95 * xs, color=INK, lw=0.9)
    xq = tq.era5land_mm.clip(upper=130)
    a.plot(xq, np.interp(xq, tq.era5land_mm, tq.gauge_mm), color=RAIN, lw=1.1, ls=(0, (4, 1.6)))
    a.scatter(era, gau, s=20, color=SLIDE, edgecolor="white", lw=0.6, zorder=3)
    a.text(36, 2.95 * 36 + 4, "×2.95\n2017 anchor", fontsize=6.2, color=INK, ha="right", va="bottom")
    a.text(127, 236, "quantile\nmapping", fontsize=6.2, color=RAIN, ha="right", va="top")
    a.text(127, 132, "1:1", fontsize=6.2, color=INK, ha="right", va="bottom")
    a.text(4, 372, f"10 BMD gauge totals, 6–9 July 2026\nmedian ratio {g['median_ratio']:.2f}",
           fontsize=6.3, color=INK, va="top")
    a.set_xlim(0, 130); a.set_ylim(0, 380)
    a.set_xlabel("ERA5-Land 24-h total (mm)"); a.set_ylabel("Gauge 24-h total (mm)")
    grid(a, "both")
    heading(a, "Reanalysis sees a third of the gauge rain")
    letter(a, "a", x=-0.13)
    # ---- (b) detection against alarm EPISODES (R1 revision: reanalysis/a1_alarm_episodes.py) ----
    a1 = json.loads((REAN / "a1_alarm_episodes.json").read_text())
    pts = {("flat", "installed_24h_200"): (9, -13, "left"), ("qm", "installed_24h_200"): (-8, 4, "right"),
           ("flat", "empirical_24h_57.4"): (-8, 6, "right"), ("qm", "empirical_24h_57.4"): (-12, 12, "right"),
           ("flat", "community_96_24h_or_185_48h"): (7, -12, "left"), ("qm", "community_96_24h_or_185_48h"): (-9, 11, "right")}
    for mode, col, lab in [("qm", RAIN, "quantile-mapped"), ("flat", INK, f"flat factor {g['median_ratio']:.2f}")]:
        sw = a1["modes"][mode]["sweep_24h"]
        x = np.array([r["episodes_gap1"] for r in sw]); y = np.array([r["pod"] for r in sw])
        lo = np.array([r["pod_band90"][0] for r in sw]); hi_ = np.array([r["pod_band90"][1] for r in sw])
        b.fill_between(x, lo, hi_, color=col, alpha=0.10, lw=0, zorder=1)
        b.plot(x, y, color=col, lw=1.0, marker="o", ms=2.2, label=lab, zorder=2)
        for tn, mk in [("empirical_24h_57.4", "s"), ("installed_24h_200", "D"), ("community_96_24h_or_185_48h", "^")]:
            row = a1["modes"][mode][tn]
            ep = np.mean(list(row["episodes_per_season_gap1"].values())); pod = row["pod"]
            b.errorbar([ep], [pod], yerr=[[pod - row["wilson90"][0]], [row["wilson90"][1] - pod]], fmt="none",
                       ecolor=col, elinewidth=0.6, capsize=1.5, zorder=3)
            b.scatter([ep], [pod], s=34, marker=mk, facecolor="white", edgecolor=col, lw=1.2, zorder=4)
            dx, dy, ha = pts[(mode, tn)]
            b.annotate(f"{ep:.1f}, {100 * pod:.0f}%", (ep, pod), xytext=(dx, dy), textcoords="offset points",
                       fontsize=6.0, color=INK, ha=ha, va="center", path_effects=HALO)
    b.set_xscale("log"); b.set_xlim(0.08, 25); b.set_ylim(0, 1)
    b.set_xticks([0.1, 0.2, 0.5, 1, 2, 5, 10, 20]); b.set_xticklabels(["0.1", "0.2", "0.5", "1", "2", "5", "10", "20"])
    b.set_yticks([0, 0.25, 0.5, 0.75, 1]); b.set_yticklabels(["0", "25", "50", "75", "100"])
    b.scatter([], [], marker="s", facecolor="white", edgecolor=INK, label="empirical 57.4 mm")
    b.scatter([], [], marker="D", facecolor="white", edgecolor=INK, label="installed 200 mm")
    b.scatter([], [], marker="^", facecolor="white", edgecolor=INK, label="community 96 / 185 mm")
    b.legend(frameon=False, loc="upper left", handletextpad=0.4, fontsize=6.2)
    b.set_xlabel("Separate alarm episodes per May–October season (1979–2025 mean)")
    b.set_ylabel(f"Landslide district-days detected (%, n = {a1['n_events']})")
    grid(b, "both")
    heading(b, "Detection rises only with more alarm episodes")
    letter(b, "b", x=-0.09)
    save(fig, "fig2_skill")


# ======================================================================================
# Figure 3 - three events, four lanes
# ======================================================================================
EVENTS = [
    # (time, label). Vertical placement is computed by measuring the rendered text, so labels
    # are never hand-positioned and cannot silently collide when a label is edited.
    dict(name="June 2017", start="2017-06-08", end="2017-06-16",
         flood=[("2017-06-12 12:00", "Matamuhuri above\ndanger level", "right"),                   # F1
                ("2017-06-13 12:00", "Sangu peak\n+135 cm", "left")],                             # F1
         slide=[("2017-06-13 05:00", "257 dated failures;\n~150–170 deaths")],            # Q2, Y4
         warn=[], warn_none="no dedicated warning\nfor either hazard"),                     # F3, G1
    dict(name="August 2023", start="2023-08-02", end="2023-08-11",
         flood=[("2023-08-07 12:00", "Sangu +283 cm")],                                    # H1
         slide=[("2023-08-08 12:00", "10 deaths, flood\nand landslides")],                # R4
         warn=[("2023-08-07 07:00", "FFWC bulletin (24–48 h);\nBMD landslide alert"),     # H2, H3
               ("2023-08-10 12:00", "33,000\nsheltered")]),
    dict(name="July 2026", start="2026-07-03", end="2026-07-18",
         flood=[("2026-07-08 09:00", "Sangu +96 cm")],                                     # A6
         slide=[("2026-07-06 02:00", "8 killed,\ncamps"),                                 # I8
                ("2026-07-08 14:00", "5+ killed,\nCamp 5"),                               # L6
                ("2026-07-12 12:00", "Rangamati:\n126 incidents,\n1–3 deaths")],            # I7
         warn=[("2026-07-05 09:00", "forecast;\nresponse activated"),                     # I4
               ("2026-07-07 13:00", "Bulletin\n05/2026"),                                 # I2
               ("2026-07-12 12:00", "38,422\nsheltered")]),                               # I5
]

LANE_LEVELS = [0.68, 0.43, 0.19]   # text top, in axis fraction, per stacking level
DOT_Y, LAB_FS, PAD = 0.87, 6.2, 0.015


def _place_lane(fig, a, items, col, t0, t1):
    """Draw each mark with its label, stacking labels only as far down as they must go."""
    fig.canvas.draw()
    rend = fig.canvas.get_renderer()
    placed = []
    for it in items:
        t, lab = it[:2]
        x = pd.Timestamp(t)
        frac = (x - t0) / (t1 - t0)
        ha = it[2] if len(it) > 2 else ("left" if frac < 0.17 else ("right" if frac > 0.83 else "center"))
        probe = a.text(x, 0.5, lab, ha=ha, va="top", fontsize=LAB_FS, linespacing=1.12)
        w = probe.get_window_extent(renderer=rend).transformed(a.transAxes.inverted()).width
        probe.remove()
        x0, x1 = {"center": (frac - w / 2, frac + w / 2), "left": (frac, frac + w), "right": (frac - w, frac)}[ha]
        lvl = 0
        while any(l == lvl and not (x1 + PAD < q0 or x0 - PAD > q1) for l, q0, q1 in placed):
            lvl += 1
        lvl = min(lvl, len(LANE_LEVELS) - 1)
        placed.append((lvl, x0, x1))
        ty = LANE_LEVELS[lvl]
        a.plot([x, x], [DOT_Y - 0.08, ty + 0.04], color=col, lw=0.6, alpha=0.7, zorder=1)
        day_only = x.hour == 12 and x.minute == 0          # known only to the day, placed at midday (R1-4.3)
        a.plot([x], [DOT_Y], marker="o", ms=6, color="white" if day_only else col, mec=col if day_only else "white",
               mew=1.2 if day_only else 1.0, zorder=3)
        a.text(x, ty, lab, ha=ha, va="top", fontsize=LAB_FS, color=INK, linespacing=1.12, zorder=4,
               path_effects=HALO)


def fig3():
    fig, axes = plt.subplots(4, 3, figsize=(W2, 5.0), sharex="col",
                             gridspec_kw={"height_ratios": [1.35, 1.0, 1.5, 1.3], "hspace": 0.0, "wspace": 0.08})
    fig.subplots_adjust(left=0.115, right=0.99, top=0.93, bottom=0.08)
    lanes = [("Rain\n(mm per day)", RAIN), ("Flash flood", FLOOD), ("Landslides", SLIDE), ("Warning\nand action", WARN)]
    for c, ev in enumerate(EVENTS):
        t0, t1 = pd.Timestamp(ev["start"]), pd.Timestamp(ev["end"]) + pd.Timedelta(days=1)
        day = era5land_point(*BANDARBAN, ev["start"], ev["end"] + " 23:00").resample("D").sum()
        ax = axes[0, c]
        ax.bar(day.index + pd.Timedelta(hours=12), day.values, width=0.78, color=RAIN, linewidth=0)
        ax.set_ylim(0, 130); ax.set_yticks([0, 50, 100])
        ax.set_title(ev["name"], fontsize=8, fontweight="bold", color=INK, loc="left", pad=6)
        grid(ax); ax.tick_params(axis="x", length=0)
        if c:
            ax.set_yticklabels([]); ax.tick_params(axis="y", length=0)
        for r in range(4):
            axes[r, c].set_xlim(t0, t1)
        # after the first warning, every lane is shaded: what followed happened under warning
        first = min((pd.Timestamp(w[0]) for w in ev["warn"]), default=None)
        for r, key in [(1, "flood"), (2, "slide"), (3, "warn")]:
            a = axes[r, c]; col = lanes[r][1]
            a.set_ylim(0, 1); a.set_yticks([]); a.spines["left"].set_visible(False)
            a.spines["bottom"].set_color(GRID if r < 3 else INK)
            if r < 3:
                a.tick_params(axis="x", length=0)
            if first is not None:
                a.axvspan(first, t1, color="#fdf5e1", lw=0, zorder=0)
                a.axvline(first, color=WARN, lw=0.6, alpha=0.8, zorder=0)
            _place_lane(fig, a, ev[key], col, t0, t1)
            if key == "warn" and ev.get("warn_none"):
                a.add_patch(Rectangle((0.04, 0.2), 0.92, 0.66, transform=a.transAxes, facecolor="none",
                                      edgecolor=INK, lw=0.6, ls=(0, (2, 1.5))))
                a.text(0.5, 0.53, ev["warn_none"], transform=a.transAxes, ha="center", va="center",
                       fontsize=6.5, color=INK2, style="italic", linespacing=1.2)
        if first is not None:
            axes[3, c].text(first, 0.035, " warning issued →", fontsize=6.0, color="#9a6a00", ha="left",
                            va="bottom", transform=axes[3, c].get_xaxis_transform())
        axes[3, c].xaxis.set_major_locator(mdates.DayLocator(interval=2))
        axes[3, c].xaxis.set_major_formatter(mdates.DateFormatter("%d"))
    for r, (lab, col) in enumerate(lanes):
        axes[r, 0].set_ylabel(lab, fontsize=6.8, color=INK, rotation=0, ha="right", va="center", labelpad=8)
    for r in (1, 2, 3):
        axes[r, 0].text(-0.035, 0.87, "●", transform=axes[r, 0].transAxes, color=lanes[r][1], fontsize=7,
                        ha="right", va="center")
    fig.text(0.55, 0.025, "Day of month (rain: ERA5-Land at Bandarban, uncorrected)", ha="center", fontsize=6.8, color=INK2)
    save(fig, "fig3_three_events")


# ======================================================================================
# Figure 4 - Rangamati 2017 vs 2026, and where the 2026 deaths fell
# ======================================================================================
# The three settings whose landslide deaths can be separated from other causes; they sum to the
# 21 of Section 5.1. Rangamati's single 2026 death is shown apart: the source does not state its
# cause, so it is not an identifiable landslide death.
RESIDUAL = [("Rohingya camps", 13, None),            # L3: 8 on 6 Jul + >=5 Camp 5, 8 Jul
            ("Cox's Bazar\nhost community", 5, (21.47, 91.99)),   # I9 (district total; placed at the town)
            ("Chattogram", 3, (22.36, 91.83))]        # L3 (placed at the city)


def fig4():
    adm, camps, _ = layers()
    fig = plt.figure(figsize=(W2, 3.3))
    gs = fig.add_gridspec(1, 2, width_ratios=[1.12, 1.0], wspace=0.10, left=0.03, right=0.99, top=0.9, bottom=0.02)
    left = gs[0].subgridspec(2, 2, height_ratios=[0.26, 1], hspace=0.08, wspace=0.1)
    m = fig.add_subplot(gs[1]); m.set_anchor("W")

    # ---- (a) same gauge, comparable rain; district deaths as one dot each ----   [Q2, Y4, I7, A1, A6]
    # R1 revision: 2026 deaths 1 (BDRCS SitRep 3, 12 Jul) to 3 (MoDMR relief table, 15 Jul, in BDRCS SitRep 4);
    # 2017: 121 press count, 97 confirmed by WHO by 16 Jun. Hollow dots = deaths in the later count only.
    cols = [("June 2017", 343, 121, 0, "press count, 13–19 Jun; WHO confirmed 97 by 16 Jun"),
            ("July 2026", 287, 1, 2, "1 (BDRCS, 12 Jul) to 3 (MoDMR,\n15 Jul); cause not stated")]
    n = 11
    for j, (yr, rain, dead, extra, src) in enumerate(cols):
        r = fig.add_subplot(left[0, j]); u = fig.add_subplot(left[1, j])
        r.barh([0], [400], height=0.42, color=BAND, lw=0, zorder=0)
        r.barh([0], [rain], height=0.42, color=RAIN, lw=0)
        r.set_xlim(0, 400); r.set_ylim(-0.6, 1.2); r.axis("off")
        r.text(0, 0.55, yr, fontsize=8, fontweight="bold", color=INK, va="bottom")
        r.text(rain + 8, 0, f"{rain} mm", fontsize=6.5, color=INK, va="center")
        r.text(0, -0.5, "peak 24-h rain, Rangamati gauge", fontsize=6.0, color=INK2, va="top")
        k = np.arange(dead + extra); xx = k % n; yy = -(k // n)
        u.scatter(xx[:dead], yy[:dead], s=17, color=SLIDE, lw=0)
        if extra:
            u.scatter(xx[dead:], yy[dead:], s=17, facecolor="none", edgecolor=SLIDE, lw=0.8)
        u.set_xlim(-0.7, n - 0.3); u.set_ylim(-n - 0.6, 2.2); u.set_aspect("equal"); u.axis("off")
        lab = f"{dead}" if not extra else f"{dead}–{dead + extra}"
        u.text(-0.5, 1.0, lab, fontsize=13, fontweight="bold", color=SLIDE, va="bottom")
        u.text(-0.5 + (2.6 if dead > 9 or extra else 1.0), 1.15, "deaths in the district", fontsize=6.5, color=INK, va="bottom")
        u.text(-0.5 if dead > 9 else 3.2, -10.75 if dead > 9 else 0, src, fontsize=5.8, color=INK2,
               va="top" if dead > 9 else "center", zorder=5, path_effects=HALO)
        if j == 0:
            letter(r, "a", x=-0.02, y=1.0)
    # ---- (b) where the identifiable 2026 landslide deaths fell ----       [L3, I7, I9]
    bounds = (91.62, 20.85, 92.62, 22.95)
    basemap(m, adm, bounds)
    camps.plot(ax=m, color=INK, lw=0, zorder=3)
    cc = camps.geometry.union_all() if hasattr(camps.geometry, "union_all") else camps.geometry.unary_union
    clon, clat = cc.centroid.x, cc.centroid.y
    pts = [(lab, v, (clat, clon) if xy is None else xy) for lab, v, xy in RESIDUAL]
    scale = 30                                       # marker area per death, points^2
    for lab, v, (la, lo) in pts:
        m.scatter(lo, la, s=scale * v, color=SLIDE, alpha=0.8, edgecolor="white", lw=0.8, zorder=5)
        m.text(lo, la, str(v), ha="center", va="center", fontsize=7 if v > 4 else 6, fontweight="bold",
               color="white", zorder=6)
    m.text(clon - 0.12, clat, "Rohingya\ncamps", ha="right", va="center", fontsize=6.3, color=INK,
           zorder=6, path_effects=HALO)
    m.text(91.99 - 0.09, 21.47 + 0.02, "Cox's Bazar\nhost community", ha="right", va="center", fontsize=6.3,
           color=INK, zorder=6, path_effects=HALO)
    m.text(91.83, 22.36 + 0.08, "Chattogram", ha="center", va="bottom", fontsize=6.3, color=INK,
           zorder=6, path_effects=HALO)
    # Rangamati: many incidents, one death of unstated cause -> hollow, not counted     [I7]
    m.scatter(RANGAMATI[1], RANGAMATI[0], s=scale, facecolor="white", edgecolor=SLIDE, lw=1.0, zorder=5)
    m.text(RANGAMATI[1] + 0.06, RANGAMATI[0] + 0.02, "Rangamati\n126 incidents,\n1–3 deaths,\ncause not stated",
           ha="left", va="center", fontsize=6.0, color=INK, zorder=6, path_effects=HALO)
    scalebar(m, 92.32, 20.93)
    heading(m, "Identifiable landslide deaths, July 2026: 13 of ≥21 in the camps")
    letter(m, "b", x=-0.02, y=1.0)
    save(fig, "fig4_rangamati")


# ======================================================================================
# Figure 5 - annual maxima 1950-2025
# ======================================================================================
def fig5():
    """Annual maximum rolling 24-h ERA5-Land rainfall, 1950-2025, from data/scripts/climatology.py.
    Uncorrected values, so only ranks and relative changes are interpreted. Registers W2-W6."""
    from climatology import mann_kendall
    am = pd.read_csv(ROOT / "data" / "results" / "climatology_annual_maxima.csv")
    am = am[am.window == "24h"]
    fig, axes = plt.subplots(1, 2, figsize=(W2, 2.55), sharey=True)
    fig.subplots_adjust(wspace=0.06, top=0.88, bottom=0.15, left=0.075, right=0.99)
    for a, (pt, lab) in zip(axes, [("Rangamati", "a"), ("Bandarban", "b")]):
        s = am[am.point == pt].set_index("year").annual_max_mm
        full, part = s[s.index <= 2025], s[s.index > 2025]
        a.axvspan(1949.5, 1978.5, color=BAND, lw=0, zorder=0)
        a.text(1964, 10, "before satellite data\nentered the reanalysis", ha="center", va="bottom",
               fontsize=6.0, color=INK2, linespacing=1.15, zorder=6)
        a.vlines(full.index, 0, full.values, color=RAIN, lw=0.5, alpha=0.35, zorder=2)
        a.scatter(full.index, full.values, s=8, color=RAIN, lw=0, zorder=3)
        for lo, hi in [(1950, 1978), (1979, 2025)]:
            md = full.loc[lo:hi].median()
            a.plot([lo, hi], [md, md], color=INK, lw=1.3, solid_capstyle="butt", zorder=4)
            a.text(lo + 0.5, md + 9, f"median {md:.0f} mm", fontsize=6, color=INK,
                   ha="left", va="bottom", zorder=6, path_effects=HALO)
        x = full.loc[1979:]; mk = mann_kendall(x.values)
        yrs = np.array(x.index); bslope = mk["sen_slope_per_year"]
        c0 = np.median(x.values - bslope * (yrs - yrs[0]))
        a.plot(yrs, c0 + bslope * (yrs - yrs[0]), color=SLIDE, lw=1.1, zorder=4)
        a5 = json.loads((REAN / "a5_climate_r1.json").read_text())["points"][pt]
        pw = a5["power_47y"]["power_by_trend_pct_per_decade"]; mdt = a5["power_47y"]["min_detectable_trend_80pct_power"]
        trend = 1000 * bslope / x.median()
        tx = np.array(sorted(int(k) for k in pw))
        # power at the observed Sen slope of the trend analysis (a5), rounded half up as in Supplementary Table 7
        pw_here = float(np.interp(a5["era5land_am24_1979_2025"]["sen_pct_median_per_decade"], tx, [pw[str(k)] for k in tx]))
        a.text(1981, 385, f"1979–2025: {trend:+.0f}% per decade, p = {mk['p']:.2f}\n"
               f"power to detect it {int(100 * pw_here + 0.5 + 1e-9)}%; 80% power needs ≥{mdt}%",
               fontsize=6.0, color=SLIDE, ha="left", va="top", zorder=6, path_effects=HALO, linespacing=1.2)
        for yr in (2017, 2023):
            a.scatter([yr], [s[yr]], s=30, facecolor="none", edgecolor=INK, lw=0.9, zorder=5)
            a.annotate(str(yr), (yr, s[yr]), xytext=(-14, 16 if yr == 2017 else -14), textcoords="offset points",
                       ha="center", va="center", fontsize=6, color=INK, zorder=6, path_effects=HALO,
                       arrowprops=dict(arrowstyle="-", color=INK, lw=0.5, shrinkA=0, shrinkB=3))
        if len(part):
            a.scatter(part.index, part.values, s=30, facecolor="none", edgecolor=INK, lw=0.9, ls=(0, (1, 1)), zorder=5)
        heading(a, pt)
        letter(a, lab, x=-0.02 if lab == "b" else -0.1)
        a.set_xlim(1948, 2029); a.set_ylim(0, 400); a.set_yticks([0, 100, 200, 300, 400])
        a.set_xlabel("Year")
        grid(a)
    axes[0].set_ylabel("Annual maximum 24-h rain (mm)")
    save(fig, "fig5_climatology")


# ======================================================================================
# Figure 6 - slope model: timing in 2017, and the 2026 storm on the same slopes
# ======================================================================================
MRES = ROOT / "modelling" / "results"


def fig6():
    d = pd.read_csv(MRES / "ensemble_2017.csv")
    adm_ = d[d.share_hill_fs_lt1_prestorm < 0.05]
    adm_ = adm_[adm_.share_fail_cells_fs_lt1_final > adm_.share_fail_fs_lt1_prestorm]   # as analyse_ensemble.py
    t = pd.to_datetime(adm_.median_first_fs_lt1).dropna()
    r = pd.read_csv(MRES / "replay2026_2017.csv")
    fit = r[r.share_fail_triggered_in_window > 0]
    x, y = 100 * fit.share_hill_cells_fs_lt1_final, 100 * fit.r26_share_hill_cells_fs_lt1_final
    n_up = int((y > x).sum())
    assert (len(t), len(fit), n_up) == (442, 97, 67), (len(t), len(fit), n_up)       # 06b_models.tex

    fig, (a, b) = plt.subplots(1, 2, figsize=(W2, 2.7), gridspec_kw={"width_ratios": [1.45, 1], "wspace": 0.3})
    fig.subplots_adjust(left=0.07, right=0.985, top=0.88, bottom=0.2)
    w0, w1 = pd.Timestamp("2017-06-13 02:30"), pd.Timestamp("2017-06-13 11:00")
    bins = pd.date_range("2017-06-11 12:00", "2017-06-13 18:00", freq="3h")
    cnt, _ = np.histogram(t, bins=bins)
    inwin = [(lo >= w0 - pd.Timedelta(hours=3)) and (lo < w1) for lo in bins[:-1]]
    a.axvspan(w0, w1, color=SLIDE_T, lw=0, zorder=0)
    a.bar(bins[:-1], cnt, width=pd.Timedelta(hours=3) * 0.86, align="edge",
          color=[SLIDE if i else INK for i in inwin], lw=0, zorder=2)
    a.text(w0 + (w1 - w0) / 2, 0.98, "observed\nfailures", transform=a.get_xaxis_transform(), ha="center",
           va="top", fontsize=6.3, color=SLIDE, fontweight="bold")
    med = t.median(); lead = (w0 - med).total_seconds() / 3600
    assert abs(lead - 23.5) < 0.01, lead                                              # 06b_models.tex
    a.axvline(med, color=INK, lw=0.8, ls=(0, (3, 1.5)), zorder=3)
    a.text(med + pd.Timedelta(hours=1.5), 0.97, f"median of {len(t)} runs,\n{lead:.1f} h before the\nfirst reported failure",
           transform=a.get_xaxis_transform(), fontsize=6.3, color=INK, va="top", path_effects=HALO, zorder=4)
    a.set_xlim(bins[0], bins[-1]); a.set_ylabel("TRIGRS runs")
    a.xaxis.set_major_locator(mdates.HourLocator(byhour=[0, 12]))
    a.xaxis.set_major_formatter(mdates.DateFormatter("%d Jun\n%H:%M"))
    grid(a)
    heading(a, "Modelled first failure, June 2017 (BST)")
    letter(a, "a", x=-0.08)

    # (b) R1 revision: PEAK unstable share during each storm, every admissible set, anchored forcing
    #     (reanalysis/a4_trigrs_ensemble.py; the submitted end-of-output metric was biased against 2026)
    a4 = pd.read_csv(REAN / "a4_trigrs_runs.csv")
    a4 = a4[a4.forcing == "anchor"].drop_duplicates(["i", "product", "year"], keep="last")
    pv = a4.pivot_table(index=["i", "product"], columns="year", values=["hill_max", "hill_prestorm", "fail_all_in_window"], aggfunc="first")
    ok = (pv[("hill_prestorm", 2017)] < 0.05) & (pv[("hill_prestorm", 2026)] < 0.05)
    pv = pv[ok]
    X, Y = 100 * pv[("hill_max", 2017)], 100 * pv[("hill_max", 2026)]
    tfit = pv[("fail_all_in_window", 2017)] > 0
    up_all, dn_all = int(((Y - X) > 0.5).sum()), int(((X - Y) > 0.5).sum())
    up_fit, dn_fit = int(((Y - X)[tfit] > 0.5).sum()), int(((X - Y)[tfit] > 0.5).sum())
    assert (int(ok.sum()), int(tfit.sum()), up_all, dn_all, up_fit, dn_fit) == (675, 97, 89, 78, 51, 11), \
        (int(ok.sum()), int(tfit.sum()), up_all, dn_all, up_fit, dn_fit)                    # FINDINGS.md A4
    hi = 45.0
    b.fill_between([0, hi], [0, hi], [hi, hi], color=SLIDE_T, lw=0, zorder=0)
    b.plot([0, hi], [0, hi], color=INK2, lw=0.6, ls=(0, (3, 2)))
    b.scatter(X[~tfit], Y[~tfit], s=6, facecolor="none", edgecolor=INK, lw=0.4, label=f"other admissible runs ({int((~tfit).sum())})", zorder=2)
    prod = pv.index.get_level_values(1)
    for pr, col, mk, lab in (("era5land", RAIN, "o", "fit 2017 timing, ERA5-Land"), ("imerg", WARN, "D", "fit 2017 timing, IMERG")):
        mm = tfit & (prod == pr)
        b.scatter(X[mm], Y[mm], s=11 if mk == "o" else 9, marker=mk, color=col, alpha=0.9, edgecolor="white",
                  lw=0.3, label=lab, zorder=3)
    b.text(0.04 * hi, 0.95 * hi, f"higher peak in 2026\nall: {up_all} of {len(X)}\nfit: {up_fit} of {int(tfit.sum())}",
           fontsize=6.2, color=SLIDE, fontweight="bold", va="top")
    b.text(0.97 * hi, 0.30 * hi, f"lower in 2026\nall: {dn_all}; fit: {dn_fit}", fontsize=6.2, color=INK2, ha="right")
    b.set_xlim(0, hi); b.set_ylim(0, hi); b.set_aspect("equal")
    b.set_xlabel("Peak unstable hillslope, 2017 (%)"); b.set_ylabel("Peak unstable hillslope, 2026 (%)")
    b.legend(frameon=True, facecolor="white", edgecolor="none", framealpha=0.92, loc="lower right", bbox_to_anchor=(1.02, 0.0), handletextpad=0.2, fontsize=5.8, borderpad=0.3).set_zorder(6)
    heading(b, "Same parameter sets, 2026 rain")
    letter(b, "b", x=-0.2)
    save(fig, "fig6_models")


# ======================================================================================
# Supplementary Figure 1 - the Sangu at Bandarban town: flood model and GloFAS
# ======================================================================================
FLOOD_EV = {"2017": ("June 2017", "2017-06-10", "2017-06-17", "2017-06-13"),
            "2023": ("August 2023", "2023-08-01", "2023-08-13", "2023-08-07"),
            "2026": ("July 2026", "2026-07-03", "2026-07-12", "2026-07-08")}


def figS1():
    """LISFLOOD-FP depth at the town cell (reference run, range of the eight sensitivity runs) above
    GloFAS v5.0 daily discharge, each on its own axis. Registers M10, M11."""
    g = pd.read_csv(MRES / "glofas_sangu.csv", index_col=0, parse_dates=True).q_m3s
    fig, axs = plt.subplots(2, 3, figsize=(W2, 3.4), sharex="col", sharey="row",
                            gridspec_kw={"height_ratios": [1.5, 1], "hspace": 0.12, "wspace": 0.08})
    fig.subplots_adjust(left=0.08, right=0.99, top=0.9, bottom=0.12)
    for c, (ev, (name, a0, a1, obs)) in enumerate(FLOOD_EV.items()):
        top, bot = axs[0, c], axs[1, c]
        ref = pd.read_csv(MRES / "lisflood" / f"{ev}_fr1" / "town_depth.csv", index_col=0, parse_dates=True).depth_m
        sens = [pd.read_csv(f, index_col=0, parse_dates=True).depth_m
                for f in sorted((MRES / "lisflood").glob(f"{ev}_s_*/town_depth.csv"))]
        o = pd.Timestamp(obs)
        for ax in (top, bot):
            ax.axvspan(o, o + pd.Timedelta(days=1), color="#d6f1e6", lw=0, zorder=0)
            grid(ax)
        if sens:
            env = pd.concat([s.reindex(ref.index, method="nearest", tolerance=pd.Timedelta("10min")) for s in sens], axis=1)
            top.fill_between(ref.index, env.min(1), env.max(1), color=FLOOD, alpha=0.25, lw=0)
        top.plot(ref.index, ref.values, color=FLOOD, lw=1.2)
        gg = g.loc[a0:a1]
        bot.step(gg.index + pd.Timedelta(hours=6), gg.values, where="post", color=RAIN, lw=1.0)
        top.set_title(name, fontsize=8, fontweight="bold", loc="left", color=INK, pad=4)
        top.text(o + pd.Timedelta(hours=12), 16.3, "recorded\npeak day", ha="center", va="top", fontsize=6.0,
                 color="#0f7a53")
        bot.set_xlim(pd.Timestamp(a0), pd.Timestamp(a1))
        bot.xaxis.set_major_locator(mdates.DayLocator(interval=2 if ev != "2023" else 3))
        bot.xaxis.set_major_formatter(mdates.DateFormatter("%d"))
        letter(top, "abc"[c], x=-0.04 if c else -0.16)
    axs[0, 0].set_ylim(0, 17); axs[0, 0].set_ylabel("Modelled depth\nat town (m)")
    axs[1, 0].set_ylim(0, 900); axs[1, 0].set_ylabel("GloFAS discharge\n(m$^3$ s$^{-1}$)")
    axs[0, 0].legend(handles=[Line2D([], [], color=FLOOD, lw=1.2, label="reference run"),
                              plt.Rectangle((0, 0), 1, 1, color=FLOOD, alpha=0.25, lw=0, label="eight sensitivity runs")],
                     loc="lower right", frameon=False, fontsize=6.0, handlelength=1.4)
    fig.text(0.54, 0.02, "Day of month (BST; GloFAS days 06:00 to 06:00)", ha="center", fontsize=6.8, color=INK2)
    save(fig, "figS1_flood")


# ======================================================================================
# Figure 7 - the study on its terrain: data, three events and the main results in one view
# ======================================================================================
def _terrain3d(ax, adm, bounds, step=2, res=0.0022, zbox=None, zoom=1.6, fade=0.68):
    """Oblique grey shaded-relief surface of the hills, sea in pale blue, terrain outside Bangladesh faded.
    Returns a function giving surface height at lon/lat for draping overlays."""
    from matplotlib.colors import LinearSegmentedColormap, to_rgb
    from matplotlib.path import Path as MPath
    from scipy.ndimage import gaussian_filter
    hs, elev, ext = hillshade(bounds, res=res)
    hs, elev = hs[::step, ::step], elev[::step, ::step]
    ny, nx = elev.shape
    lon = np.linspace(ext[0], ext[1], nx); lat = np.linspace(ext[3], ext[2], ny)
    LON, LAT = np.meshgrid(lon, lat)
    z = np.nan_to_num(elev, nan=0.0); z[z < 0] = 0
    z = np.minimum(z, 1400)                         # the Chin Hills would otherwise tower over the frame
    z = gaussian_filter(z, 1.0)                       # 90 m needles read as noise at this scale
    bd = adm.union_all() if hasattr(adm, "union_all") else adm.unary_union
    inside = np.zeros(z.shape, bool); pts = np.c_[LON.ravel(), LAT.ravel()]
    for p in (bd.geoms if hasattr(bd, "geoms") else [bd]):
        inside |= MPath(np.asarray(p.exterior.coords)).contains_points(pts).reshape(z.shape)
    shade = LinearSegmentedColormap.from_list("hs", ["#7f7c75", "#c9c6bf", "#fbfaf7"])   # the grey of the Fig. 1 map
    rgb = shade(np.clip((hs - 0.45) / 0.5, 0, 1))[..., :3]
    sea = z <= 0.5
    rgb[sea] = to_rgb(SEA)
    out = ~inside & ~sea
    rgb[out] = rgb[out] * (1 - fade) + fade
    surf = ax.plot_surface(LON, LAT, z, facecolors=rgb, rstride=1, cstride=1, linewidth=0, antialiased=False,
                           shade=False, rasterized=True, zorder=1)
    surf.set_clip_on(False)        # a 3-D axes is kept square; let the terrain run to the page edges
    kmx = (bounds[2] - bounds[0]) * 111.32 * math.cos(math.radians((bounds[1] + bounds[3]) / 2))
    kmy = (bounds[3] - bounds[1]) * 111.32
    ax.set_box_aspect((kmx, kmy, zbox if zbox else 15 * kmx / 105), zoom=zoom)
    ax.set_xlim(bounds[0], bounds[2]); ax.set_ylim(bounds[1], bounds[3]); ax.set_zlim(0, 1500)
    ax.set_axis_off()

    def zat(lo, la):
        lo, la = np.asarray(lo), np.asarray(la)
        ix = np.clip(((lo - ext[0]) / (ext[1] - ext[0]) * (nx - 1)).round().astype(int), 0, nx - 1)
        iy = np.clip(((ext[3] - la) / (ext[3] - ext[2]) * (ny - 1)).round().astype(int), 0, ny - 1)
        return z[iy, ix]
    return zat


def _slot(fig, rect, title):
    """A graph slot in figure coordinates, drawn straight on the map: a plain title and no panel.
    Returns the inner plotting rectangle."""
    x, y, w, h = rect
    fig.text(x + 0.004, y + h, title, fontsize=7.3, fontweight="bold", color=INK, va="top", zorder=6,
             path_effects=HALO)
    return [x + 0.046, y + 0.028, w - 0.052, h - 0.056]


def fig7():
    from matplotlib.patches import FancyBboxPatch
    from mpl_toolkits.mplot3d import proj3d
    adm, camps, f17 = layers()
    import os
    bounds = (91.68, 20.72, 92.70, 23.20)                 # the study region, for overlays
    dem_b = (90.90, 19.60, 93.75, 24.80)                  # terrain drawn well past the page edges
    fig = plt.figure(figsize=(W2, 9.0))
    fig.patch.set_facecolor(SEA)
    ax = fig.add_axes([0, 0, 1, 1], projection="3d", computed_zorder=False)
    ax.patch.set_alpha(0)
    zat = _terrain3d(ax, adm, dem_b, step=int(os.environ.get("F7_STEP", 1)), res=0.0035, zoom=float(os.environ.get("F7_ZOOM", 3.9)), fade=0.62)
    ax.view_init(elev=float(os.environ.get("F7_ELEV", 40)), azim=float(os.environ.get("F7_AZIM", -100)))
    # centre the camera on the study region rather than on the whole terrain
    cx, cy = float(os.environ.get("F7_CX", 92.12)), float(os.environ.get("F7_CY", 21.80))
    hx, hy = (dem_b[2] - dem_b[0]) / 2, (dem_b[3] - dem_b[1]) / 2
    ax.set_xlim(cx - hx, cx + hx); ax.set_ylim(cy - hy, cy + hy)

    # ---- overlays on the terrain ----
    # district lines as in Fig. 1: grey on a white casing, the national border darker
    import shapely
    near = adm.clip(shapely.box(*dem_b))
    bd = adm.union_all() if hasattr(adm, "union_all") else adm.unary_union

    def drape(geoms, **kw):
        for geom in geoms:
            for ln in (geom.geoms if hasattr(geom, "geoms") else [geom]):
                xy = np.asarray(ln.coords)[:, :2]
                ax.plot(xy[:, 0], xy[:, 1], zat(xy[:, 0], xy[:, 1]) + 25, **kw)
    drape(near.boundary.geometry, color="white", lw=0.9, zorder=3)
    drape(near.boundary.geometry, color="#7d7a73", lw=0.35, zorder=3.1)
    drape([bd.boundary.intersection(shapely.box(*dem_b))], color=INK2, lw=0.6, zorder=3.2)
    for geom in camps.geometry:
        for p in (geom.geoms if hasattr(geom, "geoms") else [geom]):
            xy = np.asarray(p.exterior.coords)[:, :2]
            ax.plot(xy[:, 0], xy[:, 1], zat(xy[:, 0], xy[:, 1]) + 30, color=INK, lw=0.8, zorder=4)
    ax.scatter(f17.lon, f17.lat, zat(f17.lon, f17.lat) + 40, s=3.5, c=SLIDE, depthshade=False, lw=0, zorder=5)
    for nm, (la, lo) in RAIN_GAUGES.items():
        ax.scatter([lo], [la], [zat(lo, la) + 60], s=14, marker="s", facecolor="white", edgecolor=RAIN, lw=0.9,
                   depthshade=False, zorder=6)
    for nm, (la, lo) in RIVER_GAUGES.items():
        ax.scatter([lo + 0.035], [la], [zat(lo + 0.035, la) + 60], s=16, marker="^", color=FLOOD, edgecolor="white",
                   lw=0.4, depthshade=False, zorder=6)
    for nm, (lo, la) in {"Khagrachhari": (92.0, 22.95), "Rangamati": (92.33, 22.80), "Bandarban": (92.40, 21.95),
                         "Chattogram": (91.92, 22.36), "Cox's Bazar": (92.08, 21.55)}.items():
        ax.text(lo, la, zat(lo, la) + 300, nm, fontsize=6.2, style="italic", color=INK2, ha="center", zorder=7,
                path_effects=HALO)
    ax.text(91.80, 21.25, 0, "Bay of Bengal", fontsize=6.2, style="italic", color=INK, ha="center", zorder=7)
    ax.text(92.80, 22.00, zat(92.80, 22.00) + 250, "MYANMAR", fontsize=6.0, color=INK, ha="center", zorder=7)

    for art in ax.collections + ax.lines + ax.texts:     # the 3-D axes is square; overlays run to the page edge
        art.set_clip_on(False)
    fig.canvas.draw()

    def at(lo, la, dz=60):
        x2, y2, _ = proj3d.proj_transform(lo, la, float(zat(lo, la)) + dz, ax.get_proj())
        return fig.transFigure.inverted().transform(ax.transData.transform((x2, y2)))

    def leader(card_rect, side, lo, la):
        x, y, w, h = card_rect
        sx = x + w if side == "left" else x - 0.014
        sy = y + h * 0.55
        if side == "top":                           # from above the slot title
            sx, sy = x + w * 0.5, y + h + 0.004
        p = at(lo, la)
        fig.add_artist(Line2D([sx, p[0]], [sy, p[1]], transform=fig.transFigure, color=INK2, lw=0.6,
                              zorder=8))
        fig.add_artist(Line2D([p[0]], [p[1]], transform=fig.transFigure, marker="o", ms=3.2, mfc="white",
                              mec=INK, mew=0.7, zorder=9))

    def mini(rect):
        a = fig.add_axes(rect, zorder=5)            # above the card panel, which is a figure artist
        a.patch.set_alpha(0)
        a.tick_params(labelsize=6.0, length=2.0, width=0.4, pad=1)
        for s_ in a.spines.values():               # borderless: ticks and labels only
            s_.set_visible(False)
        for t in a.get_xticklabels() + a.get_yticklabels():
            t.set_path_effects(HALO)
        for t in (a.xaxis.label, a.yaxis.label, a.title):
            t.set_path_effects(HALO)
        return a

    XL, XR, cw = 0.012, 0.692, 0.296               # both graph groups sit at the bottom of the page

    # ---- L1: the June 2017 storm and the two thresholds at Rangamati ----   [A1, D1, Q4]
    r = (XL, 0.412, cw, 0.188); a = mini(_slot(fig, r, "June 2017 storm, Rangamati"))
    d = pd.read_csv(ROOT / "data" / "results" / "june2017_hourly_rangamati.csv", index_col=0, parse_dates=True)
    t0, t1 = pd.Timestamp("2017-06-11 12:00"), pd.Timestamp("2017-06-14 00:00")
    win = (pd.Timestamp("2017-06-13 02:30"), pd.Timestamp("2017-06-13 11:00"))
    a.axvspan(*win, color=SLIDE_T, lw=0)
    hits = {57.4: [], 200.0: []}
    for col_raw, colr in (("era5land_raw", RAIN), ("imerg_raw", SLIDE)):
        raw = d[col_raw].loc[t0 - pd.Timedelta(hours=24):t1]
        r24 = (raw * 343.0 / raw.rolling(24, min_periods=1).sum().max()).rolling(24, min_periods=1).sum()
        a.plot(r24.index, r24.values, color=colr, lw=1.0)
        for v in hits:
            hits[v].append(r24[r24 >= v].index.min())
    for v, yy in ((57.4, 57.4), (200, 200)):
        a.axhline(v, color=INK2, lw=0.4, ls=(0, (1, 1.4)))
        h0, h1 = min(hits[v]), max(hits[v])
        l0, l1 = [(win[0] - h).total_seconds() / 3600 for h in (h1, h0)]
        a.annotate("", xy=(win[0], yy + 22), xytext=(h0, yy + 22),
                   arrowprops=dict(arrowstyle="-|>", lw=0.6, color=INK, mutation_scale=4, shrinkA=0, shrinkB=0))
        a2s = json.loads((REAN / "a2_leadtime_sensitivity.json").read_text())["summary"]
        rng_ = [min(a2s[pl]["emp24_lead_h_range_gauge_variants" if v == 57.4 else "inst24_lead_h_range_gauge_variants"][0] for pl in a2s),
                max(a2s[pl]["emp24_lead_h_range_gauge_variants" if v == 57.4 else "inst24_lead_h_range_gauge_variants"][1] for pl in a2s)]
        lab_ = f"≥{math.floor(rng_[0])} h" if v == 57.4 else f"{rng_[0]:+.1f} to {rng_[1]:+.1f} h".replace("-", "\u2212")
        a.text(h0 - pd.Timedelta(hours=1), yy + 22, lab_, fontsize=6.3,
               fontweight="bold", ha="right", va="center", color=INK)
    a.set_xlim(t0, t1); a.set_ylim(0, 380); a.set_yticks([0, 200])
    a.xaxis.set_major_locator(mdates.DayLocator()); a.xaxis.set_major_formatter(mdates.DateFormatter("%d Jun"))
    a.set_ylabel("24-h rain (mm)", fontsize=6.1, labelpad=1)
    a.text(win[1], 360, "failures ", fontsize=6.0, color=SLIDE, ha="right", va="top", fontweight="bold")
    leader(r, "left", *RANGAMATI[::-1])

    # ---- L2: Rangamati deaths, one dot each, under comparable gauge rain ----   [A1, A6, Y4, I7]
    r = (XL, 0.012, cw, 0.168); a = mini(_slot(fig, r, "Rangamati district deaths"))
    for j, (lab, rain, n, ex) in enumerate([("June 2017", 343, 121, 0), ("July 2026", 287, 1, 2)]):   # 2026: 1 (BDRCS) to 3 (MoDMR)
        x0 = j * 14.5
        k_ = np.arange(n + ex); xx = x0 + k_ % 11; yy = -(k_ // 11)
        a.scatter(xx[:n], yy[:n], s=2.6, color=SLIDE, lw=0)
        if ex:
            a.scatter(xx[n:], yy[n:], s=2.6, facecolor="none", edgecolor=SLIDE, lw=0.4)
        a.text(x0, 6.2, f"{lab}\n{rain} mm in 24 h", fontsize=6.1, color=INK2, va="bottom")
        a.text(x0, 1.0, f"{n}" if not ex else f"{n}–{n + ex}", fontsize=9, fontweight="bold", color=SLIDE, va="bottom")
        a.text(x0 + (4.9 if n > 9 or ex else 1.9), 1.3, "deaths", fontsize=6.1, color=INK2, va="bottom")
    a.set_xlim(-1, 27); a.set_ylim(-11, 10.5); a.set_aspect("equal"); a.axis("off")
    leader(r, "left", 92.20, 22.64)

    # ---- L3: identifiable landslide deaths of July 2026 by setting ----   [L3, I9]
    r = (0.5 - cw / 2, 0.012, cw, 0.120); a = mini(_slot(fig, r, "July 2026 landslide deaths"))
    left = 0
    for lab, v, shade in (("camps", 13, SLIDE), ("host", 5, "#f3a27f"), ("Ctg", 3, "#f8c8b2")):
        a.barh([0], [v], left=left, height=0.55, color=shade, edgecolor="white", lw=0.8)
        a.text(left + v / 2, 0, f"{v}", fontsize=6.9, fontweight="bold", color=INK if shade != SLIDE else "white",
               ha="center", va="center")
        a.text(left + v / 2, -0.52, lab, fontsize=6.1, color=INK2, ha="center", va="top")
        left += v
    a.text(0, 0.5, "13 of ≥21 identifiable, in camps", fontsize=6.1, color=INK, va="bottom")
    a.set_xlim(0, 21); a.set_ylim(-1.2, 1.25); a.axis("off")
    cc = camps.geometry.union_all() if hasattr(camps.geometry, "union_all") else camps.geometry.unary_union
    leader(r, "top", cc.centroid.x, cc.centroid.y)

    # ---- R1: slope model, timing and the 2026 replay ----   [M6, M8]
    r = (XL, 0.202, cw, 0.188); rr = _slot(fig, r, "Rangamati slope model")
    a = mini([rr[0] - 0.012, rr[1], rr[2] * 0.52, rr[3]]); b2 = mini([rr[0] + rr[2] * 0.62, rr[1], rr[2] * 0.40, rr[3]])
    dd = pd.read_csv(MRES / "ensemble_2017.csv")
    adm_ = dd[dd.share_hill_fs_lt1_prestorm < 0.05]
    adm_ = adm_[adm_.share_fail_cells_fs_lt1_final > adm_.share_fail_fs_lt1_prestorm]
    tt = pd.to_datetime(adm_.median_first_fs_lt1).dropna()
    bins = pd.date_range("2017-06-11 12:00", "2017-06-13 18:00", freq="3h")
    cnt, _ = np.histogram(tt, bins=bins)
    a.axvspan(*win, color=SLIDE_T, lw=0)
    a.bar(bins[:-1], cnt, width=pd.Timedelta(hours=3) * 0.85, align="edge", color=INK, lw=0)
    a.axvline(tt.median(), color=INK, lw=0.6, ls=(0, (2, 1)))
    a.text(tt.median() + pd.Timedelta(hours=2), cnt.max() * 0.95, "median\n23.5 h early", fontsize=6.0, va="top")
    a.set_xlim(bins[0], bins[-1]); a.set_yticks([])
    a.xaxis.set_major_locator(mdates.DayLocator()); a.xaxis.set_major_formatter(mdates.DateFormatter("%d Jun"))
    a.set_title("first failure, 2017", fontsize=6.1, pad=1.5, color=INK2)
    a4 = pd.read_csv(REAN / "a4_trigrs_runs.csv")
    a4 = a4[a4.forcing == "anchor"].drop_duplicates(["i", "product", "year"], keep="last")
    pv = a4.pivot_table(index=["i", "product"], columns="year", values=["hill_max", "hill_prestorm", "fail_all_in_window"], aggfunc="first")
    pv = pv[(pv[("hill_prestorm", 2017)] < 0.05) & (pv[("hill_prestorm", 2026)] < 0.05)]
    fitm = pv[("fail_all_in_window", 2017)] > 0
    x, y = 100 * pv[("hill_max", 2017)], 100 * pv[("hill_max", 2026)]
    hi = 45.0
    b2.fill_between([0, hi], [0, hi], [hi, hi], color=SLIDE_T, lw=0)
    b2.plot([0, hi], [0, hi], color=INK2, lw=0.4, ls=(0, (2, 1)))
    b2.scatter(x[~fitm], y[~fitm], s=2.0, facecolor="none", edgecolor=INK, lw=0.3)
    b2.scatter(x[fitm], y[fitm], s=2.2, color=FLOOD, lw=0)
    b2.set_xlim(0, hi); b2.set_ylim(0, hi); b2.set_xticks([0, 40]); b2.set_yticks([0, 40])
    b2.set_title("peak, 2026 vs 2017 (%)", fontsize=6.1, pad=1.5, color=INK2)
    up_, dn_ = int(((y - x)[fitm] > 0.5).sum()), int(((x - y)[fitm] > 0.5).sum())
    b2.text(0.97 * hi, 0.04 * hi, f"{up_} higher,\n{dn_} lower", fontsize=6.0, color=SLIDE,
            va="bottom", ha="right", fontweight="bold", path_effects=HALO, zorder=6)
    leader(r, "left", *RANGAMATI[::-1])

    # ---- R2: rainfall climatology at Bandarban ----   [W2-W6]
    from climatology import mann_kendall
    r = (XR, 0.366, cw, 0.176); a = mini(_slot(fig, r, "Rain climatology, Bandarban"))
    am = pd.read_csv(ROOT / "data" / "results" / "climatology_annual_maxima.csv")
    s_ = am[(am.window == "24h") & (am.point == "Bandarban")].set_index("year").annual_max_mm
    s_ = s_[s_.index <= 2025]
    a.axvspan(1949.5, 1978.5, color=WARN_T, lw=0)
    a.plot(s_.index, s_.values, color=RAIN, lw=0.8)
    xx = s_.loc[1979:]; mk = mann_kendall(xx.values); yrs = np.array(xx.index); bs = mk["sen_slope_per_year"]
    c0 = np.median(xx.values - bs * (yrs - yrs[0]))
    a.plot(yrs, c0 + bs * (yrs - yrs[0]), color=SLIDE, lw=0.9)
    a.text(1981, 345, f"{1000 * bs / xx.median():+.0f}% per decade\np = {mk['p']:.2f}", fontsize=6.0, color=SLIDE, va="top")
    a.set_xlim(1948, 2027); a.set_ylim(0, 380); a.set_xticks([1950, 1980, 2010]); a.set_yticks([0, 200])
    a.set_ylabel("annual max (mm)", fontsize=6.1, labelpad=1)
    leader(r, "right", 92.22, 22.20)

    # ---- R3: flood model of the Sangu at Bandarban, the three storms aligned on the recorded peak day ----
    r = (XR, 0.160, cw, 0.180); a = mini(_slot(fig, r, "Sangu flood model"))
    a.axvspan(0, 1, color="#d6f1e6", lw=0)
    for (ev, (name, a0, a1, obs)), shade, lsty in zip(FLOOD_EV.items(), (INK, INK, FLOOD), ((0, (2.5, 1.2)), "-", "-")):
        ref = pd.read_csv(MRES / "lisflood" / f"{ev}_fr1" / "town_depth.csv", index_col=0, parse_dates=True).depth_m
        days = (ref.index - pd.Timestamp(obs)).total_seconds() / 86400
        a.plot(days, ref.values, color=shade, lw=0.9, ls=lsty)
        keep = days <= 3.9
        a.text(min(days[keep][-1], 3.9) + 0.1, ref.values[keep][-1] + {"2017": 0.8, "2023": -1.6, "2026": 0.6}[ev], ev,
               fontsize=6.0, color=shade, ha="left" if days[keep][-1] < 3.5 else "right")
    a.set_xlim(-4, 4); a.set_ylim(0, 17.5); a.set_xticks([-3, 0, 3]); a.set_yticks([0, 10])
    a.set_xlabel("days from recorded peak day", fontsize=6.1, labelpad=1)
    a.set_ylabel("depth (m)", fontsize=6.1, labelpad=1)
    leader(r, "right", 92.253, 22.195)

    # ---- one bordered box, top centre: map symbols in a row, then the three events side by side ----
    #      [F3, G1, H2, H3, I2, I4, I5, Y4, R4, I10]
    BX = [0.105, 0.862, 0.79, 0.126]
    fig.add_artist(FancyBboxPatch((BX[0], BX[1]), BX[2], BX[3], boxstyle="round,pad=0,rounding_size=0.006",
                                  transform=fig.transFigure, facecolor="white", edgecolor=INK, lw=0.6,
                                  alpha=0.70, zorder=2))
    bx = fig.add_axes(BX, zorder=5); bx.set_xlim(0, 1); bx.set_ylim(0, 1); bx.axis("off"); bx.patch.set_alpha(0)
    sym = [(dict(marker="o", ms=3, mfc=SLIDE, mec=SLIDE), "failure, 13 Jun 2017"),
           (dict(marker="s", ms=3.4, mfc="white", mec=RAIN, mew=0.9), "rain gauge"),
           (dict(marker="^", ms=3.8, mfc=FLOOD, mec="white", mew=0.3), "river gauge"),
           (None, "refugee camps")]
    for k, (st, lab) in enumerate(sym):
        x0, y0 = 0.13 + 0.2 * k, 0.88
        if st:
            bx.plot([x0 + 0.008], [y0], ls="", **st)
        else:
            bx.plot([x0, x0 + 0.016], [y0, y0], color=INK, lw=1.2)
        bx.text(x0 + 0.024, y0, lab, fontsize=6.0, color=INK, va="center")
    bx.plot([0.015, 0.985], [0.77, 0.77], color=INK, lw=0.4)
    ev3 = [("June 2017", "none dedicated to either hazard", "no sheltering documented",
            "~150–170 (Rangamati 121)", INK),
           ("August 2023", "FFWC bulletin (24–48 h), BMD alert", "33,000 sheltered",
            "10, flood and landslides", "#f3c55a"),
           ("July 2026", "tiered bulletins by upazila", "38,422 in 1,047 shelters",
            "26–59 by source; camps 13 of ≥21", WARN)]
    for i, (nm, w_, s1, dth, col) in enumerate(ev3):
        c0 = i / 3
        bx.add_patch(Rectangle((c0 + 0.012, 0.07), 0.004, 0.63, color=col, lw=0))
        bx.text(c0 + 0.024, 0.70, nm, fontsize=7, fontweight="bold", color=INK, va="top")
        for k, (lab, txt) in enumerate((("warning", w_), ("action", s1), ("deaths", dth))):
            bx.text(c0 + 0.024, 0.50 - k * 0.15, lab, fontsize=6.0, color=INK, va="top")
            bx.text(c0 + 0.092, 0.50 - k * 0.15, txt, fontsize=6.0, color=INK, va="top")
    # the terrain runs past the page on purpose, so the page itself is the frame (no tight bbox)
    fig.savefig(OUT / "fig7_overview.pdf", facecolor=SEA)
    fig.savefig(OUT / "fig7_overview.png", dpi=int(os.environ.get("F7_DPI", 300)), facecolor=SEA)
    plt.close(fig)


if __name__ == "__main__":
    only = set(sys.argv[1:])
    fns = {"1": fig1, "2": fig2, "3": fig3, "4": fig4, "5": fig5, "6": fig6, "7": fig7, "S1": figS1}
    out = {}
    for k, fn in fns.items():
        if not only or k in only:
            out[k] = fn()
    print(f"figures written to {OUT}; crossings {out.get('1')}")
