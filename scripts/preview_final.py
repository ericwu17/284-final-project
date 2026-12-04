#!/usr/bin/env python3
"""Quick look at the final sequences before the full render (Stage F1).

For each final scene (out/sim/final/<seq>/frames, from
`scripts/render_final.sh export`):
  1. camera: asks the path tracer for the camera it uses at the final size,
     960x540 (`pathtracer -C`; it aims at the scene's bounding box and scales
     the field of view with the output size). The preview reuses that camera
     (`-c`) at a lower resolution, so the framing is identical: a ray's
     direction depends only on the field of view.
  2. render: every frame at the preview settings (default 480x270, 16 spp,
     -l 4 -m 8; the final is 960x540, 64 spp), into
     out/render/preview/<seq>/render/ (resumable).
  3. wire: the simulated surface mesh of every frame projected with the same
     camera at 960x540: front-facing triangle edges bright, back-facing ones
     dim, the plate as a box. out/render/preview/<seq>/wire/.
  4. encode: one video per scenario, out/render/preview/<drop|shake>.mp4,
     1920x1080: render (left) and wireframe (right), mass-spring (top) and
     XPBD (bottom), plus a contact sheet <drop|shake>_sheet.png of 6 frames.

Usage:
  scripts/preview_final.py [--spp 16] [--res 480 270] [--stride 1] [--threads 10]
                           [--only camera,render,wire,encode] [--overlay FRAME]
--overlay FRAME also writes out/render/preview/<seq>_overlay_FRAME.png: the
front-facing wireframe over the render, to check that they line up.
"""
import argparse
import glob
import os
import re
import subprocess
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PATHTRACER = os.path.join(ROOT, "build", "pathtracer")
SEQS = {"drop": ["final_drop_ms", "final_drop_xpbd"], "shake": ["final_shake_ms", "final_shake_xpbd"]}
LABEL = {"ms": "mass-spring", "xpbd": "XPBD"}
FINAL_W, FINAL_H = 960, 540
SIM_TO_WORLD = 6.0  # dae/jello/template*.dae: the sim node maps meters to box units (x6)


def font(size):
    for path in ("/System/Library/Fonts/Helvetica.ttc", "/Library/Fonts/Arial.ttf"):
        if os.path.exists(path):
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


# ---------------------------------------------------------------- camera

def dump_camera(dae, path):
    subprocess.run([PATHTRACER, "-r", str(FINAL_W), str(FINAL_H), "-C", path, dae],
                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def read_camera(path):
    with open(path) as fh:
        lines = [l.split() for l in fh.read().strip().splitlines()]
    hfov, vfov = float(lines[0][0]), float(lines[0][1])
    pos = np.array([float(v) for v in lines[1][:3]])
    c2w = np.array([float(v) for v in lines[3]]).reshape(3, 3)
    return {"hfov": hfov, "vfov": vfov, "pos": pos, "c2w": c2w, "lines": lines}


def write_low_res_camera(cam, w, h, path):
    lines = [list(l) for l in cam["lines"]]
    dist = float(lines[4][2]) * w / FINAL_W
    lines[4] = [str(w), str(h), repr(dist)]
    with open(path, "w") as fh:
        fh.write("\n".join(" ".join(l) for l in lines) + "\n")


def project(cam, pts_world, w=FINAL_W, h=FINAL_H):
    """Pixel coordinates (x right, y down) and depth, as Camera::generate_ray
    inverted: camera space p = c2w^T (x - pos), sensor (p.x, p.y) / -p.z over
    tan(fov / 2), image row 0 at the top."""
    p = (pts_world - cam["pos"]) @ cam["c2w"]  # rows: c2w^T (x - pos)
    depth = -p[:, 2]
    th = np.tan(np.radians(cam["hfov"]) / 2)
    tv = np.tan(np.radians(cam["vfov"]) / 2)
    sx = p[:, 0] / depth / th
    sy = p[:, 1] / depth / tv
    return np.stack([(sx + 1) / 2 * w, (1 - (sy + 1) / 2) * h], 1), depth


# ---------------------------------------------------------------- frames

def read_frame(dae):
    with open(dae) as fh:
        text = fh.read()
    geo = text[text.index('<geometry id="jello-mesh"'):]
    pos = np.array(re.search(r'<float_array id="jello-mesh-positions-array"[^>]*>([^<]*)<', geo).group(1).split(),
                   float).reshape(-1, 3)
    tris = np.array(re.search(r"<p>([^<]*)</p>", geo).group(1).split(), int).reshape(-1, 3)
    plate = None
    m = re.search(r'<node id="plate".*?<matrix sid="transform">([^<]*)</matrix>', text, re.S)
    if m and "{{" not in m.group(1):
        plate = np.array(m.group(1).split(), float).reshape(4, 4)
    return pos, tris, plate


def draw_wire(cam, dae, img=None, front_only=False, color=(235, 235, 235), back=(90, 90, 110), width=1):
    pos, tris, plate = read_frame(dae)
    if img is None:
        img = Image.new("RGB", (FINAL_W, FINAL_H), (18, 18, 24))
    d = ImageDraw.Draw(img)
    if plate is not None:
        corners = np.array([[x, y, z, 1] for x in (-.5, .5) for y in (-.5, .5) for z in (-.5, .5)]) @ plate.T
        px, _ = project(cam, SIM_TO_WORLD * corners[:, :3])
        for a in range(8):
            for b in range(a + 1, 8):
                if bin(a ^ b).count("1") == 1:
                    d.line([tuple(px[a]), tuple(px[b])], fill=(150, 120, 80), width=1)
    world = SIM_TO_WORLD * pos
    px, _ = project(cam, world)
    a, b, c = world[tris[:, 0]], world[tris[:, 1]], world[tris[:, 2]]
    normal = np.cross(b - a, c - a)
    facing = np.einsum("ij,ij->i", normal, cam["pos"] - (a + b + c) / 3) > 0
    edges = {}
    for t, f in zip(tris, facing):
        for i, j in ((t[0], t[1]), (t[1], t[2]), (t[2], t[0])):
            key = (min(i, j), max(i, j))
            edges[key] = edges.get(key, False) or bool(f)
    if not front_only:
        for (i, j), f in edges.items():
            if not f:
                d.line([tuple(px[i]), tuple(px[j])], fill=back, width=1)
    for (i, j), f in edges.items():
        if f:
            d.line([tuple(px[i]), tuple(px[j])], fill=color, width=width)
    return img


# ---------------------------------------------------------------- main

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--spp", type=int, default=16)
    ap.add_argument("--res", type=int, nargs=2, default=[480, 270])
    ap.add_argument("--stride", type=int, default=1)
    ap.add_argument("--threads", type=int, default=10)
    ap.add_argument("--only", default="camera,render,wire,encode")
    ap.add_argument("--overlay", type=int, default=None)
    args = ap.parse_args()
    stages = set(args.only.split(","))
    out_root = os.path.join(ROOT, "out", "render", "preview")
    w, h = args.res

    for scenario, seqs in SEQS.items():
        for seq in seqs:
            frames_dir = os.path.join(ROOT, "out", "sim", "final", seq, "frames")
            daes = sorted(glob.glob(os.path.join(frames_dir, "frame_*.dae")))
            if not daes:
                sys.exit(f"no frames in {frames_dir}: run scripts/render_final.sh export first")
            base = os.path.join(out_root, seq)
            os.makedirs(base, exist_ok=True)
            cam_path, low_path = os.path.join(base, "camera_960x540.txt"), os.path.join(base, f"camera_{w}x{h}.txt")
            if "camera" in stages or not os.path.exists(cam_path):
                dump_camera(daes[0], cam_path)
                dump_camera(daes[-1], cam_path + ".last")
                if read_camera(cam_path)["lines"] != read_camera(cam_path + ".last")["lines"]:
                    sys.exit(f"{seq}: the camera changes between frames; preview framing would drift")
                os.remove(cam_path + ".last")
            cam = read_camera(cam_path)
            write_low_res_camera(cam, w, h, low_path)

            if "render" in stages:
                subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "render_sequence.py"), frames_dir,
                                os.path.join(base, "render"), "--stride", str(args.stride), "--",
                                "-t", str(args.threads), "-s", str(args.spp), "-l", "4", "-m", "8",
                                "-r", str(w), str(h), "-c", low_path], check=True)
            if "wire" in stages:
                os.makedirs(os.path.join(base, "wire"), exist_ok=True)
                for dae in daes[::args.stride]:
                    n = re.search(r"frame_(\d+)\.dae$", dae).group(1)
                    out = os.path.join(base, "wire", f"frame_{n}.png")
                    if not os.path.exists(out):
                        draw_wire(cam, dae).save(out)
                print(f"{seq}: wireframes in {os.path.join(base, 'wire')}", flush=True)
            if args.overlay is not None:
                r = Image.open(os.path.join(base, "render", f"frame_{args.overlay:04d}.png")).convert("RGB")
                r = r.resize((FINAL_W, FINAL_H), Image.LANCZOS)
                draw_wire(cam, daes[args.overlay], img=r, front_only=True, color=(0, 255, 255)).save(
                    os.path.join(out_root, f"{seq}_overlay_{args.overlay:04d}.png"))

        if "encode" in stages:
            grid_dir = os.path.join(out_root, f"{scenario}_grid")
            os.makedirs(grid_dir, exist_ok=True)
            frames = sorted(int(re.search(r"frame_(\d+)", f).group(1))
                            for f in glob.glob(os.path.join(out_root, seqs[0], "render", "frame_*.png")))
            fnt, small = font(26), font(18)
            for k, f in enumerate(frames):
                grid = Image.new("RGB", (2 * FINAL_W, 2 * FINAL_H))
                for row, seq in enumerate(seqs):
                    r = Image.open(os.path.join(out_root, seq, "render", f"frame_{f:04d}.png")).convert("RGB")
                    grid.paste(r.resize((FINAL_W, FINAL_H), Image.LANCZOS), (0, row * FINAL_H))
                    grid.paste(Image.open(os.path.join(out_root, seq, "wire", f"frame_{f:04d}.png")),
                               (FINAL_W, row * FINAL_H))
                    d = ImageDraw.Draw(grid)
                    lab = LABEL[seq.rsplit("_", 1)[1]]
                    for x0, txt in ((0, f"{lab}: preview render ({w}x{h}, {args.spp} spp)"),
                                    (FINAL_W, f"{lab}: simulated surface mesh")):
                        d.text((x0 + 14, row * FINAL_H + 10), txt, font=fnt, fill=(255, 255, 255),
                               stroke_width=3, stroke_fill=(0, 0, 0))
                d.text((14, 2 * FINAL_H - 34), f"{scenario}   t = {f / 30:.2f} s   (frame {f})", font=small,
                       fill=(255, 255, 255), stroke_width=2, stroke_fill=(0, 0, 0))
                grid.save(os.path.join(grid_dir, f"{k:04d}.png"))
            fps = 30 / args.stride
            mp4 = os.path.join(out_root, f"{scenario}.mp4")
            subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-framerate", f"{fps:g}",
                            "-i", os.path.join(grid_dir, "%04d.png"), "-c:v", "libx264", "-crf", "20",
                            "-pix_fmt", "yuv420p", "-movflags", "+faststart", mp4], check=True)
            picks = [frames[int(i)] for i in np.linspace(0, len(frames) - 1, 6)]
            if scenario == "drop":
                picks = [f for f in (0, 5, 8, 14, 30, 120) if f in frames] or picks
            else:
                picks = [f for f in (30, 52, 62, 74, 90, 120) if f in frames] or picks
            tiles = []
            for f in picks:
                k = frames.index(f)
                tiles.append(Image.open(os.path.join(grid_dir, f"{k:04d}.png")).resize((FINAL_W, FINAL_H)))
            sheet = Image.new("RGB", (3 * FINAL_W, 2 * FINAL_H))
            for i, t in enumerate(tiles):
                sheet.paste(t, ((i % 3) * FINAL_W, (i // 3) * FINAL_H))
            sheet.save(os.path.join(out_root, f"{scenario}_sheet.png"))
            print(f"wrote {mp4} and {scenario}_sheet.png", flush=True)


if __name__ == "__main__":
    main()
