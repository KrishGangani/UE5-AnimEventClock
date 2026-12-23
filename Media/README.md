# P06 · Media

Charts and the Showcase screenshots. Every number in a chart or a caption comes from the bench batch `2026-11-21_105804_final` ([README](../README.md) "Benchmark results", [09](../Explanation/09_Testing_And_Benchmarks.md)); the Showcase scene measures nothing.

## Charts

`timing_range.png`, `timing_distribution.png` and `architecture.png` are drawn by [`Tools/showcase/make_charts.py`](../Tools/showcase/make_charts.py) ([05, Part I](../Explanation/05_Line_By_Line_Code_Explanation.md)). To redraw them: `python -I Tools\showcase\make_charts.py`.

| File | What it shows |
|---|---|
| `timing_range.png` | Earliest, latest and p99 error, in frames, of the notifies, the event clock and the timers, at engine defaults and with the animation updated every 4th frame |
| `timing_distribution.png` | Every event of one run at update rate 4: the notifies' errors against the clock's. Drawn from the batch's raw event files, which are not in git |
| `architecture.png` | The parts of the plugin and the data flow |
| `chart_client_duplicates.png` | The network baselines (batch `m2`): duplicated events per 1,000 on clients. Drawn on 2026-11-21 |

## Showcase screenshots

Git holds 1920 px JPGs. The full-size PNGs (twelve stills at 3840×2160; two real-time frames at 1920×1080) are in the git-ignored `Portfolio/Screenshots/` and in the portfolio's shared drive folder. Made by [Tools/showcase/make_stills.py](../Tools/showcase/make_stills.py). The scene is the courtyard of a brick factory at the end of dusk, after rain: six fighters strike hanging tyre stacks on one shared beat, and a seventh mannequin walks around them.

**What the colours mean.** Teal: an event of the event clock. Orange-red: the same authored event, fired by the anim notify. White: the moment it was due. The ring under each fighter is one 2.5-second cycle of its events, one segment per 60 fps frame.

**Raw** (no text added). Stills 01–12 are rendered with Movie Render Queue at 3840×2160, 16 spatial samples (2026-12-23; render times in 09, "Stage B"), with the animation updated every 4th frame, as in the bench's `uro4` condition. The impacts follow the event clock, except in still 10. 13 and 14 are frames of the real-time takes and are not counted as 4K stills:

| File | Shot |
|---|---|
| [01_court_wide_web.jpg](Screenshots/Raw/01_court_wide_web.jpg) | The whole courtyard, 20 mm f/5.6 |
| [02_row_profile_web.jpg](Screenshots/Raw/02_row_profile_web.jpg) | The row of fighters at the moment of the strike, 22.5 mm f/4 |
| [03_dial_close_web.jpg](Screenshots/Raw/03_dial_close_web.jpg) | One fighter's dial on the wet cobbles, 30 mm f/5.6 |
| [04_front_faces_web.jpg](Screenshots/Raw/04_front_faces_web.jpg) | The row from the front, 26 mm f/4 |
| [05_gate_walker_web.jpg](Screenshots/Raw/05_gate_walker_web.jpg) | The walker in front of the iron gate, 28 mm f/4 |
| [06_footprints_web.jpg](Screenshots/Raw/06_footprints_web.jpg) | Footstep rings: teal where the clock fired, orange where the notify did, 32 mm f/2.8 |
| [07_high_oblique_web.jpg](Screenshots/Raw/07_high_oblique_web.jpg) | From above, across the row, 22 mm f/8 |
| [08_kick_hero_web.jpg](Screenshots/Raw/08_kick_hero_web.jpg) | A kick on the beat, 22 mm f/2.8 |
| [09_puddle_low_web.jpg](Screenshots/Raw/09_puddle_low_web.jpg) | Low over the wet ground, 24 mm f/5.6 |
| [10_notify_row_web.jpg](Screenshots/Raw/10_notify_row_web.jpg) | The camera and the moment of still 02, with the impacts on the anim notifies |
| [11_lantern_door_web.jpg](Screenshots/Raw/11_lantern_door_web.jpg) | A wall lantern and the wooden door, 28 mm f/4 |
| [12_punch_close_web.jpg](Screenshots/Raw/12_punch_close_web.jpg) | A punch close up, 22 mm f/2.8 |
| [13_live_before_web.jpg](Screenshots/Raw/13_live_before_web.jpg) | Real-time frame just after a strike, impacts on the anim notifies, with the live status lines. 1920×1080 |
| [14_live_after_web.jpg](Screenshots/Raw/14_live_after_web.jpg) | The same moment of the schedule in the second run, impacts on the event clock. 1920×1080 |

**Annotated** (Inter captions; values copied from the README table). 01–06 are drawn by `Tools/annotate.py` from [Tools/showcase/annotations.json](../Tools/showcase/annotations.json); 07, 08 and 09 by `make_stills.py`:

| File | Caption | Numbers |
|---|---|---|
| [01_overview_annotated_web.jpg](Screenshots/Annotated/01_overview_annotated_web.jpg) | Every hit lands on the beat. | Hit error at update rate 4: −2.88 … +3.88 frames (notifies), +0.03 … +1.00 (clock) |
| [02_problem_annotated_web.jpg](Screenshots/Annotated/02_problem_annotated_web.jpg) | The hits scatter. | Notifies at update rate 4, p99: 3.88 frames (hits), 6.88 frames (window ends) |
| [03_dial_annotated_web.jpg](Screenshots/Annotated/03_dial_annotated_web.jpg) | White: due. Teal: clock. Orange: notify. | None from the bench |
| [04_exactly_once_annotated_web.jpg](Screenshots/Annotated/04_exactly_once_annotated_web.jpg) | Once. Never twice, never lost. | 0 missed and 0 duplicate events, 1,192 expected per run |
| [05_footsteps_annotated_web.jpg](Screenshots/Annotated/05_footsteps_annotated_web.jpg) | Where the foot was when it fired. | None from the bench |
| [06_honest_annotated_web.jpg](Screenshots/Annotated/06_honest_annotated_web.jpg) | Authority side only. | Timers, p99: 0.88 frame |
| [07_live_before_annotated_web.jpg](Screenshots/Annotated/07_live_before_annotated_web.jpg) | Hits scatter. (Frame 13) | Bench values in the caption; the values in the picture are the runs' own: illustrative |
| [08_live_after_annotated_web.jpg](Screenshots/Annotated/08_live_after_annotated_web.jpg) | Hits land together. (Frame 14) | As above |
| [09_before_after_web.jpg](Screenshots/Annotated/09_before_after_web.jpg) | Before/after card: frame 13 beside frame 14 with their status lines | Bench range under each side; the live values are illustrative |

## Videos (not in git)

In the git-ignored `Portfolio/Video/` and the portfolio's shared drive folder. Made by [Tools/showcase/make_videos.py](../Tools/showcase/make_videos.py); how the real-time part was recorded and checked is in [08 §2](../Explanation/08_Debugging_And_Profiling.md). All files: H.264 High, yuv420p, `+faststart`, no metadata.

| File | Format | Contents |
|---|---|---|
| `AnimEventClock_Cinematic_4K.mp4` | 3840×2160, 30 fps, 66.7 s, 215.4 MB | Title card (Krish Gangani) → the courtyard → the gate → the row on the notifies → the same shot on the event clock → the dial → a real-time clip, the same three seconds of both runs (scaled from 1920×1080 and captioned as such) → the bench card → footsteps → the fighters from the front (caption: authoring) → from above (caption: the honest limits) → end card with the bench numbers, what was not measured, the CC0 credits and Krish Gangani. 0.8 s cross-fades; CC0 crickets and fire and a quiet CC0 music bed |
| `AnimEventClock_Gameplay_1080p60.mp4` | 1920×1080, 60 fps, 45.0 s, 81.8 MB | Two real-time takes of the packaged Showcase build, 22.5 s each, joined with a plain cut. Both runs play the same schedule from the same moment with the same camera path; in the first the impacts follow the anim notifies, in the second the event clock. The status lines show both paths' strike errors all the time. "On-screen values: illustrative" under both parts. Recorded at 67 % resolution scale with 4 shadowed lamps, so it looks plainer than the film. Crickets and fire only |

**The cinematic, part by part** (`CUT` in `make_videos.py`; 75.5 s of parts, 11 cross-fades of 0.8 s = 66.7 s). Every shot is a Movie Render Queue render at 3840×2160 and 30 fps with 4 spatial samples and the animation updated every 4th frame:

| Part | Seconds used | Source |
|---|---|---|
| Title card | 4.5 | Inter, drawn by `make_videos.py cards` |
| S01 the courtyard | 6.0 | 20 mm f/5.6 |
| S02 the gate and the walker | 5.0 | 26 mm f/4 |
| S03 the row, impacts on the notifies | 7.0 | 22.5 mm f/4, half speed, captioned (before) |
| S04 the same shot, impacts on the event clock | 7.0 | The same camera and the same moment as S03, captioned (after) |
| S05 the dial | 7.0 | 30 mm f/5.6, half speed, captioned (how to read it) |
| Real time, before and after | 6.0 | `take_live_60.mkv`: seconds 12.5 to 15.5 of each take, joined with a plain cut, scaled to 2160, captioned |
| Bench card | 7.5 | Notifies, event clock and timers side by side, with the batch named and the limits under them |
| S06 footsteps | 6.0 | 32 mm f/2.8, half speed, captioned |
| S07 the fighters from the front | 6.0 | 26 mm f/4, captioned (authoring) |
| S08 from above | 6.0 | 22 mm f/8, captioned (the honest limits) |
| End card | 7.5 | Bench numbers, what was not built or measured, CC0 credits, Krish Gangani |

**Smoothness of the gameplay recording** (measured by `make_videos.py gameplay` with [Tools/showcase/measure_repeats.py](../Tools/showcase/measure_repeats.py), 2026-12-23; a frame is a repeat when it differs from the one before by less than 0.1 at 480×270 greyscale; the first and last second, the fades, are left out): **8 of 2,579 frames, 0.31 %, never two in a row.** Counted on each take before the captions: 6 of 1,350 frames (0.44 %) before, 3 of 1,350 (0.22 %) after. The limit is under 2 % and no run of 3 or more.

## Upload kit (not in git)

In `Portfolio/Fiverr/` and the shared drive folder. Built and checked by [Tools/fiverr_kit.py](../Tools/fiverr_kit.py) from [Tools/showcase/fiverr_kit.json](../Tools/showcase/fiverr_kit.json). `fiverr_kit.py check` prints `KIT OK`.

| File | What it is |
|---|---|
| `01_cover_1024x768.png` | The cover: a 4:3 part of still 02, darkened towards the bottom for the text, with the project name, one line and two bench results (hit timing error p99 3.88 → 1.00 frame at update rate 4; 0 missed, 0 duplicate events) |
| `02_before_after_1024x768.png` | The before/after card (annotated 09) |
| `03_dial_1024x768.png` | Still 03, captioned "White: due. Teal: event clock. Orange: anim notify" |
| `04_kick_1024x768.png` | Still 08, captioned "The impact fires on the gameplay clock. Art: Poly Haven (CC0)" |
| `AnimEventClock_Fiverr.mp4` | 1920×1080, 30 fps, 66.7 s, 47.7 MB: the cinematic, scaled down |
| `AnimEventClock_Project_Explained.pdf` | 7 pages in plain English: problem, investigation, solution and architecture, tests, measured results with their limits, the Showcase. Built from `Project_Explained.md` in the same folder |
| `Fiverr_Portfolio.txt` | Listing title (41 characters) and description (1,075 characters) |
