# Final To-Do (as of Sat Dec 5)

Requirements: [course project page](https://cs184.eecs.berkeley.edu/fa26/project/). No late days; deadlines are 11:59 PM Pacific.

| When | What |
|---|---|
| **Sun Dec 6** | Paper PDF on Gradescope ("[Final Project] Final Deliverables"), with clickable links to the webpage, slides and video |
| **Mon Dec 7 / Tue Dec 8** | Live presentation at our slot (see Ed): 5 min including a 1-min demo, then 3 min Q&A |
| Dec 7–8 | Each of us attends ≥ 8 other presentations |
| TBD (Ed) | Each of us submits "[Final Project] Peer Review" |

Already done: both solvers, rendering, calibration (K1), final scenes (F1, 16 spp preview), the real-vs-sim side-by-side (preview), a full 5-page paper draft (`../284-final-project-writeup/final/final.tex`), and the presentation deck (with preview renders; see section 5).

## 1. Renders

- [ ] **R-a, final sequences** (4 × 121 frames, 64 spp). None are on Eric's laptop yet. Confirm the status on the other laptops: `STRIDE=4 OFFSET=k caffeinate -is scripts/render_final.sh render`, k = 0..3.
- [ ] Gather all PNGs into `out/render/final/<seq>/` on one machine.
- [ ] **R-b, hero stills:** `scripts/render_final.sh hero`.
- [ ] **R-c, encode:** `scripts/render_final.sh encode`.
- [ ] **R-d, final-quality real vs. sim (mass-spring).** The paper's teaser (K2-01) needs it, at least frames 50, 63, 67, 71, 75 and 120: `python3 scripts/real_vs_sim.py render --quality final --solvers ms [--stride 4 --offset k]`, then `compose --quality final --solvers ms`. If there is no time, ship the preview teaser and change its caption to say "16 spp". The slides use these outputs too (section 5.1).
- [ ] Regenerate the paper figures: `scripts/paper_figures.py ../284-final-project-writeup/final/figures teaser final`. This writes `K2-01_…` and `F1-01_…` without the `_preview` suffix.

## 2. Paper (`final.tex`)

- [ ] Point the two `\includegraphics` lines (teaser and Fig. `final`) at the non-`_preview` files, and delete the two TODO notes in those captions.
- [ ] Fill in the total render time (Final Scenes, "\TODO{actual render time}").
- [ ] Add the video and slides links (the Links line under the title).
- [ ] Contributions: one or two sentences per member.
- [ ] Either write the "lessons learned" paragraph (e.g. the mesh-symmetry dead ends) or delete that TODO.
- [ ] Optional: fill in the missing bib fields (publisher/address for Bhat2003Cloth and Davis2015Vibrometry, address/pages for Macklin2019SmallSteps).
- [ ] Commit `final.tex` (the writeup repo has uncommitted edits).
- [ ] Final check: no red TODOs, 4–6 pages, links clickable in the PDF. **Submit by Sun 11:59 PM.**

## 3. Video (1–2 min, every member speaks)

Not started. Upload it as an unlisted YouTube video. Segments and footage:

- [ ] 0:00–0:15 Hook: real jello next to ours (`real_vs_ms` side-by-side).
- [ ] 0:15–0:40 Simulation: tets, springs vs. XPBD, volume terms (P2, M2/X2, drop and shake clips).
- [ ] 0:40–1:05 Rendering: refraction and absorption (R3 sweep, final renders).
- [ ] 1:05–1:30 Calibration: tracking, fitting, the overlay (K1-02, `out/real_vs_sim/preview/overlay.mp4`, K1-04).
- [ ] 1:30–1:50 Lessons: numerical vs. physical damping; what's next (hero stills).
- [ ] Record the voice-overs, edit, upload, and put the link in the paper and on the webpage.
- [ ] Cut a short showcase clip or GIF.

## 4. Webpage

The site (`../284-final-project-writeup/webpage/index.html`) is still the milestone page.

- [ ] Update it for the final: title, team, abstract, and links to the paper PDF, slides and video (embedded).
- [ ] Add the showcase clip, the final renders and the side-by-side.
- [ ] Push to GitHub Pages and check the live URL.

## 5. Slides

The deck is built: [claude.ai/artifact/VJKeUX8ALsnoSZ9qy394e7](https://claude.ai/artifact/VJKeUX8ALsnoSZ9qy394e7) (private to Eric until shared). It follows the course's suggested format (section 4.4): 10 main slides of about 30 s each, then 9 backup slides for Q&A. The speaker notes give each slide a time slot (4:50 in total).

| # | Slide | Time |
|---|---|---|
| 1 | Title | 0:00–0:15 |
| 2 | Background: starting point → our result, pipeline | 0:15–0:45 |
| 3 | Teaser: real vs. simulated side by side | 0:45–1:15 |
| 4 | Simulation: two solvers on one tet mesh | 1:15–1:50 |
| 5 | Rendering: refraction and absorption | 1:50–2:20 |
| 6 | Calibration: fit to the real video | 2:20–2:55 |
| 7 | Demo 1: outline overlay | 2:55–3:25 |
| 8 | Demo 2: drop and shake | 3:25–3:55 |
| 9 | Damping: real vs. numerical | 3:55–4:25 |
| 10 | What we learned + Q&A | 4:25–4:50 |
| 11–19 | Backup: failures, render sweeps, XPBD energy, solver cost, meshes, more side-by-sides, two filmstrips, limitations | Q&A |

- [ ] Share the deck with the team, and export a PDF to link from the paper.
- [ ] Title slide: confirm each member's course (it says "CS 284A" for all four).
- [ ] Slide 10 notes: replace "[Thank teammates here.]" with a line for each teammate.
- [ ] Assign a presenter to each slide; rehearse twice with a timer.
- [ ] Present from the deck's page (the clips play there). PowerPoint and PDF downloads show only each clip's poster frame, so for an offline backup download the PPTX and re-insert the clips by hand (Insert › Video, start automatically, loop): slide 3 `real_vs_ms.mp4`, 4 `X2-01_10-substeps-volume-off-on.mp4`, 7 `overlay_ms-and-xpbd.mp4`, 8 the drop and shake clips, 10 `real_vs_ms_quarter_speed.mp4`, 16 `real_vs_xpbd.mp4` and `real_vs_ms_quarter_speed.mp4` (all under `video/`; use the final renders from 5.1 where they exist).

### 5.1 Swap in the final renders (after section 1)

Several slides still use the 16 spp previews. Once R-b, R-c and R-d are done, replace the files below. "Clip" means a video plus its poster image (the frame shown before it plays).

**Prepare each clip:** H.264, ≤ 20 MB, no audio. A poster can be any frame:

```sh
ffmpeg -i IN.mp4 -an -vf "scale=1600:-2,format=yuv420p" -c:v libx264 -preset slow -crf 23 -movflags +faststart OUT.mp4
ffmpeg -ss 3.2 -i OUT.mp4 -frames:v 1 -q:v 3 OUT_still.jpg
```

To replace one, either ask Claude to "replace slide N's clip with OUT.mp4" (it uploads the file and keeps the layout), or select the clip in the deck editor and replace it with the Image or video button.

| Slide | Now (preview) | Replace with | Also change |
|---|---|---|---|
| 1 Title | `R3-06` hero (256 spp, older stiffer material) | Optional: a hero still from `out/render/final/hero/` (R-b), e.g. `final_drop_xpbd_f*.png` | — |
| 2 Background | `R3-02` hero (256 spp, older stiffer material), "Our result" | Optional: another R-b hero still, e.g. `final_shake_*_f*.png` | — |
| 3 Teaser | `real_vs_ms.mp4` (preview) | `out/real_vs_sim/final/real_vs_ms.mp4` (R-d) | — |
| 7 Demo 1 | `overlay_ms-and-xpbd.mp4` | Nothing: the overlay draws outlines on the real video, so it has no render in it. (`compose --quality final --solvers ms` would rebuild it with the cyan outline only.) | — |
| 8 Demo 2 | `F1_drop_ms-vs-xpbd_preview.mp4`, `F1_shake_ms-vs-xpbd_preview.mp4` (2×2: render + mesh, 16:9) | `out/render/final/drop_ms_vs_xpbd.mp4`, `shake_ms_vs_xpbd.mp4` (R-c) | The new clips are 1920×540 (two renders side by side), not 16:9. Re-lay the slide: stack drop over shake, about 1280×360 each, with a one-line caption each, and drop the line at the bottom. In it, "mass-spring (top), XPBD (bottom)" becomes left/right. Delete "(16 spp previews; swap in…)" from the speaker notes. |
| 10 What we learned | `real_vs_ms_quarter_speed.mp4` (preview) | `out/real_vs_sim/final/real_vs_ms_quarter_speed.mp4` (R-d) | — |
| 16 Backup: side-by-sides | `real_vs_xpbd.mp4` (left), `real_vs_ms_quarter_speed.mp4` (right), both previews | Right: the R-d quarter-speed file. Left: keep the preview unless XPBD is also rendered at final quality (`--solvers xpbd`). | Speaker notes: say which clip is 64 spp. |
| 17 Backup: filmstrip | `K2-01_real-vs-sim-filmstrip_preview.png` | `K2-01_real-vs-sim-filmstrip.png` from `paper_figures.py` (section 1) | Speaker notes: "16 spp preview" → "64 spp" |
| 18 Backup: final scenes | `F1-01_final-filmstrip_preview.png` | `F1-01_final-filmstrip.png` from `paper_figures.py` | Speaker notes: drop "(16 spp preview)" and add the total render time |

- [ ] Slide 3 teaser clip (R-d)
- [ ] Slide 8 drop and shake clips, new layout, notes (R-c)
- [ ] Slide 10 quarter-speed clip (R-d)
- [ ] Slide 16 right clip and notes (R-d)
- [ ] Slides 17 and 18 filmstrips and notes (`paper_figures.py`)
- [ ] Optional: slides 1 and 2 hero stills (R-b)
- [ ] Present the deck once and check that every new clip plays and that slide 8 has no overlap.

Slides 4–6, 9 and 11–15 need no changes: they use plots, meshes, simulator captures and the R1/R3 test renders, none of which depend on the final renders.

## 6. Housekeeping

- [ ] Commit `scripts/paper_figures.py` (untracked).
- [ ] Log F1 (final renders, hero stills), K2 (side-by-side, overlay, K2-01 filmstrip), F1-01 and K1-05 in `media/INDEX.md` with `scripts/log_capture.py`. Add a Stage K2 section to `docs/milestone-plan.md`.
- [ ] Each of us commits from our own GitHub account.
- [ ] Assign owners to the items above.
