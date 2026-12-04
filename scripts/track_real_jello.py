#!/usr/bin/env python3
"""Measure the real jello's sway from ref/real_jello.MOV (Stage K1).

The video (1920x1080, 29.97 fps, handheld) shows a Jell-O cup turned out onto
a plate. At t ~ 2.9 s the plate is pushed sideways once; the jello's base
sticks to the plate and the jello then sways freely for ~10 s.

Per frame (decoded at 960x540):
  - camera motion: phase correlation of the wall/cups strip at the top of the
    frame (rows 0-110) against frame 0 (subpixel). Subtracted from the plate
    trace; the sway is a difference within one frame, so it needs none.
  - jello silhouette: in each image row from just under the top rim (y = 195)
    to just above the base (y = 350), the left and right edges are where
    R - G crosses 80 (jello ~140, plate ~16), interpolated to subpixel, in the
    red run containing the previous frame's center. Rows whose width is off
    their median by > 6 px (glare, the plate rim behind the top) are dropped.
  - a least-squares line center_x(h) through the remaining rows, h = height
    above the base. Base = line at h = 0, top = line at h = H: the sway is
    top - base, the plate is the base's motion (base glued to the plate).

Geometry (frame 0, measured once from the silhouette, see K1-01): the top
face's center is at image row 184 and the base circle's center at row 362;
the top face is an ellipse 219 x 52 px, so the camera looks down by
asin(52 / 219) = 13.7 deg and the 178 px between them are H cos(13.7 deg).
With H = 4 cm that is 45.8 px/cm; the widths then give a frustum of radius
2.73 cm (base) and 2.27 cm (top), mean 2.5 cm, matching the measured
cylinder (radius 2.5 cm, height 4 cm).

Outputs (media/K1_calibration/):
  K1-01_tracking-overlay.png  frames with the tracked edges and center line
  K1-02_real-sway.csv         t (s), plate_m, sway_m per frame
  K1-02_real-sway.json        geometry, plate step fit, sway decay fit
  K1-02_real-sway.png/.pdf    plate motion, sway with the fit, log envelope

Usage: scripts/track_real_jello.py [--video ref/real_jello.MOV] [--frames out/calib/frames]
"""
import argparse
import csv
import glob
import json
import math
import os
import subprocess
import sys

import numpy as np
from PIL import Image, ImageDraw
from scipy.optimize import curve_fit

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
from calibrate import fit_decay  # noqa: E402  (same fit for video and sim)

FPS = 30000 / 1001
ROWS = list(range(195, 351, 5))  # frame-0 image rows across the jello (960x540)
THR = 80.0                       # R - G between plate (~16) and jello (~140)
Y_TOP, Y_BASE = 184.0, 362.0     # image rows of the top-face and base-circle centers
ELEV_DEG = 13.7                  # camera elevation, from the top face's ellipse
H = 0.04                         # jello height (m), measured
SPECK = (501.0, 447.0)           # an orange crumb on the plate, frame 0 (unused for the fit; a check)
WINDOW = 4.5                     # decay-fit window (s), same as scripts/calibrate.py


def extract_frames(video, frames_dir):
    if len(glob.glob(os.path.join(frames_dir, "f*.png"))) > 0:
        return
    os.makedirs(frames_dir, exist_ok=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", video, "-vf", "scale=960:-2",
                    os.path.join(frames_dir, "f%04d.png")], check=True)


def phase_shift(a, b):
    """Subpixel (dx, dy) such that b(x) ~ a(x - d)."""
    win = np.outer(np.hanning(a.shape[0]), np.hanning(a.shape[1]))
    A = np.fft.fft2((a - a.mean()) * win)
    B = np.fft.fft2((b - b.mean()) * win)
    R = B * np.conj(A)
    R /= np.abs(R) + 1e-9
    c = np.real(np.fft.ifft2(R))
    py, px = np.unravel_index(np.argmax(c), c.shape)
    h, w = c.shape

    def sub(cm, c0, cp):
        d = cm - 2 * c0 + cp
        return 0.0 if d == 0 else 0.5 * (cm - cp) / d

    dy = py + sub(c[(py - 1) % h, px], c[py, px], c[(py + 1) % h, px])
    dx = px + sub(c[py, (px - 1) % w], c[py, px], c[py, (px + 1) % w])
    return (dx - w if dx > w / 2 else dx), (dy - h if dy > h / 2 else dy)


def row_edges(d, y, guess):
    r = d[y]
    c = int(round(guess))
    if not (0 < c < len(r) - 1) or r[c] < THR:
        return math.nan, math.nan
    lo = c
    while lo > 0 and r[lo - 1] >= THR:
        lo -= 1
    hi = c
    while hi < len(r) - 1 and r[hi + 1] >= THR:
        hi += 1
    L = (lo - 1) + (THR - r[lo - 1]) / (r[lo] - r[lo - 1]) if lo > 0 else math.nan
    R = hi + (r[hi] - THR) / (r[hi] - r[hi + 1]) if hi < len(r) - 1 else math.nan
    return L, R


def track(files):
    f0 = np.asarray(Image.open(files[0]).convert("RGB")).astype(float)
    strip0 = f0[0:110].mean(2)
    centers = {y: 390.0 for y in ROWS}
    out = []
    for i, path in enumerate(files):
        f = np.asarray(Image.open(path).convert("RGB")).astype(float)
        cdx, cdy = phase_shift(strip0, f[0:110].mean(2))
        d = f[..., 0] - f[..., 1]
        d = (np.roll(d, 1, 0) + d + np.roll(d, -1, 0)) / 3  # light vertical smoothing
        rec = {"frame": i, "t": i / FPS, "cam_dx": cdx, "cam_dy": cdy, "L": [], "R": []}
        for y0 in ROWS:
            L, R = row_edges(d, int(round(y0 + cdy)), centers[y0])
            if math.isfinite(L) and math.isfinite(R):
                centers[y0] = 0.5 * (L + R)
            rec["L"].append(L)
            rec["R"].append(R)
        out.append(rec)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--video", default=os.path.join(ROOT, "ref", "real_jello.MOV"))
    ap.add_argument("--frames", default=os.path.join(ROOT, "out", "calib", "frames"))
    ap.add_argument("--out", default=os.path.join(ROOT, "media", "K1_calibration"))
    args = ap.parse_args()

    extract_frames(args.video, args.frames)
    files = sorted(glob.glob(os.path.join(args.frames, "f*.png")))
    print(f"{len(files)} frames")
    recs = track(files)

    t = np.array([r["t"] for r in recs])
    L = np.array([r["L"] for r in recs]).T  # rows x frames
    R = np.array([r["R"] for r in recs]).T
    C, W = 0.5 * (L + R), R - L
    bad = np.abs(W - np.nanmedian(W, 1, keepdims=True)) > 6
    C[bad] = np.nan
    px_per_m = (Y_BASE - Y_TOP) / math.cos(math.radians(ELEV_DEG)) / H
    hs = np.array([(Y_BASE - y) / (Y_BASE - Y_TOP) * H for y in ROWS])
    base = np.full(len(t), np.nan)
    top = np.full(len(t), np.nan)
    lines = []
    for i in range(len(t)):
        m = np.isfinite(C[:, i])
        p = np.polyfit(hs[m], C[m, i], 1)
        base[i], top[i] = np.polyval(p, 0), np.polyval(p, H)
        lines.append(p)
    cam = np.array([r["cam_dx"] for r in recs])
    plate = (base - cam) / px_per_m
    plate -= np.mean(plate[t < 2.5])
    sway = (top - base) / px_per_m
    sway -= np.median(sway[-60:])

    # Plate: minimum-jerk step fit (the same profile the sim's plate uses).
    def mj(x, A, t0, T, c):
        u = np.clip((x - t0) / T, 0, 1)
        return c + A * u ** 3 * (10 - 15 * u + 6 * u * u)

    m = (t > 2.4) & (t < 3.8)
    ps, pcov = curve_fit(mj, t[m], plate[m], p0=[0.017, 2.9, 0.2, 0])
    perr = np.sqrt(np.diag(pcov))
    step_end = ps[1] + ps[2]
    fit = fit_decay(t, sway, step_end + 0.1, WINDOW)
    # Windowed fits: is the decay exponential (constant rate)?
    windows = []
    for a in np.arange(step_end + 0.1, t[-1] - 2.4, 1.5):
        try:
            w = fit_decay(t, sway, a, 3.0)
            windows.append({"t0": float(a), "f": w["f"], "sigma": w["sigma"], "sigma_err": w["sigma_err"],
                            "A": w["A"]})
        except RuntimeError:
            pass

    os.makedirs(args.out, exist_ok=True)
    stem = os.path.join(args.out, "K1-02_real-sway")
    with open(stem + ".csv", "w", newline="") as fh:
        wr = csv.writer(fh)
        wr.writerow(["t", "plate_m", "sway_m", "camera_dx_px", "camera_dy_px"])
        for i in range(len(t)):
            wr.writerow([f"{t[i]:.5f}", f"{plate[i]:.6f}", f"{sway[i]:.6f}", f"{cam[i]:.3f}",
                         f"{recs[i]['cam_dy']:.3f}"])
    widths = np.nanmedian(W[:, :60], 1)
    meta = {
        "video": os.path.relpath(args.video, ROOT), "fps": FPS, "frames": len(t),
        "px_per_cm": px_per_m / 100, "camera_elevation_deg": ELEV_DEG, "height_m": H,
        "radius_base_m": float(np.max(widths) / 2 / px_per_m),
        "radius_top_m": float(219 / 2 / px_per_m),
        "plate_step": {"amplitude_m": ps[0], "amplitude_err_m": perr[0], "start_s": ps[1],
                       "duration_s": ps[2], "duration_err_s": perr[2],
                       "rms_m": float(np.std(plate[m] - mj(t[m], *ps))),
                       "peak_speed_m_s": ps[0] * 1.875 / ps[2]},
        "step_end_s": step_end, "fit_window_s": WINDOW,
        "sway_fit": {k: v for k, v in fit.items() if k != "params"},
        "sway_windows": windows,
        "rows_rejected": int(bad.sum()), "rows_total": int(bad.size),
    }
    with open(stem + ".json", "w") as fh:
        json.dump(meta, fh, indent=1)

    # Figure: plate, sway + fit, envelope on a log axis.
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    A_, sig, f_, ph, c = fit["params"]
    t0 = step_end + 0.1
    tm = np.linspace(t0, t0 + WINDOW, 2000)
    model = A_ * np.exp(-sig * (tm - t0)) * np.cos(2 * np.pi * f_ * (tm - t0) + ph) + c
    fig, ax = plt.subplots(3, 1, figsize=(9, 7.5), gridspec_kw={"height_ratios": [1, 1.4, 1.1]})
    ax[0].plot(t, 100 * plate, "o", ms=2.5, color="0.3", label="plate (tracked jello base)")
    tt = np.linspace(2.4, 3.8, 400)
    ax[0].plot(tt, 100 * mj(tt, *ps), color="#c0392b",
               label=f"minimum-jerk step: {100 * ps[0]:.2f} cm in {ps[2]:.3f} s")
    ax[0].set_xlim(2.4, 3.8)
    ax[0].set_ylabel("plate x (cm)")
    ax[0].set_title("a) the push", fontsize=10, loc="left")
    ax[1].plot(t, 1000 * sway, "o", ms=2, color="0.3", label="top - base (video)")
    ax[1].plot(tm, 1000 * model, color="#c0392b", lw=1,
               label=f"fit: f = {fit['f']:.3f} Hz, decay {fit['sigma']:.3f}/s (zeta = {fit['zeta']:.4f})")
    ax[1].axvspan(t0, t0 + WINDOW, color="#fdebd0", lw=0, zorder=0)
    ax[1].set_ylabel("sway (mm)")
    ax[1].set_title("b) free sway after the push (shaded: fit window)", fontsize=10, loc="left")
    # Envelope: peak |sway| per half cycle.
    half = 0.5 / fit["f"]
    pk_t, pk_v = [], []
    a = step_end + 0.1
    while a + half < t[-1]:
        mm = (t >= a) & (t < a + half)
        if mm.any():
            j = np.argmax(np.abs(sway[mm] - c))
            pk_t.append(t[mm][j])
            pk_v.append(abs(sway[mm][j] - c))
        a += half
    ax[2].semilogy(pk_t, 1000 * np.array(pk_v), "o", ms=3, color="0.3", label="peak |sway| per half cycle")
    te = np.linspace(t0, t[-1], 200)
    ax[2].semilogy(te, 1000 * abs(A_) * np.exp(-sig * (te - t0)), color="#c0392b", lw=1,
                   label=f"exp(-{fit['sigma']:.3f} t)")
    ax[2].set_ylabel("|sway| (mm)")
    ax[2].set_xlabel("time in video (s)")
    ax[2].set_title("c) envelope (camera shake and pixel noise set a ~1 mm floor after ~8 s)", fontsize=10, loc="left")
    for a_ in ax:
        a_.grid(alpha=0.3)
        a_.legend(fontsize=8, frameon=False, loc="upper right")
    fig.tight_layout()
    for ext in ("png", "pdf"):
        fig.savefig(f"{stem}.{ext}", dpi=160)

    # Overlay: tracked edges and center line on a few frames around the push.
    picks = [0, int(round((step_end + 0.05) * FPS)), int(round((step_end + 0.17) * FPS)),
             int(round((step_end + 0.30) * FPS)), int(round((step_end + 1.0) * FPS)), len(files) - 1]
    tiles = []
    for i in picks:
        im = Image.open(files[i]).convert("RGB")
        dr = ImageDraw.Draw(im)
        dy = recs[i]["cam_dy"]
        for k, y0 in enumerate(ROWS):
            y = y0 + dy
            col = (80, 80, 80) if bad[k, i] else (0, 255, 0)
            for x in (L[k, i], R[k, i]):
                if math.isfinite(x):
                    dr.ellipse([x - 2.5, y - 2.5, x + 2.5, y + 2.5], outline=col, width=1)
        p = lines[i]
        ya, yb = Y_BASE + dy, Y_TOP + dy
        dr.line([(np.polyval(p, 0), ya), (np.polyval(p, H), yb)], fill=(255, 255, 0), width=2)
        im = im.crop((170, 120, 620, 420))
        dr = ImageDraw.Draw(im)
        dr.text((6, 4), f"t = {t[i]:.2f} s", fill=(255, 255, 255), stroke_width=2, stroke_fill=(0, 0, 0))
        tiles.append(im)
    tw, th = tiles[0].size
    sheet = Image.new("RGB", (3 * tw, 2 * th))
    for k, im in enumerate(tiles):
        sheet.paste(im, ((k % 3) * tw, (k // 3) * th))
    sheet.save(os.path.join(args.out, "K1-01_tracking-overlay.png"))

    print(json.dumps({"plate_step": meta["plate_step"], "sway_fit": meta["sway_fit"],
                      "radius_base_m": meta["radius_base_m"], "radius_top_m": meta["radius_top_m"],
                      "px_per_cm": meta["px_per_cm"]}, indent=1))
    for w in windows:
        print(f"  window from {w['t0']:.2f} s: f = {w['f']:.3f} Hz, sigma = {w['sigma']:.3f} ± {w['sigma_err']:.3f}, "
              f"A = {1000 * w['A']:.2f} mm")


if __name__ == "__main__":
    main()
