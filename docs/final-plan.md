# Final To-Do (as of Sat Dec 5)

Requirements: [course project page](https://cs184.eecs.berkeley.edu/fa26/project/). No late days; deadlines are 11:59 PM Pacific.

| When | What |
|---|---|
| **Sun Dec 6** | Paper PDF on Gradescope ("[Final Project] Final Deliverables"), with clickable links to the webpage, slides and video |
| **Mon Dec 7 / Tue Dec 8** | Live presentation at our slot (see Ed): 5 min including a 1-min demo, then 3 min Q&A |
| Dec 7–8 | Each of us attends ≥ 8 other presentations |
| TBD (Ed) | Each of us submits "[Final Project] Peer Review" |

Already done: both solvers, rendering, calibration (K1), final scenes (F1, 16 spp preview), the real-vs-sim side-by-side (preview), and a full 5-page paper draft (`../284-final-project-writeup/final/final.tex`).

## 1. Renders

- [ ] **R-a, final sequences** (4 × 121 frames, 64 spp). None are on Eric's laptop yet. Confirm the status on the other laptops: `STRIDE=4 OFFSET=k caffeinate -is scripts/render_final.sh render`, k = 0..3.
- [ ] Gather all PNGs into `out/render/final/<seq>/` on one machine.
- [ ] **R-b, hero stills:** `scripts/render_final.sh hero`.
- [ ] **R-c, encode:** `scripts/render_final.sh encode`.
- [ ] **R-d, final-quality real vs. sim (mass-spring).** The paper's teaser (K2-01) needs it, at least frames 50, 63, 67, 71, 75 and 120: `python3 scripts/real_vs_sim.py render --quality final --solvers ms [--stride 4 --offset k]`, then `compose --quality final --solvers ms`. If there is no time, ship the preview teaser and change its caption to say "16 spp".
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

## 5. Slides (`deliverables/slides/284_final.html`, same format as the milestone deck)

Not started. One claim per slide title:

- [ ] 1 Title and hero still · 2 Jello needs physics and light transport (pipeline) · 3 Drop and shake clips, MS vs. XPBD · 4 Two solvers on one tet mesh; volume error < 1% · 5 Refraction plus Beer–Lambert absorption · 6 **Demo:** side-by-side or overlay (1 min) · 7 Fitting to video sets stiffness and damping (4.00 Hz, 0.48 /s) · 8 Real damping dwarfs numerical damping (0.030 vs. 0.48 /s); swing 15% small · 9 What we learned
- [ ] Export a PDF and link it from the paper.
- [ ] Assign a presenter to each slide; rehearse twice with a timer; keep the demo video stored locally.

## 6. Housekeeping

- [ ] Commit `scripts/paper_figures.py` (untracked).
- [ ] Log F1 (final renders, hero stills), K2 (side-by-side, overlay, K2-01 filmstrip), F1-01 and K1-05 in `media/INDEX.md` with `scripts/log_capture.py`. Add a Stage K2 section to `docs/milestone-plan.md`.
- [ ] Each of us commits from our own GitHub account.
- [ ] Assign owners to the items above.
