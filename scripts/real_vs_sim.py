#!/usr/bin/env python3
"""Side-by-side of the real jello video and the calibrated simulation (Stage K2).

The simulation is the K1 calibration scene (scene/jello/calib_{ms,xpbd}.json:
frustum glued to a plate that is pushed sideways once) with the material
scripts/calibrate.py fitted to the video (media/K1_calibration/K1-03_fit.json).
It is rendered from a camera fitted to the phone's, so both panels show the
jello at the same size, from the same angle, at the same moment.

Stages (default: all):
  export   simulate each solver for 7.6 s with the plate push timed so sim frame
           s lines up with video frame s + N_OFF exactly (both 30 fps, to 0.1%),
           and write one .dae per frame (template: dae/jello/template.dae with a
           white plate and the jello's absorption doubled for its smaller size).
  camera   fit a pinhole camera (distance, elevation, focal length, pan, tilt,
           roll) to video frame 0: the simulated jello's silhouette (settled,
           before the push) against the real jello's red pixels below the cups
           behind it, plus the top face's ellipse measured by
           scripts/track_real_jello.py. Writes camera.json, the path tracer
           camera for the panel, and fitcheck.png.
  render   path trace the clip's frames with that camera (render_sequence.py,
           resumable).
  compose  real_vs_<solver>.mp4 (1920x1080: stabilized crop of the video | render),
           real_vs_<solver>_quarter_speed.mp4, and overlay.mp4 (the video with the
           mass-spring and XPBD outlines drawn over it).

Clip: 0.5 s before the push to 5.5 s after it (181 frames).
Quality: preview = 480x540 renders at 16 spp (upscaled 2x in the video), ~6 s a frame,
         final   = 960x1080 at 64 spp, ~95 s a frame: ~4.7 h per solver on one laptop.
Splitting across machines: on each, run export (deterministic) and copy
out/real_vs_sim/camera.json over from this machine (the camera fit needs the
tracking frames in out/calib/frames), then
  scripts/real_vs_sim.py render --quality final --stride 4 --offset k      # k = 0..3
copy the PNGs into out/real_vs_sim/render/final/<solver>/ on one machine, and compose there.

Usage: scripts/real_vs_sim.py [all|export|camera|render|compose] [--quality preview|final]
                              [--solvers ms xpbd] [--threads N] [--stride N --offset K]
"""
import argparse
import csv
import json
import math
import os
import subprocess
import sys

import numpy as np
from PIL import Image, ImageDraw
from scipy.optimize import minimize

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
from preview_final import font, read_frame  # noqa: E402

VIDEO = os.path.join(ROOT, "ref", "real_jello.MOV")
K1 = os.path.join(ROOT, "media", "K1_calibration")
OUT = os.path.join(ROOT, "out", "real_vs_sim")
JELLOSIM = os.path.join(ROOT, "build", "jellosim")
FPS_V = 30000 / 1001             # video
FPS_S = 30.0                     # jellosim output
VW, VH = 1920, 1080              # video frame
SIM_TO_WORLD = 6.0               # dae/jello/template*.dae: meters -> box units
PANEL_W, PANEL_H = 960, 1080     # each half of the 1920x1080 video
CROP_W, CROP_H = 912, 1026       # video crop per panel (27 px margin for the stabilization)
JELLO_CENTER = np.array([0.0, 0.03, 0.0])  # plate top (0.01) + half the height
QUALITY = {"preview": dict(w=480, h=540, spp=16), "final": dict(w=960, h=1080, spp=64)}
SOLVERS = {"ms": ("mass", "mass-spring"), "xpbd": ("XPBD", "XPBD")}

# Measured on the 960x540 tracking frames (scripts/track_real_jello.py, frame 0):
# the top face is an ellipse 219 x 52 px centered on row 184.
TOP_W, TOP_CY, TOP_H = 219.0, 184.0, 52.0
FIT_ROW0 = 215                   # below this the Jell-O cups behind are red too
FIT_COLS = (200, 650)


# ---------------------------------------------------------------- timing

def timing():
    real = json.load(open(os.path.join(K1, "K1-02_real-sway.json")))
    v_push = real["plate_step"]["start_s"] * FPS_V      # video frame of the push (fractional)
    n_off = int(round(v_push - 2.0 * FPS_S))            # ~2 s of settling before the push in the sim
    s_push = (v_push - n_off) / FPS_S                   # sim push time: same fractional frame
    k0 = int(math.floor(v_push)) - 15
    return dict(v_push=v_push, n_off=n_off, s_push=s_push, k0=k0, k1=k0 + 180)


def fitted():
    fit = json.load(open(os.path.join(K1, "K1-03_fit.json")))["solvers"]
    out = {}
    for key, (match, label) in SOLVERS.items():
        name = next(n for n in fit if match in n)
        out[key] = dict(fit[name], label=label)
    return out


# ---------------------------------------------------------------- export

def make_template(path):
    text = open(os.path.join(ROOT, "dae", "jello", "template.dae")).read()
    for old, new in (("<sigma_a>0.5 6 8</sigma_a>", "<sigma_a>2 18 20</sigma_a>"),
                     ('<color sid="diffuse">0.35 0.4 0.5 1</color>', '<color sid="diffuse">0.72 0.69 0.62 1</color>')):
        assert text.count(old) == 1, old
        text = text.replace(old, new)
    with open(path, "w") as fh:
        fh.write(text)


def sim_dir(solver):
    return os.path.join(OUT, "sim", solver)


def do_export(solvers):
    t = timing()
    fit = fitted()
    tmpl = os.path.join(OUT, "template.dae")
    os.makedirs(OUT, exist_ok=True)
    make_template(tmpl)
    seconds = (t["k1"] - t["n_off"] + 3) / FPS_S
    for s in solvers:
        d = sim_dir(s)
        last = os.path.join(d, "frames", "frame_%04d.dae" % (t["k1"] - t["n_off"]))
        if os.path.exists(last):
            continue
        f = fit[s]
        cmd = [JELLOSIM, "--run", os.path.join(ROOT, f["scene"]), "--seconds", "%.4f" % seconds,
               "--set", "%s.edge_modulus=%r" % (f["prefix"], float(f["edge_modulus"])),
               "--set", "%s.edge_viscosity=%r" % (f["prefix"], float(f["edge_viscosity"])),
               "--set", "plate.shake.start=%r" % t["s_push"],
               "--export", os.path.join(d, "frames"), "--template", tmpl,
               "--out", d, "--label", "real_vs_sim " + f["label"], "--quiet"]
        print("exporting", s, flush=True)
        subprocess.run(cmd, check=True)


# ---------------------------------------------------------------- camera

def camera_from(p):
    """p = (distance m, elevation deg, focal px at 960x540, pan, tilt, roll deg)."""
    d, elev, f, pan, tilt, roll = p
    e = math.radians(elev)
    pos = JELLO_CENTER + d * np.array([0.0, math.sin(e), math.cos(e)])
    fwd = (JELLO_CENTER - pos) / d
    right = np.cross(fwd, [0, 1, 0])
    right /= np.linalg.norm(right)
    up = np.cross(right, fwd)
    R = np.stack([right, up, -fwd], 1)   # columns: right, up, back (Camera::c2w)
    R = R @ rot([0, 1, 0], math.radians(pan)) @ rot([1, 0, 0], math.radians(tilt)) @ rot([0, 0, 1], math.radians(roll))
    return pos, R, f


def rot(axis, a):
    x, y, z = axis
    c, s = math.cos(a), math.sin(a)
    K = np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]], float)
    return np.eye(3) + s * K + (1 - c) * K @ K


def project(pos, R, f, pts, cx, cy):
    p = (pts - pos) @ R
    depth = -p[:, 2]
    return np.stack([cx + f * p[:, 0] / depth, cy - f * p[:, 1] / depth], 1)


def silhouette_mask(px, tris, size):
    img = Image.new("L", size, 0)
    d = ImageDraw.Draw(img)
    for t in tris:
        d.polygon([tuple(px[i]) for i in t], fill=1)
    return np.asarray(img, bool)


def do_camera():
    t = timing()
    frame0 = np.asarray(Image.open(os.path.join(ROOT, "out", "calib", "frames", "f0001.png")).convert("RGB"), float)
    real = (frame0[..., 0] - frame0[..., 1]) > 80
    roi = np.zeros_like(real)
    roi[FIT_ROW0:, FIT_COLS[0]:FIT_COLS[1]] = True
    real &= roi
    # Settled jello, a few frames before the push.
    pos, tris, _ = read_frame(os.path.join(sim_dir("ms"), "frames", "frame_%04d.dae" % (int(t["s_push"] * FPS_S) - 10)))
    rest, _, _ = read_frame(os.path.join(sim_dir("ms"), "frames", "frame_0000.dae"))
    top = pos[rest[:, 1] > rest[:, 1].max() - 1e-6]   # top face, picked before it sags

    def loss(p):
        cam_pos, R, f = camera_from(p)
        px = project(cam_pos, R, f, pos, 480, 270)
        sim = silhouette_mask(px, tris, (960, 540)) & roi
        iou = (sim & real).sum() / max(1, (sim | real).sum())
        tp = project(cam_pos, R, f, top, 480, 270)
        lm = [(tp[:, 0].max() - tp[:, 0].min()) - TOP_W,
              0.5 * (tp[:, 1].max() + tp[:, 1].min()) - TOP_CY,
              (tp[:, 1].max() - tp[:, 1].min()) - TOP_H]
        return (1 - iou) + 0.002 * float(np.dot(lm, lm))

    # Distance and focal length trade off against each other, constrained only by
    # perspective (the top face vs the base); a scan of the distance has a shallow
    # minimum near 40 cm (IoU 0.960 at 30 cm, 0.964 at 40, 0.961 at 60), so start
    # around there, pointed at the jello's image position.
    best = None
    for d0, e0 in ((0.3, 17), (0.4, 16), (0.55, 15)):
        p0 = np.array([d0, e0, d0 * 4580, 0, 0, 0])
        cam_pos, R, f = camera_from(p0)
        c = project(cam_pos, R, f, JELLO_CENTER[None], 480, 270)[0]
        # The real jello's center is near (397, 273); +pan turns the camera left, +tilt up.
        p0[3] = math.degrees(math.atan((397 - c[0]) / f))
        p0[4] = math.degrees(math.atan((273 - c[1]) / f))
        simplex = np.vstack([p0, p0 + np.diag([0.03, 3, 0.15 * p0[2], 1, 1, 1])])
        r = minimize(loss, p0, method="Nelder-Mead",
                     options=dict(xatol=1e-4, fatol=1e-6, maxiter=4000, initial_simplex=simplex))
        print("  start d=%.2f e=%d: loss %.4f  d=%.3f m elev=%.1f f=%.0f pan=%.2f tilt=%.2f roll=%.2f"
              % (d0, e0, r.fun, *r.x), flush=True)
        if best is None or r.fun < best.fun:
            best = r
    p = best.x
    cam_pos, R, f = camera_from(p)
    px = project(cam_pos, R, f, pos, 480, 270)
    sim = silhouette_mask(px, tris, (960, 540)) & roi
    iou = (sim & real).sum() / (sim | real).sum()
    hfov = 2 * math.degrees(math.atan(480 / f))

    # Crop: centered between the jello at rest and after the push (sim plate amplitude).
    real_json = json.load(open(os.path.join(K1, "K1-02_real-sway.json")))
    amp = real_json["plate_step"]["amplitude_m"]
    base = np.array([[0, 0.01, 0], [amp, 0.01, 0]])
    bx = project(cam_pos, R, 2 * f, base, VW / 2, VH / 2)[:, 0]
    xc = float(np.clip(round(bx.mean()), CROP_W / 2 + 27, VW - CROP_W / 2 - 27))

    cam = dict(params=dict(zip(["distance_m", "elevation_deg", "focal_px_960", "pan_deg", "tilt_deg", "roll_deg"],
                               [float(v) for v in p])),
               loss=float(best.fun), iou=float(iou), hfov_deg_video=hfov,
               pos=cam_pos.tolist(), R=R.tolist(), focal_px_1920=2 * float(p[2]),
               crop=dict(xc=xc, yc=VH / 2, w=CROP_W, h=CROP_H), timing=t)
    json.dump(cam, open(os.path.join(OUT, "camera.json"), "w"), indent=1)
    print("camera: %.1f cm from the jello, %.1f deg up, horizontal fov %.1f deg, silhouette IoU %.3f"
          % (100 * p[0], p[1], hfov, iou))

    # Fit check: real frame 0, the fitted outline, the fit region.
    img = Image.open(os.path.join(ROOT, "out", "calib", "frames", "f0001.png")).convert("RGB")
    d = ImageDraw.Draw(img)
    draw_outline(d, px, tris, pos, cam_pos, (0, 255, 255), 2)
    d.rectangle([FIT_COLS[0], FIT_ROW0, FIT_COLS[1], 539], outline=(255, 255, 0))
    img.save(os.path.join(OUT, "fitcheck.png"))


def outline_edges(pos, tris, cam_pos):
    """Silhouette edges (one face toward the camera, one away) and front creases
    (> 35 deg between the faces: the rims of the top and bottom faces)."""
    a, b, c = pos[tris[:, 0]], pos[tris[:, 1]], pos[tris[:, 2]]
    n = np.cross(b - a, c - a)
    n /= np.linalg.norm(n, axis=1)[:, None]
    facing = np.einsum("ij,ij->i", n, cam_pos - (a + b + c) / 3) > 0
    faces = {}
    for k, t in enumerate(tris):
        for i, j in ((t[0], t[1]), (t[1], t[2]), (t[2], t[0])):
            faces.setdefault((min(i, j), max(i, j)), []).append(k)
    out = []
    for e, fs in faces.items():
        if len(fs) != 2:
            continue
        f0, f1 = fs
        if facing[f0] != facing[f1] or (facing[f0] and np.dot(n[f0], n[f1]) < math.cos(math.radians(35))):
            out.append(e)
    return out


def draw_outline(d, px, tris, pos, cam_pos, color, width):
    for i, j in outline_edges(pos, tris, cam_pos):
        d.line([tuple(px[i]), tuple(px[j])], fill=color, width=width)


def load_camera():
    cam = json.load(open(os.path.join(OUT, "camera.json")))
    cam["pos"] = np.array(cam["pos"])
    cam["R"] = np.array(cam["R"])
    return cam


def panel_camera(cam):
    """The fitted camera turned to the crop's center, with the crop's field of view."""
    f = cam["focal_px_1920"]
    c = cam["crop"]
    ray = cam["R"] @ np.array([(c["xc"] - VW / 2) / f, -(c["yc"] - VH / 2) / f, -1.0])
    fwd = ray / np.linalg.norm(ray)
    up0 = cam["R"][:, 1]
    right = np.cross(fwd, up0)
    right /= np.linalg.norm(right)
    up = np.cross(right, fwd)
    fp = f * PANEL_W / c["w"]          # focal length in panel pixels
    return np.stack([right, up, -fwd], 1), fp


def write_pt_camera(cam, w, h, path):
    R, fp = panel_camera(cam)
    hfov = 2 * math.degrees(math.atan(PANEL_W / 2 / fp))
    vfov = 2 * math.degrees(math.atan(PANEL_H / 2 / fp))
    pos = SIM_TO_WORLD * cam["pos"]
    target = SIM_TO_WORLD * JELLO_CENTER
    r = float(np.linalg.norm(pos - target))
    lines = ["%r %r %r 0.01 100" % (hfov, vfov, w / h),
             " ".join(repr(float(v)) for v in list(pos) + list(target)),
             "%r 0 %r %r %r" % (math.acos((pos - target)[1] / r), r, r / 10, r * 10),
             " ".join(repr(float(R[i, j])) for i in range(3) for j in range(3)),
             "%d %d %r" % (w, h, h / (2 * math.tan(math.radians(vfov) / 2))),
             "0 0"]
    with open(path, "w") as fh:
        fh.write("\n".join(lines) + "\n")


# ---------------------------------------------------------------- render

def render_dir(quality, solver):
    return os.path.join(OUT, "render", quality, solver)


def do_render(quality, solvers, threads, stride=1, offset=0):
    t = timing()
    q = QUALITY[quality]
    cam = load_camera()
    cpath = os.path.join(OUT, "camera_%dx%d.txt" % (q["w"], q["h"]))
    write_pt_camera(cam, q["w"], q["h"], cpath)
    for s in solvers:
        print("rendering", s, quality, flush=True)
        subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "render_sequence.py"),
                        os.path.join(sim_dir(s), "frames"), render_dir(quality, s),
                        "--start", str(t["k0"] - t["n_off"]), "--end", str(t["k1"] - t["n_off"]),
                        "--stride", str(stride), "--offset", str(offset), "--",
                        "-t", str(threads), "-s", str(q["spp"]), "-l", "4", "-m", "8",
                        "-r", str(q["w"]), str(q["h"]), "-c", cpath], check=True)


# ---------------------------------------------------------------- compose

def video_frames(k0, k1):
    """Full-resolution RGB frames k0..k1 of the video, decoded through a pipe."""
    proc = subprocess.Popen(["ffmpeg", "-v", "error", "-i", VIDEO, "-vf", "select='between(n,%d,%d)'" % (k0, k1),
                             "-fps_mode", "passthrough", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
    n = VW * VH * 3
    for k in range(k0, k1 + 1):
        buf = proc.stdout.read(n)
        if len(buf) < n:
            break
        yield k, Image.frombytes("RGB", (VW, VH), buf)
    proc.stdout.close()
    proc.wait()


def shake():
    rows = list(csv.DictReader(open(os.path.join(K1, "K1-02_real-sway.csv"))))
    # Tracked on 960x540 frames; content in frame k sits at frame-0 position + (dx, dy).
    return [(2 * float(r["camera_dx_px"]), 2 * float(r["camera_dy_px"])) for r in rows]


def real_panel(img, cam, d):
    c = cam["crop"]
    s = c["w"] / PANEL_W
    x0, y0 = c["xc"] - c["w"] / 2 + d[0], c["yc"] - c["h"] / 2 + d[1]
    return img.transform((PANEL_W, PANEL_H), Image.AFFINE, (s, 0, x0, 0, s, y0), resample=Image.BICUBIC)


def to_panel(cam, pts):
    """Sim points -> panel pixels of the stabilized crop."""
    c = cam["crop"]
    s = c["w"] / PANEL_W
    px = project(cam["pos"], cam["R"], cam["focal_px_1920"], pts, VW / 2, VH / 2)
    return np.stack([(px[:, 0] - (c["xc"] - c["w"] / 2)) / s, (px[:, 1] - (c["yc"] - c["h"] / 2)) / s], 1)


def label(img, text, xy, size=34):
    d = ImageDraw.Draw(img)
    f = font(size)
    x, y = xy
    box = d.textbbox((x, y), text, font=f)
    d.rectangle([box[0] - 8, box[1] - 6, box[2] + 8, box[3] + 6], fill=(0, 0, 0))
    d.text((x, y), text, font=f, fill=(255, 255, 255))


class Encoder:
    def __init__(self, path, fps):
        self.p = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
                                   "-s", "%dx%d" % (2 * PANEL_W, PANEL_H), "-framerate", str(fps), "-i", "-",
                                   "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
                                   path], stdin=subprocess.PIPE)

    def write(self, img):
        self.p.stdin.write(img.tobytes())

    def close(self):
        self.p.stdin.close()
        self.p.wait()


def do_compose(quality, solvers):
    t = timing()
    cam = load_camera()
    fit = fitted()
    sh = shake()
    vdir = os.path.join(OUT, quality)
    os.makedirs(vdir, exist_ok=True)
    enc = {}
    for s in solvers:
        enc[s] = (Encoder(os.path.join(vdir, "real_vs_%s.mp4" % s), 30),
                  Encoder(os.path.join(vdir, "real_vs_%s_quarter_speed.mp4" % s), 7.5))
    enc["overlay"] = (Encoder(os.path.join(vdir, "overlay.mp4"), 30),)
    colors = {"ms": (0, 255, 255), "xpbd": (255, 220, 0)}
    stills = {}
    done = 0
    for k, img in video_frames(t["k0"], t["k1"]):
        done += 1
        tt = (k - t["v_push"]) / FPS_V
        when = "t = %+.2f s from the push" % tt
        real = real_panel(img, cam, sh[k])
        over = [real.copy(), real.copy()]
        for i, s in enumerate(solvers):
            sim_k = k - t["n_off"]
            png = os.path.join(render_dir(quality, s), "frame_%04d.png" % sim_k)
            rend = Image.open(png).convert("RGB").resize((PANEL_W, PANEL_H), Image.BICUBIC)
            frame = Image.new("RGB", (2 * PANEL_W, PANEL_H))
            left = real.copy()
            label(left, "real jello (video)", (24, 20))
            label(rend, "simulation: %s" % fit[s]["label"], (24, 20))
            label(rend, "E = %.1f kPa, η = %.1f Pa·s" % (fit[s]["edge_modulus"] / 1000, fit[s]["edge_viscosity"]),
                  (24, 70), 26)
            frame.paste(left, (0, 0))
            frame.paste(rend, (PANEL_W, 0))
            label(frame, when, (24, PANEL_H - 60), 30)
            for e in enc[s]:
                e.write(frame)
            pos, tris, _ = read_frame(os.path.join(sim_dir(s), "frames", "frame_%04d.dae" % sim_k))
            px = to_panel(cam, pos)
            dd = ImageDraw.Draw(over[min(i, 1)])
            draw_outline(dd, px, tris, pos, cam["pos"], colors[s], 3)
            if k in (t["k0"] + 15 + 9, t["k0"] + 15 + 13):
                stills.setdefault(s, []).append(frame)
        ov = Image.new("RGB", (2 * PANEL_W, PANEL_H))
        for i, s in enumerate(solvers[:2]):
            label(over[i], "video + %s outline" % fit[s]["label"], (24, 20))
            ov.paste(over[i], (i * PANEL_W, 0))
        label(ov, when, (24, PANEL_H - 60), 30)
        enc["overlay"][0].write(ov)
    for v in enc.values():
        for e in v:
            e.close()
    if done != t["k1"] - t["k0"] + 1:
        sys.exit("decoded %d of %d video frames" % (done, t["k1"] - t["k0"] + 1))
    for s, frames in stills.items():
        sheet = Image.new("RGB", (2 * PANEL_W, 2 * PANEL_H))
        for i, fr in enumerate(frames):
            sheet.paste(fr, (0, i * PANEL_H))
        sheet.resize((PANEL_W, PANEL_H)).save(os.path.join(vdir, "real_vs_%s_stills.png" % s))
    print("wrote", vdir)


# ---------------------------------------------------------------- main

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("stage", nargs="?", default="all", choices=["all", "export", "camera", "render", "compose"])
    ap.add_argument("--quality", default="preview", choices=list(QUALITY))
    ap.add_argument("--solvers", nargs="+", default=["ms", "xpbd"], choices=list(SOLVERS))
    ap.add_argument("--threads", type=int, default=10)
    ap.add_argument("--stride", type=int, default=1, help="render every Nth frame (split across machines)")
    ap.add_argument("--offset", type=int, default=0, help="first frame of this machine's share, 0..stride-1")
    a = ap.parse_args()
    if a.stage in ("all", "export"):
        do_export(a.solvers)
    if a.stage in ("all", "camera"):
        do_camera()
    if a.stage in ("all", "render"):
        do_render(a.quality, a.solvers, a.threads, a.stride, a.offset)
    if a.stage in ("all", "compose"):
        do_compose(a.quality, a.solvers)


if __name__ == "__main__":
    main()
