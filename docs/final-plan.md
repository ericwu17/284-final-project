# Final Plan: Fri Dec 4 to Tue Dec 8

What is left before the final submission and the presentation. The requirements come from the [course project page](https://cs184.eecs.berkeley.edu/fa26/project/). We are a CS284A team, so the main write-up is a paper, not the CS184 webpage report.

**There are no late days for any part of the final project.** All deadlines are 11:59 PM Pacific.

| When | What |
|---|---|
| **Sun Dec 6** | Final deliverables: one PDF of the paper on Gradescope ("[Final Project] Final Deliverables"), with clickable links to the webpage, slides and video |
| **Mon Dec 7 / Tue Dec 8** | Live presentation at our assigned slot (time and logistics on Ed). Be on time: "There are no exceptions." |
| Dec 7–8 | Each of us attends at least 8 other groups' presentations (10% of the project grade; up to 20 for 5% extra credit) |
| TBD (on Ed) | Peer review: each of us submits "[Final Project] Peer Review" on Gradescope individually. We need it to get a grade. |

Owners are left blank; fill them in at the next check-in.

---

## 1. Where things stand

Done and committed (branch `calibration`, ahead of `main`):

- Both solvers (mass-spring and XPBD) with volume terms, contact, friction and the shaking plate (stages M1–C2).
- Export to the path tracer, and the jello material with light absorption (P3, R1–R3).
- Milestone renders and slides (I1, I2).
- Energy analysis (E1).
- Calibration against the real jello video (K1). Both solvers match the real sway frequency (4.00 Hz) and decay (0.48 /s) at fitted material values. Their swing is about 15% too small.
- Final render scenes with the calibrated material (F1). A 16 spp preview of all four sequences has been checked.
- Side-by-side of the real video and the simulation: `scripts/real_vs_sim.py`. The preview is in `out/real_vs_sim/preview/`.

Not done yet:

- **The final renders have not started.** This is the critical path.
- The paper, the 1–2 minute video, the webpage and the presentation slides.
- Logging the new captures: F1 and the real-vs-sim side-by-side (call it K2) are not in `media/INDEX.md` or `docs/milestone-plan.md` yet.

---

## 2. Renders (start tonight)

Each laptop needs the latest commit, a fresh build (`build/jellosim` and `build/pathtracer`), power, and `caffeinate -is` so it does not sleep.

| # | Job | Command | Time | Owner |
|---|---|---|---|---|
| R-a | Final sequences: 4 × 121 frames, 960×540, 64 spp | On each laptop k = 0..3: `STRIDE=4 OFFSET=k caffeinate -is scripts/render_final.sh render` | ~2 h split four ways (7.4 h on one) | all |
| R-b | Hero stills, 256 spp | `scripts/render_final.sh hero` on one laptop | ~10–15 min | |
| R-c | Encode the videos | Copy every PNG into `out/render/final/<seq>/` on one laptop, then `scripts/render_final.sh encode` | minutes | |
| R-d | Real vs. sim side-by-side at final quality, mass-spring only | Copy `out/real_vs_sim/camera.json` to each laptop, then `python3 scripts/real_vs_sim.py export` and `python3 scripts/real_vs_sim.py render --quality final --solvers ms --stride 4 --offset k`. Gather the PNGs and run `compose --quality final --solvers ms` | ~1.2 h split four ways (~4.7 h on one) | |

Notes:

- R-d is optional. The preview side-by-side already shows the motion match.
  - The outline overlay (`out/real_vs_sim/preview/overlay.mp4`) draws on the video itself, so it is already full quality. It does not get better with more samples.
  - Do R-d only if a laptop is free after R-a.
- Encoding (R-c) refuses to run until all 121 frames of every sequence are present.
- Check one finished frame from each laptop before leaving them overnight.

---

## 3. Paper (CS284A): 4–6 pages, ACM SIGGRAPH template

The milestone report already uses the template; extend it. The course asks us to "aim for a novel technical contribution". Our strongest one is the calibration result:

- We fitted two solvers against video of real jello.
- At the fitted settings, we can say how much of the observed damping is numerical and how much is physical.
  - XPBD's built-in numerical damping (0.030 /s) is only ~6% of the real decay (0.48 /s).
  - Mass-spring's (0.011 /s) is ~2%.
- So the material's own viscosity, not the integrator, sets how fast this jello stops wobbling.

Supporting contributions:

- Per-volume spring weights. They make the material independent of mesh resolution, so a stiffness fitted on the cylinder carries over to the cube.
- A symmetric cylinder mesh that removes artificial sideways drift and twisting.

| Section | Content | Figures and data (IDs in `media/INDEX.md`) | Owner |
|---|---|---|---|
| Abstract, introduction | Jello that moves and looks right: soft-body dynamics plus translucent rendering; two solver families compared against reality | Hero still (F1) | |
| Related work | Mass-spring soft bodies; PBD/XPBD (Macklin et al. 2016) and small steps (Macklin et al. 2019); tetrahedral meshing; dielectric BSDF and Beer–Lambert absorption | — | |
| Method: simulation | Tetrahedral meshes (box, and the cylinder with its symmetric split); mass-spring with volume terms; XPBD; contact, friction and the kinematic plate; per-volume spring weights | P1-02, M2/X2, C2 | |
| Method: rendering | Export pipeline; dielectric surface and absorbing interior; σ_a in scene units | P3, R1-02, R3-01/02 | |
| Calibration | Video tracking (stabilization, edge rows, center-line fit); minimum-jerk fit of the plate push; decay fit; fitting E and η; camera fit for the side-by-side | K1-01…04, K2 | |
| Results | Volume error with and without volume terms; energy behaviour of both solvers; calibration table (f, σ, ζ, E, η per solver); cost (ms per frame, substeps needed); final renders | Q1-01, E1-01…04, K1-04, F1, timing table | |
| Limitations | Swing ~15% too small; uncertainty in the measured radius (2.5 cm stated, ~2.63 cm in the image); real damping drops at small amplitude (not modelled); XPBD needs 400 substeps on the cylinder; render noise | K1-02 windowed fits | |
| Conclusion, contributions, references | One paragraph each; contributions per member are required | — | |

Numbers to quote are in `media/K1_calibration/K1-03_fit.json`, `docs/milestone-plan.md` (K1, F1 and E1 sections) and each run's `run.json`.

---

## 4. Video: 1–2 minutes, every member speaks

Upload as an **unlisted YouTube video** (or a Google Drive video visible to all Berkeley users). It must "clearly highlight your most beautiful and compelling results, explain your technical approach at a high level and in an engaging way, and explain what you learned."

| Time | Speaker | Content | Footage |
|---|---|---|---|
| 0:00–0:15 | A | Hook: real jello next to ours | `real_vs_ms` side-by-side (final or preview) |
| 0:15–0:40 | B | How the simulation works: tetrahedra, springs vs. XPBD, volume terms | Viewer clips (P2, M2/X2), drop and shake wireframes |
| 0:40–1:05 | C | How the rendering works: refraction and absorption | R3 sweep, final drop/shake renders |
| 1:05–1:30 | D | Calibration: tracking the real jello and fitting stiffness and damping; the overlay | K1-02 plot, `overlay.mp4`, K1-04 |
| 1:30–1:50 | all | What we learned: numerical vs. physical damping; volume conservation; what we'd do next | Hero stills |

Record the voice-overs separately and lay them over the footage with ffmpeg or any editor. Keep a short clip or GIF for the showcase; the page asks for one in the final deliverable.

---

## 5. Webpage

The course requires the deliverables on "a persistent website that you can choose to keep up after class". Reuse the GitHub Pages site from the proposal. It needs:

- Project name, team names, a one-paragraph abstract.
- Links to the paper PDF, the slides and the video (YouTube embed).
- The showcase clip or GIF, the final renders and the side-by-side.

---

## 6. Presentation slides

The talk is **5 minutes including a 1-minute demo, then 3 minutes of Q&A. These are hard limits.** Course tips: one major point per slide, with the point in the slide title, and best results first.

Build the deck in the same HTML format as `deliverables/slides/284_milestone.html` (save it as `deliverables/slides/284_final.html`), and export a PDF to link from the paper.

| # | Title (the claim) | Content | Time |
|---|---|---|---|
| 1 | Simulating and path-tracing translucent jello | Team names, hero still | 0:15 |
| 2 | Jello needs both physics and light transport | The two problems: volume-preserving soft body; refraction plus absorption. Pipeline diagram (sim → .dae → path tracer) | 0:30 |
| 3 | Our jello drops and wobbles like the real thing | Final drop and shake clips, mass-spring vs. XPBD | 0:30 |
| 4 | Two solvers on one tetrahedral mesh | Mass-spring (symplectic Euler) vs. XPBD; volume terms bring volume error below 1% (Q1-01) | 0:45 |
| 5 | Light bends at the surface and is absorbed inside | Dielectric surface, Beer–Lambert interior; absorption sweep (R3) | 0:30 |
| 6 | Demo: the simulation matches a real jello video | Play the side-by-side or the overlay (1 min) | 1:00 |
| 7 | Fitting to video sets stiffness and damping | Tracking overlay (K1-01), sway fit 4.00 Hz / 0.48 /s for both solvers (K1-04) | 0:45 |
| 8 | Real damping dwarfs numerical damping | XPBD's numerical damping 0.030 /s vs. real 0.48 /s; energy plot (E1); limitations: swing 15% too small | 0:30 |
| 9 | What we learned | 2–3 bullets; thanks | 0:15 |

Rehearse twice with a timer before the slot. Decide who presents each slide, and have the demo video downloaded locally, not streamed.

---

## 7. Housekeeping

- [ ] Merge `calibration` into `main` (`git checkout main && git merge --ff-only calibration`) and push.
- [ ] Log F1 (final renders, hero stills) and K2 (real vs. sim side-by-side and overlay) in `media/INDEX.md` with `scripts/log_capture.py`. Add a Stage K2 section to `docs/milestone-plan.md`.
- [ ] Optional: re-run the E1 energy plots at the calibrated material, so the paper's energy figure uses the same material as the renders.
- [ ] Commit from our own GitHub accounts. Scores may be adjusted using contribution records.
- [ ] Before submitting: the PDF has working links to the webpage, slides and video (in Safari, use "Print → Save as PDF", not "Export as PDF").

---

## 8. Schedule

| Day | Renders | Writing and media |
|---|---|---|
| **Fri Dec 4 (tonight)** | Merge and build on every laptop; start R-a split four ways | Copy the paper template from the milestone; assign sections and video speakers |
| **Sat Dec 5** | R-b hero stills, R-c encode; R-d if a laptop is free | Full paper draft; record voice-overs; draft slides; set up the webpage |
| **Sun Dec 6** | — | Edit the paper to 4–6 pages; cut and upload the video; finish the webpage; **submit the PDF by 11:59 PM** |
| **Mon Dec 7 / Tue Dec 8** | — | Rehearse; present; attend ≥ 8 other presentations |
| When announced | — | Peer reviews (each member) |
