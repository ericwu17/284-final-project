#!/usr/bin/env python3
"""Material calibration against the real jello video (Stage K1).

The target is the free sway of the real jello after its plate is pushed once
(ref/real_jello.MOV, measured by scripts/track_real_jello.py into
media/K1_calibration/K1-02_real-sway.csv): the top's sideways offset from the
base, fitted with a decaying cosine
    s(t) = A exp(-sigma (t - t0)) cos(2 pi f (t - t0) + phi) + c
over a fixed window after the plate stops. f is the sway frequency and sigma
the amplitude decay rate (1/s); the damping ratio is
zeta = sigma / sqrt(sigma^2 + (2 pi f)^2).

The simulated jello is the same frustum with its base glued to the plate,
pushed by the same minimum-jerk step (scene/jello/calib_{ms,xpbd}.json). Its
sway is top_x - bottom_x from metrics.csv, fitted the same way over the same
window. Per solver, this script fits:
  1. edge_modulus (Pa) so that f matches (secant on log f vs log E; f grows
     roughly as sqrt(E)), with edge_viscosity = 0. The decay left at zero
     viscosity is the solver's own numerical damping.
  2. edge_viscosity (Pa s) so that sigma matches (secant; sigma is close to
     linear in the viscosity), re-fitting the modulus if f drifts.

Usage:
  scripts/calibrate.py fit OUT_PREFIX --solver "label|scene/jello/calib_ms.json|mass_spring" ...
                       [--set k=v ...] [--seconds 6] [--window 4.5]
      Writes OUT_PREFIX.csv (every run: solver, modulus, viscosity, f, sigma,
      ...) and OUT_PREFIX.json (the fitted values per solver).
  scripts/calibrate.py compare OUT_PREFIX --fit FIT.json [--seconds 6]
      Runs each solver at its fitted values and plots its sway with the
      real jello's (OUT_PREFIX.png/.pdf, traces in OUT_PREFIX.csv).
"""
import argparse
import csv
import json
import math
import os
import subprocess
import sys

import numpy as np
from scipy.optimize import curve_fit

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JELLOSIM = os.path.join(ROOT, "build", "jellosim")
REAL = os.path.join(ROOT, "media", "K1_calibration", "K1-02_real-sway.csv")


def fit_decay(t, s, t0, window):
    """Decaying-cosine fit of s(t) over [t0, t0 + window]. Returns a dict."""
    t = np.asarray(t, float)
    s = np.asarray(s, float)
    m = (t >= t0) & (t <= t0 + window) & np.isfinite(s)
    tt, ss = t[m], s[m]

    def model(x, A, sig, f, ph, c):
        return A * np.exp(-sig * (x - t0)) * np.cos(2 * np.pi * f * (x - t0) + ph) + c

    # Starting frequency from the zero-padded spectrum's peak.
    y = (ss - ss.mean()) * np.hanning(len(ss))
    n = 16 * len(ss)
    spec = np.abs(np.fft.rfft(y, n))
    freqs = np.fft.rfftfreq(n, tt[1] - tt[0])
    f0 = freqs[1 + np.argmax(spec[1:])]
    A0 = np.max(np.abs(ss - ss.mean()))
    best = None
    for ph0 in np.linspace(0, 2 * np.pi, 8, endpoint=False):
        try:
            p, cov = curve_fit(model, tt, ss, p0=[A0, 0.5, f0, ph0, 0], maxfev=20000)
        except RuntimeError:
            continue
        rms = float(np.sqrt(np.mean((ss - model(tt, *p)) ** 2)))
        if best is None or rms < best[2]:
            best = (p, cov, rms)
    if best is None:
        raise RuntimeError("decay fit failed")
    p, cov, rms = best
    err = np.sqrt(np.diag(cov))
    A, sig, f = abs(p[0]), p[1], abs(p[2])
    return {"A": A, "sigma": sig, "sigma_err": err[1], "f": f, "f_err": err[2],
            "zeta": sig / math.hypot(sig, 2 * math.pi * f), "rms": rms, "fft_peak": f0,
            "params": [float(v) for v in p]}


def load_real():
    with open(REAL) as fh:
        rows = list(csv.DictReader(fh))
    meta_path = REAL.replace(".csv", ".json")
    with open(meta_path) as fh:
        meta = json.load(fh)
    t = np.array([float(r["t"]) for r in rows])
    s = np.array([float(r["sway_m"]) for r in rows])
    return t, s, meta


def read_scene(path):
    with open(os.path.join(ROOT, path)) as fh:
        return json.load(fh)


def run_sim(scene, sets, seconds, out_dir):
    cmd = [JELLOSIM, "--run", scene, "--seconds", str(seconds), "--out", out_dir, "--quiet"]
    for kv in sets:
        cmd += ["--set", kv]
    proc = subprocess.run(cmd, capture_output=True, text=True, cwd=ROOT)
    if proc.returncode not in (0, 3):
        sys.exit(f"jellosim failed ({proc.returncode}): {' '.join(cmd)}\n{proc.stderr}")
    with open(os.path.join(out_dir, "metrics.csv")) as fh:
        rows = [{k: float(v) for k, v in r.items()} for r in csv.DictReader(fh)]
    with open(os.path.join(out_dir, "run.json")) as fh:
        info = json.load(fh)
    return rows, info


def sim_sway(rows):
    t = np.array([r["t"] for r in rows])
    s = np.array([r["top_x"] - r["bottom_x"] for r in rows])
    return t, s


def step_end(scene_json):
    sh = scene_json["plate"]["shake"]
    return sh["start"] + sh["duration"]


class Solver:
    def __init__(self, spec, extra_sets, seconds, window, out_root):
        parts = spec.split("|")
        if len(parts) != 3:
            sys.exit(f"--solver expects 'label|scene|key prefix', got {spec}")
        self.label, self.scene, self.prefix = parts
        self.extra = extra_sets
        self.seconds = seconds
        self.window = window
        self.out_root = out_root
        self.t0 = step_end(read_scene(self.scene)) + 0.1
        self.runs = []

    def measure(self, E, eta):
        name = f"{self.prefix}_E{E:.6g}_eta{eta:.6g}".replace(".", "p")
        out_dir = os.path.join(self.out_root, name)
        sets = self.extra + [f"{self.prefix}.edge_modulus={float(E)!r}", f"{self.prefix}.edge_viscosity={float(eta)!r}"]
        rows, info = run_sim(self.scene, sets, self.seconds, out_dir)
        stable = info["result"]["stable"]
        t, s = sim_sway(rows)
        fit = fit_decay(t, s, self.t0, self.window) if stable else None
        rec = {"solver": self.label, "edge_modulus": E, "edge_viscosity": eta, "stable": stable,
               "ms_per_frame": info["result"]["ms_per_frame"],
               "max_vol_err_pct": info["result"]["max_vol_err_pct"],
               "rest_height_m": float(np.mean([r["height"] for r in rows if 0.6 <= r["t"] <= 0.95])),
               "f": fit["f"] if fit else float("nan"), "sigma": fit["sigma"] if fit else float("nan"),
               "zeta": fit["zeta"] if fit else float("nan"), "A": fit["A"] if fit else float("nan"),
               "rms": fit["rms"] if fit else float("nan"), "dir": out_dir}
        self.runs.append(rec)
        print(f"  {self.label}: E = {E:9.1f} Pa, eta = {eta:7.3f} Pa s -> "
              + (f"f = {rec['f']:.4f} Hz, sigma = {rec['sigma']:.4f} 1/s, A = {1000 * rec['A']:.2f} mm, "
                 f"{rec['ms_per_frame']:.0f} ms/frame" if stable else "UNSTABLE"), flush=True)
        return rec


def fit_modulus(sv, f_target, eta, E0, tol=0.003):
    """Secant on log f vs log E at fixed viscosity."""
    a = sv.measure(E0, eta)
    E1 = E0 * (f_target / a["f"]) ** 2  # f ~ sqrt(E)
    b = sv.measure(E1, eta)
    for _ in range(8):
        if abs(b["f"] / f_target - 1) < tol:
            return b
        slope = (math.log(b["f"]) - math.log(a["f"])) / (math.log(b["edge_modulus"]) - math.log(a["edge_modulus"]))
        if not math.isfinite(slope) or slope <= 0.05:
            slope = 0.5
        E2 = b["edge_modulus"] * math.exp((math.log(f_target) - math.log(b["f"])) / slope)
        a, b = b, sv.measure(E2, eta)
    return b


def cmd_fit(args):
    t_real, s_real, meta = load_real()
    real = fit_decay(t_real, s_real, meta["step_end_s"] + 0.1, args.window)
    print(f"real jello: f = {real['f']:.4f} ± {real['f_err']:.4f} Hz, "
          f"sigma = {real['sigma']:.4f} ± {real['sigma_err']:.4f} 1/s, zeta = {real['zeta']:.4f}, "
          f"A = {100 * real['A']:.3f} cm")
    out_root = os.path.join(ROOT, "out", "sim", "calibrate", os.path.basename(args.out_prefix))
    results = {"real": real, "window_s": args.window, "seconds": args.seconds, "solvers": {}}
    all_runs = []
    for spec in args.solver:
        sv = Solver(spec, args.set, args.seconds, args.window, out_root)
        print(f"{sv.label}:")
        # 1. Modulus for the frequency, no viscosity: shows the numerical damping.
        bare = fit_modulus(sv, real["f"], 0.0, args.start_modulus)
        # 2. Viscosity for the decay (secant), refitting the modulus as needed.
        best = bare
        if bare["sigma"] < real["sigma"]:
            eta_a, sig_a = 0.0, bare["sigma"]
            eta_b = args.start_viscosity
            E = bare["edge_modulus"]
            for _ in range(8):
                rec = sv.measure(E, eta_b)
                if abs(rec["f"] / real["f"] - 1) > 0.003:
                    rec = fit_modulus(sv, real["f"], eta_b, E)
                    E = rec["edge_modulus"]
                best = rec
                if abs(rec["sigma"] / real["sigma"] - 1) < 0.02:
                    break
                slope = (rec["sigma"] - sig_a) / (eta_b - eta_a)
                eta_a, sig_a = eta_b, rec["sigma"]
                eta_b = max(0.0, eta_b + (real["sigma"] - rec["sigma"]) / slope) if slope > 0 else 2 * eta_b
        else:
            print(f"  {sv.label}: numerical damping alone ({bare['sigma']:.3f} 1/s) already exceeds "
                  f"the real decay ({real['sigma']:.3f} 1/s); viscosity stays 0")
        results["solvers"][sv.label] = {
            "scene": sv.scene, "prefix": sv.prefix, "sets": sv.extra,
            "edge_modulus": best["edge_modulus"], "edge_viscosity": best["edge_viscosity"],
            "f": best["f"], "sigma": best["sigma"], "zeta": best["zeta"], "A": best["A"],
            "ms_per_frame": best["ms_per_frame"], "rest_height_m": best["rest_height_m"],
            "numerical": {"edge_modulus": bare["edge_modulus"], "f": bare["f"], "sigma": bare["sigma"],
                          "zeta": bare["zeta"]}}
        all_runs += sv.runs

    os.makedirs(os.path.dirname(os.path.abspath(args.out_prefix)), exist_ok=True)
    keys = ["solver", "edge_modulus", "edge_viscosity", "stable", "f", "sigma", "zeta", "A", "rms",
            "rest_height_m", "ms_per_frame", "max_vol_err_pct"]
    with open(args.out_prefix + ".csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, keys, extrasaction="ignore")
        w.writeheader()
        w.writerows(all_runs)
    with open(args.out_prefix + ".json", "w") as fh:
        json.dump(results, fh, indent=1)
    print(f"\nwrote {args.out_prefix}.csv and .json")
    for label, r in results["solvers"].items():
        print(f"{label}: edge_modulus = {r['edge_modulus']:.1f} Pa, edge_viscosity = {r['edge_viscosity']:.4f} Pa s"
              f" (f = {r['f']:.3f} Hz, sigma = {r['sigma']:.3f} 1/s); numerical damping alone: "
              f"sigma = {r['numerical']['sigma']:.3f} 1/s")


def cmd_compare(args):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    with open(args.fit) as fh:
        fit = json.load(fh)
    t_real, s_real, meta = load_real()
    real = fit["real"]
    out_root = os.path.join(ROOT, "out", "sim", "calibrate", os.path.basename(args.out_prefix))
    fig, axes = plt.subplots(len(fit["solvers"]), 1, figsize=(9, 2.6 * len(fit["solvers"]) + 0.4),
                             sharex=True, squeeze=False)
    table = {"t_real": t_real - meta["step_end_s"], "real_mm": 1000 * s_real}
    colors = ["#c0392b", "#2471a3", "#1e8449"]
    for k, (label, r) in enumerate(fit["solvers"].items()):
        sets = r["sets"] + [f"{r['prefix']}.edge_modulus={float(r['edge_modulus'])!r}",
                            f"{r['prefix']}.edge_viscosity={float(r['edge_viscosity'])!r}"]
        rows, _ = run_sim(r["scene"], sets, args.seconds, os.path.join(out_root, r["prefix"]))
        t, s = sim_sway(rows)
        t_rel = t - step_end(read_scene(r["scene"]))
        table[f"t_{r['prefix']}"] = t_rel
        table[f"{r['prefix']}_mm"] = 1000 * s
        ax = axes[k, 0]
        ax.plot(t_real - meta["step_end_s"], 1000 * s_real, "o", ms=2.5, color="0.35",
                label=f"real jello (video, 30 fps): {real['f']:.2f} Hz, decay {real['sigma']:.2f}/s")
        ax.plot(t_rel, 1000 * s, "-", lw=1.3, color=colors[k % len(colors)],
                label=f"{label}: E = {r['edge_modulus']:.0f} Pa, eta = {r['edge_viscosity']:.3g} Pa s "
                      f"({r['f']:.2f} Hz, {r['sigma']:.2f}/s)")
        ax.axvspan(-0.265, 0, color="0.9", lw=0)
        ax.set_ylabel("top - base (mm)")
        ax.grid(alpha=0.3)
        ax.legend(loc="upper right", fontsize=7.5, frameon=False)
    axes[-1, 0].set_xlabel("time after the plate stops (s)  [shaded: plate moving]")
    axes[-1, 0].set_xlim(-1.0, args.seconds - 1.3)
    fig.tight_layout()
    for ext in ("png", "pdf"):
        fig.savefig(f"{args.out_prefix}.{ext}", dpi=160)
    n = max(len(v) for v in table.values())
    with open(args.out_prefix + ".csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(list(table.keys()))
        for i in range(n):
            w.writerow([f"{v[i]:.6g}" if i < len(v) else "" for v in table.values()])
    print(f"wrote {args.out_prefix}.png/.pdf/.csv")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("fit")
    f.add_argument("out_prefix")
    f.add_argument("--solver", action="append", required=True)
    f.add_argument("--set", action="append", default=[])
    f.add_argument("--seconds", type=float, default=6.0)
    f.add_argument("--window", type=float, default=4.5)
    f.add_argument("--start-modulus", type=float, default=6000.0)
    f.add_argument("--start-viscosity", type=float, default=0.5)
    c = sub.add_parser("compare")
    c.add_argument("out_prefix")
    c.add_argument("--fit", required=True)
    c.add_argument("--seconds", type=float, default=6.0)
    args = ap.parse_args()
    {"fit": cmd_fit, "compare": cmd_compare}[args.cmd](args)


if __name__ == "__main__":
    main()
