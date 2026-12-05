#!/usr/bin/env python3
"""Figures for the final paper that are built from renders and simulation output.

  teaser    real video vs. simulation filmstrip (Stage K2): columns are moments
            around the plate push; rows are the stabilized video, the mass-spring
            render, and the video with the mass-spring outline drawn over it.
            -> K2-01_real-vs-sim-filmstrip.png
  final     filmstrip of the final drop and shake renders (Stage F1), mass-spring
            and XPBD rows. -> F1-01_final-filmstrip.png
  mesh      the calibration frustum's tet mesh: top face triangulation and a
            wireframe from the fitted camera. -> K1-05_cylinder-mesh.pdf

Each figure uses the final-quality renders when every frame it needs exists, and
the preview renders otherwise (the file name then gets a _preview suffix so a
draft paper cannot silently ship them).

Usage: scripts/paper_figures.py OUT_DIR [teaser] [final] [mesh]   (default: all)
"""
import os
import sys

import numpy as np
from PIL import Image, ImageDraw

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import real_vs_sim as rvs  # noqa: E402
from preview_final import font, read_frame  # noqa: E402


def rendered(path_fn, frames):
    return all(os.path.exists(path_fn(f)) for f in frames)


def strip(rows, labels, col_titles, tile_w, gap=6, label_w=150, title_h=40):
    """rows: list of lists of equally sized PIL images."""
    th = rows[0][0].height * tile_w // rows[0][0].width
    n = len(rows[0])
    W = label_w + n * tile_w + (n - 1) * gap
    H = title_h + len(rows) * th + (len(rows) - 1) * gap
    sheet = Image.new("RGB", (W, H), (255, 255, 255))
    d = ImageDraw.Draw(sheet)
    f = font(26)
    for j, t in enumerate(col_titles):
        x = label_w + j * (tile_w + gap) + tile_w // 2
        d.text((x, title_h // 2), t, font=f, fill=(0, 0, 0), anchor="mm")
    for i, (row, lab) in enumerate(zip(rows, labels)):
        y = title_h + i * (th + gap)
        for j, im in enumerate(row):
            sheet.paste(im.resize((tile_w, th), Image.LANCZOS), (label_w + j * (tile_w + gap), y))
        for k, line in enumerate(lab.split("\n")):
            d.text((label_w - 12, y + th // 2 + (k - (lab.count("\n")) / 2) * 30), line, font=f,
                   fill=(0, 0, 0), anchor="rm")
    return sheet


# ---------------------------------------------------------------- teaser

def teaser(out_dir):
    t = rvs.timing()
    cam = rvs.load_camera()
    sh = rvs.shake()
    # Sim frames: at rest, mid-push, the first three sway extremes after the push, and 2 s later.
    sim_frames = [50, 63, 67, 71, 75, 120]
    quality = "final" if rendered(lambda s: os.path.join(rvs.render_dir("final", "ms"), "frame_%04d.png" % s),
                                  sim_frames) else "preview"
    vids = {s + t["n_off"]: None for s in sim_frames}
    lo, hi = min(vids), max(vids)
    for k, img in rvs.video_frames(lo, hi):
        if k in vids:
            vids[k] = rvs.real_panel(img, cam, sh[k])
    # Crop every tile to the jello's extent over these frames (plus a margin).
    boxes = []
    meshes = {}
    for s in sim_frames:
        pos, tris, _ = read_frame(os.path.join(rvs.sim_dir("ms"), "frames", "frame_%04d.dae" % s))
        meshes[s] = (pos, tris)
        boxes.append(rvs.to_panel(cam, pos))
    allpx = np.vstack(boxes)
    x0, y0 = allpx.min(0) - [70, 70]
    x1, y1 = allpx.max(0) + [70, 50]
    box = tuple(int(round(v)) for v in (x0, y0, x1, y1))
    real_row, sim_row, over_row, titles = [], [], [], []
    for s in sim_frames:
        k = s + t["n_off"]
        real = vids[k]
        rend = Image.open(os.path.join(rvs.render_dir(quality, "ms"), "frame_%04d.png" % s)).convert("RGB")
        rend = rend.resize((rvs.PANEL_W, rvs.PANEL_H), Image.BICUBIC)
        over = real.copy()
        pos, tris = meshes[s]
        rvs.draw_outline(ImageDraw.Draw(over), rvs.to_panel(cam, pos), tris, pos, cam["pos"], (0, 255, 255), 4)
        real_row.append(real.crop(box))
        sim_row.append(rend.crop(box))
        over_row.append(over.crop(box))
        titles.append("%+.2f s" % ((k - t["v_push"]) / rvs.FPS_V))
    sheet = strip([real_row, sim_row, over_row], ["video", "simulation\n(mass-spring)", "video +\nsim. outline"],
                  titles, tile_w=420, label_w=230)
    name = "K2-01_real-vs-sim-filmstrip%s.png" % ("" if quality == "final" else "_preview")
    sheet.save(os.path.join(out_dir, name))
    print("wrote", name)


# ---------------------------------------------------------------- final renders

FINAL_FRAMES = {"drop": [3, 5, 8, 14, 30, 60], "shake": [30, 50, 62, 74, 90, 120]}
# Crop (fractions of the frame): the drop needs room above the block for the fall.
FINAL_CROP = {"drop": (0.22, 0.10, 0.78, 0.98), "shake": (0.22, 0.30, 0.78, 0.98)}


def final(out_dir):
    def final_png(seq, f):
        return os.path.join(ROOT, "out", "render", "final", seq, "frame_%04d.png" % f)

    def preview_png(seq, f):
        return os.path.join(ROOT, "out", "render", "preview", seq, "render", "frame_%04d.png" % f)

    seqs = [("final_drop_ms", "drop"), ("final_drop_xpbd", "drop"), ("final_shake_ms", "shake"),
            ("final_shake_xpbd", "shake")]
    use_final = all(rendered(lambda f: final_png(seq, f), FINAL_FRAMES[sc]) for seq, sc in seqs)
    src = final_png if use_final else preview_png
    rows, labels = [], []
    for seq, sc in seqs:
        row = []
        for f in FINAL_FRAMES[sc]:
            im = Image.open(src(seq, f)).convert("RGB")
            w, h = im.size
            c = FINAL_CROP[sc]
            row.append(im.crop((int(c[0] * w), int(c[1] * h), int(c[2] * w), int(c[3] * h))))
        rows.append(row)
        labels.append("%s\n%s" % (sc, "mass-spring" if seq.endswith("_ms") else "XPBD"))
    # Two blocks of columns with their own times: drop frames on top, shake below.
    tops = ["%.2f s" % (f / 30) for f in FINAL_FRAMES["drop"]]
    bottoms = ["%.2f s" % (f / 30) for f in FINAL_FRAMES["shake"]]
    a = strip(rows[:2], labels[:2], tops, tile_w=420, label_w=230)
    b = strip(rows[2:], labels[2:], bottoms, tile_w=420, label_w=230)
    sheet = Image.new("RGB", (a.width, a.height + b.height + 10), (255, 255, 255))
    sheet.paste(a, (0, 0))
    sheet.paste(b, (0, a.height + 10))
    name = "F1-01_final-filmstrip%s.png" % ("" if use_final else "_preview")
    sheet.save(os.path.join(out_dir, name))
    print("wrote", name)


# ---------------------------------------------------------------- mesh

def mesh(out_dir):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    pos, tris, _ = read_frame(os.path.join(rvs.sim_dir("ms"), "frames", "frame_0000.dae"))
    top = pos[:, 1] > pos[:, 1].max() - 1e-9
    top_tris = tris[top[tris].all(1)]
    cam = rvs.load_camera()
    fig, ax = plt.subplots(1, 2, figsize=(7.0, 2.9), gridspec_kw=dict(width_ratios=[1, 1.35]))
    a = ax[0]
    for t in top_tris:
        p = pos[list(t) + [t[0]]] * 100
        a.plot(p[:, 0], -p[:, 2], color="0.2", lw=0.6)
    a.set_aspect("equal")
    a.set_title("(a) top face: 5 rings, 150 triangles", fontsize=9)
    a.set_xlabel("x (cm)", fontsize=8)
    a.set_ylabel("z (cm)", fontsize=8)
    a.tick_params(labelsize=7)
    b = ax[1]
    px = rvs.project(cam["pos"], cam["R"], cam["focal_px_1920"], pos, rvs.VW / 2, rvs.VH / 2)
    a_, b_, c_ = pos[tris[:, 0]], pos[tris[:, 1]], pos[tris[:, 2]]
    n = np.cross(b_ - a_, c_ - a_)
    facing = np.einsum("ij,ij->i", n, cam["pos"] - (a_ + b_ + c_) / 3) > 0
    edges = {}
    for tt, f in zip(tris, facing):
        for i, j in ((tt[0], tt[1]), (tt[1], tt[2]), (tt[2], tt[0])):
            key = (min(i, j), max(i, j))
            edges[key] = edges.get(key, False) or bool(f)
    for (i, j), f in sorted(edges.items(), key=lambda e: e[1]):
        b.plot(px[[i, j], 0], -px[[i, j], 1], color="0.15" if f else "0.75", lw=0.6 if f else 0.4)
    b.set_aspect("equal")
    b.axis("off")
    b.set_title("(b) frustum, 8 layers (819 vertices, 3,600 tets)", fontsize=9)
    fig.tight_layout()
    name = "K1-05_cylinder-mesh.pdf"
    fig.savefig(os.path.join(out_dir, name))
    print("wrote", name)


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    out_dir = sys.argv[1]
    which = sys.argv[2:] or ["teaser", "final", "mesh"]
    os.makedirs(out_dir, exist_ok=True)
    for w in which:
        {"teaser": teaser, "final": final, "mesh": mesh}[w](out_dir)


if __name__ == "__main__":
    main()
