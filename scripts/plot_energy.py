#!/usr/bin/env python3
"""Energy plots for the mass-spring vs XPBD comparison (Stage E1).

jellosim writes the energy of every output frame to metrics.csv (columns
e_kinetic, e_gravity, e_edges, e_volume, e_total; see src/sim/jello/metrics.h).
This script runs scenes through jellosim and plots those columns.

Usage:
  scripts/plot_energy.py breakdown OUT_PREFIX --run "label|scene[|k=v,...]" ... [--seconds 3]
      One panel per run: kinetic, gravitational, spring and volume energy and
      their total (J) against time.

  scripts/plot_energy.py total OUT_PREFIX --run ... [--seconds 3] [--log] [--kinetic]
      Total energy relative to the start, E(t) / E(0), one line per run, on
      one panel. --log uses a log axis (exponential decay is a straight
      line). --kinetic adds a second panel with the kinetic energy (J).
      --ref "0.333|at rest" draws a labeled reference line.

  scripts/plot_energy.py sweep OUT_PREFIX --series "label|scene|substeps_key[|k=v,...]" ...
                         --substeps 25 50 100 ... [--seconds 1]
      For each series and substep count, runs the scene for --seconds and
      records the energy left at --left-at seconds (default T = --seconds),
      E / E(0) (mean over the 0.1 s before it, so the
      mass-spring's bounded oscillation does not add noise), and the late-time
      decay rate lambda: minus the slope of ln E(t) fitted over the second
      half of the run, which the slowest mode dominates. Points below
      --fit-floor * E(0) are left out of the fit (at that level XPBD's
      leftover energy can be a spurious rigid spin, not deformation); a run
      with fewer than 3 points left gets no rate. Only runs whose energy at
      T is below --fit-max-left * E(0) enter the power-law fit (drawn
      filled); in the others the faster modes have not died out yet, so the
      rate overstates the slowest mode's (drawn hollow). Left panel: energy left vs
      substeps. Right panel: decay rate vs time step h, log-log, with a
      fitted power law per series (slope 1 means first-order numerical
      damping, as in backward Euler). Runs that fail the stability check are
      marked x on the left panel's floor.

The --run format and the run folders under out/sim/<OUT name>/ are the same
as scripts/plot_metrics.py. Every mode also writes OUT_PREFIX.csv with the
numbers behind the figure, and OUT_PREFIX.png / .pdf.
"""
import argparse
import csv
import math
import os
import sys
import textwrap

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from plot_metrics import COLORS, ROOT, finish_legend, load_run, run_sim, slug  # noqa: E402

FPS = 30.0
TERMS = [  # column, legend, color, style
    ("e_kinetic", "kinetic", "#4C78A8", "-"),
    ("e_gravity", "gravitational", "#B279A2", "-"),
    ("e_edges", "springs / edges", "#F58518", "-"),
    ("e_volume", "volume", "#54A24B", "-"),
    ("e_total", "total", "#222222", "-"),
]


def split_sets(text):
    """'a=1,jello.cells=[4,4,4]' -> ['a=1', 'jello.cells=[4,4,4]'] (commas
    inside brackets belong to the value)."""
    out, depth, cur = [], 0, ""
    for ch in text:
        depth += (ch == "[") - (ch == "]")
        if ch == "," and depth == 0:
            out.append(cur)
            cur = ""
        else:
            cur += ch
    if cur:
        out.append(cur)
    return out


def parse_run(spec):
    fields = spec.split("|")
    if len(fields) < 2:
        sys.exit(f'--run expects "label|scene[|k=v,...]", got {spec!r}')
    sets = split_sets(fields[2]) if len(fields) > 2 else []
    return fields[0], fields[1], sets


def simulate(out_prefix, label, scene, sets, seconds):
    out_dir = os.path.join(ROOT, "out", "sim", os.path.basename(out_prefix), slug(label))
    run_sim(label, scene, sets, seconds, out_dir)
    run = load_run(out_dir, label)
    if "e_total" not in run["rows"][0]:
        sys.exit(f"{out_dir}/metrics.csv has no energy columns: rebuild jellosim")
    return run


def finite_rows(run):
    """Rows up to the last one with a finite total energy (an unstable run's
    final row can be NaN or astronomically large)."""
    rows = [r for r in run["rows"] if math.isfinite(r["e_total"])]
    return rows


def save(fig, out_prefix):
    for ext in ("png", "pdf"):
        fig.savefig(f"{out_prefix}.{ext}", dpi=200)
    print(f"wrote {out_prefix}.png/.pdf and {out_prefix}.csv")


def write_series_csv(runs, path):
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["label", "t"] + [c for c, *_ in TERMS] + ["e_total_rel"])
        for run in runs:
            rows = finite_rows(run)
            e0 = rows[0]["e_total"]
            for r in rows:
                w.writerow([run["label"], f"{r['t']:.4f}"] + [f"{r[c]:.6e}" for c, *_ in TERMS]
                           + [f"{r['e_total'] / e0:.6e}"])


def cmd_breakdown(args):
    runs = [simulate(args.out_prefix, *parse_run(s), args.seconds) for s in args.run]
    fig, axes = plt.subplots(len(runs), 1, figsize=(6.5, 1.3 + 2.3 * len(runs)), sharex=True,
                             sharey=True, squeeze=False)
    axes = axes[:, 0]
    for ax, run in zip(axes, runs):
        rows = finite_rows(run)
        t = [r["t"] for r in rows]
        for col, name, color, ls in TERMS:
            y = [r[col] for r in rows]
            if col != "e_total" and max(abs(v) for v in y) == 0:
                continue  # e.g. no gravity in this scene
            ax.plot(t, y, ls, color=color, lw=2.0 if col == "e_total" else 1.2, label=name)
        title = run["label"] if run["stable"] else f"{run['label']} (unstable: {run['reason']})"
        ax.set_title(title, fontsize=9, loc="left")
        ax.set_ylabel("energy (J)")
        ax.grid(True, alpha=0.25)
        ax.set_ylim(bottom=0)
    axes[-1].set_xlabel("time (s)")
    if args.title:
        fig.suptitle(textwrap.fill(args.title, 80), fontsize=9.5)
    handles, labels = {}, []
    for ax in axes:  # union of the terms drawn in any panel, in TERMS order
        for hnd, lab in zip(*ax.get_legend_handles_labels()):
            handles.setdefault(lab, hnd)
    order = [name for _, name, _, _ in TERMS if name in handles]
    fig.legend([handles[n] for n in order], order, fontsize=8, loc="lower center",
               ncol=len(order), frameon=False)
    fig.tight_layout(rect=(0, 0.05, 1, 1))
    write_series_csv(runs, args.out_prefix + ".csv")
    save(fig, args.out_prefix)


def cmd_total(args):
    runs = [simulate(args.out_prefix, *parse_run(s), args.seconds) for s in args.run]
    n_panels = 2 if args.kinetic else 1
    fig, axes = plt.subplots(n_panels, 1, figsize=(6.5, 1.4 + 2.6 * n_panels), sharex=True,
                             squeeze=False)
    axes = axes[:, 0]
    for i, run in enumerate(runs):
        color = COLORS[i % len(COLORS)]
        rows = finite_rows(run)
        e0 = rows[0]["e_total"]
        t = [r["t"] for r in rows]
        rel = [r["e_total"] / e0 for r in rows]
        lab = run["label"] if run["stable"] else f"{run['label']} (unstable at {t[-1]:.2f} s)"
        axes[0].plot(t, rel, color=color, lw=1.4, label=lab)
        if not run["stable"]:
            axes[0].plot(t[-1], rel[-1], "x", color=color, ms=8, mew=2)
        if args.kinetic:
            axes[1].plot(t, [r["e_kinetic"] for r in rows], color=color, lw=1.1)
    axes[0].axhline(1, color="gray", lw=0.8, ls="--")
    for ref in args.ref:
        value, _, text = ref.partition("|")
        axes[0].axhline(float(value), color="gray", lw=0.8, ls=":")
        axes[0].text(0.01, float(value), " " + text, fontsize=7.5, color="gray", ha="left",
                     va="bottom", transform=axes[0].get_yaxis_transform())
    axes[0].set_ylabel("total energy  E(t) / E(0)")
    if args.log:
        axes[0].set_yscale("log")
    if args.ymax:
        axes[0].set_ylim(top=args.ymax)
    if args.ymin:
        axes[0].set_ylim(bottom=args.ymin)
    if args.kinetic:
        axes[1].set_ylabel("kinetic energy (J)")
    for ax in axes:
        ax.grid(True, alpha=0.25, which="both" if args.log else "major")
    axes[-1].set_xlabel("time (s)")
    if args.title:
        axes[0].set_title(textwrap.fill(args.title, 80), fontsize=9.5)
    finish_legend(fig, axes[0], len(runs))
    write_series_csv(runs, args.out_prefix + ".csv")
    save(fig, args.out_prefix)


def energy_left(run, at):
    """Mean E/E0 over the 0.1 s up to time `at` of a stable run; None if unstable."""
    if not run["stable"]:
        return None
    rows = run["rows"]
    e0 = rows[0]["e_total"]
    tail = [r["e_total"] for r in rows if at - 0.1 - 1e-9 <= r["t"] <= at + 1e-9]
    return sum(tail) / len(tail) / e0


def tail_decay_rate(run, seconds, floor):
    """-d ln E / dt fitted over t in [T/2, T], using points above floor * E0."""
    if not run["stable"]:
        return None
    rows = run["rows"]
    e0 = rows[0]["e_total"]
    pts = [(r["t"], r["e_total"] / e0) for r in rows
           if r["t"] >= seconds / 2 - 1e-9 and r["e_total"] / e0 > floor]
    if len(pts) < 3:
        return None
    t, e = np.array(pts).T
    return -np.polyfit(t, np.log(e), 1)[0]


def cmd_sweep(args):
    left_at = args.left_at or args.seconds
    out_rows = []
    fig, (ax_left, ax_rate) = plt.subplots(1, 2, figsize=(11, 4.4))
    for i, spec in enumerate(args.series):
        fields = spec.split("|")
        if len(fields) < 3:
            sys.exit(f'--series expects "label|scene|substeps_key[|k=v,...]", got {spec!r}')
        label, scene, key = fields[:3]
        sets = split_sets(fields[3]) if len(fields) > 3 else []
        color = COLORS[i % len(COLORS)]
        ns, left, rates, settled, unstable = [], [], [], [], []
        for n in args.substeps:
            run = simulate(args.out_prefix, f"{label} n{n}", scene, sets + [f"{key}={n}"],
                           args.seconds)
            e = energy_left(run, left_at)
            h = 1.0 / (FPS * n)
            rate = tail_decay_rate(run, args.seconds, args.fit_floor)
            e_end = energy_left(run, args.seconds)
            out_rows.append([label, n, f"{h:.6e}", int(run["stable"]), run["reason"],
                             "" if e is None else f"{e:.6e}", "" if rate is None else f"{rate:.6e}"])
            if e is None:
                unstable.append(n)
                continue
            ns.append(n)
            left.append(e)
            rates.append(rate if rate is not None else float("nan"))
            settled.append(e_end is not None and e_end < args.fit_max_left)
        ax_left.plot(ns, left, "o-", color=color, lw=1.4, ms=4, label=label)
        if unstable:
            ax_left.plot(unstable, [args.floor] * len(unstable), "x", color=color, ms=8, mew=2,
                         label=f"{label}: unstable")
        # Log-log fit of the decay rate against h, for series that lose energy.
        hs = np.array([1.0 / (FPS * n) for n in ns])
        r = np.array(rates)
        has_rate = np.isfinite(r) & (r > args.min_rate)
        keep = has_rate & np.array(settled, dtype=bool)
        if keep.sum() >= 2:
            slope, icpt = np.polyfit(np.log(hs[keep]), np.log(r[keep]), 1)
            ax_rate.loglog(hs[keep], r[keep], "o", color=color, ms=4)
            loose = has_rate & ~keep
            ax_rate.loglog(hs[loose], r[loose], "o", mfc="none", color=color, ms=4)
            hh = np.array([hs[keep].min(), hs[keep].max()])
            ax_rate.loglog(hh, np.exp(icpt) * hh ** slope, "-", color=color, lw=1.2,
                           label=f"{label}: rate ~ h^{slope:.2f}")
        elif len(r):
            worst = np.nanmax(np.abs(r)) if np.isfinite(r).any() else float("nan")
            ax_rate.plot([], [], "o", color=color,
                         label=f"{label}: no decay (|rate| <= {worst:.3f}/s)")
    ax_left.set_xscale("log")
    ax_left.set_yscale("log" if args.log else "linear")
    ax_left.axhline(1, color="gray", lw=0.8, ls="--")
    ax_left.set_xlabel("substeps per 1/30 s frame")
    ax_left.set_ylabel(f"energy left after {left_at:g} s,  E / E(0)")
    ax_left.grid(True, alpha=0.25, which="both")
    ax_left.legend(fontsize=7.5, loc="best", framealpha=0.85)
    ax_rate.set_xlabel("time step h (s)")
    ax_rate.set_ylabel("late-time decay rate  -d ln E / dt   (1/s)")
    ax_rate.grid(True, alpha=0.25, which="both")
    ax_rate.legend(fontsize=7.5, loc="best", framealpha=0.85)
    if args.title:
        fig.suptitle(textwrap.fill(args.title, 120), fontsize=9.5)
    fig.tight_layout()
    with open(args.out_prefix + ".csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["series", "substeps", "h", "stable", "failure", f"energy_left_at_{left_at:g}s",
                    "late_decay_rate_per_s"])
        w.writerows(out_rows)
    save(fig, args.out_prefix)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="mode", required=True)
    for name in ("breakdown", "total"):
        p = sub.add_parser(name)
        p.add_argument("out_prefix")
        p.add_argument("--run", action="append", required=True)
        p.add_argument("--seconds", type=float, default=3.0)
        p.add_argument("--title", default="")
        if name == "total":
            p.add_argument("--log", action="store_true")
            p.add_argument("--kinetic", action="store_true")
            p.add_argument("--ymin", type=float, default=None)
            p.add_argument("--ymax", type=float, default=None)
            p.add_argument("--ref", action="append", default=[],
                           help='"VALUE|text": a dotted reference line at E/E0 = VALUE')
    p = sub.add_parser("sweep")
    p.add_argument("out_prefix")
    p.add_argument("--series", action="append", required=True)
    p.add_argument("--substeps", type=int, nargs="+", required=True)
    p.add_argument("--seconds", type=float, default=1.0)
    p.add_argument("--left-at", type=float, default=None,
                   help="time (s) for the energy-left panel (default: --seconds)")
    p.add_argument("--log", action="store_true", help="log axis for energy left")
    p.add_argument("--floor", type=float, default=1e-3, help="where unstable runs are marked")
    p.add_argument("--min-rate", type=float, default=0.05,
                   help="decay rates below this (1/s) are treated as no decay")
    p.add_argument("--fit-max-left", type=float, default=0.1,
                   help="fit only runs with E(T)/E(0) below this (slowest mode dominates)")
    p.add_argument("--fit-floor", type=float, default=1e-4,
                   help="leave points below this fraction of E(0) out of the rate fit")
    p.add_argument("--title", default="")
    args = ap.parse_args()
    os.makedirs(os.path.dirname(os.path.abspath(args.out_prefix)), exist_ok=True)
    {"breakdown": cmd_breakdown, "total": cmd_total, "sweep": cmd_sweep}[args.mode](args)


if __name__ == "__main__":
    main()
