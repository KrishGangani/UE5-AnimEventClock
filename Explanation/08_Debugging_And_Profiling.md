# 08 · Debugging And Profiling: AnimEventClock

**Status:** final for the built system (S6). §2 (2026-12-23) covers the real-time recording of the Showcase; it is media only. The network view (S7) and a profiling campaign were not done.

**Covered below:** `aec.Debug` (event log, open windows), `aec.Enabled`, the CSV profiler category `AnimEventClock`, and the per-event CSV with its stats script. **Planned in Phase 3 and never written or built:** Unreal Insights scopes for `Advance` and `Dispatch` (the code has no such scopes; the only timing it takes is the per-frame `DispatchUs` counter), a guide to `a.URO.Draw` and `a.Budget.Debug.Enabled`, and a guide to `stat net`, `-PktLag` and the per-frame server time log of network runs (the log's format is in [05](05_Line_By_Line_Code_Explanation.md) E6 and E9).

## 1. Seeing the event clock work (S6)

| What | How (UE 5.8.4) | What it shows |
|---|---|---|
| Every event as it fires | Console `aec.Debug 1` (or `-ini:Engine:[ConsoleVariables]:aec.Debug=1` on the command line) | One `LogAnimEventClock` line per event: actor, name, phase, action, key, pass, due time, fire time, lateness in ms, `(interrupted)` for a forced end. Lateness is always ≥ 0 and at most one frame on the authority (SC1; the `final` batch's latest event was exactly one frame late, 09); a negative value is a bug |
| Which windows are open | `aec.Debug 2` | The open windows' names above each actor with an active action (`DrawDebugString`, one frame) |
| The clock off | `aec.Enabled 0` | Montages still play; no clock event fires: the "clock off" configuration of the overhead runs |
| Per-frame cost and counts | CSV profiler: console `CsvProfile Start` / `CsvProfile Stop`, or `-csvCaptureFrames=<n>` on the command line; files in `Saved/Profiling/CSV/` | Category `AnimEventClock`: `EventsFired`, `ActiveActions`, `VisualCorrections`, `DispatchUs` (time in dispatch, handlers included), published once per frame (`CsvProfiler.cpp:1059–1066, 5049`) |
| The clock against the notify path, per event | A bench run with `-AECClock` (`Tools\run_bench.py --clock`): the events file has an `AEC` path beside `NQ`/`NB` | `Tools\event_stats.py` gives both error distributions from the same run |

**Reading a clock event that looks wrong.** Compare its `KeyIndex` with `FAECMontageTimeline::Build(*Montage).GetKeys()` (the same keys the director's expected events come from). A wrong position means the montage's markers (the S8 validator); a right position but a wrong due time means the play rate or a jump; an event that fires twice in one pass would be a timeline bug (the tests in `AnimEventClock.Timeline.*` cover the crossing rules).

## 2. Showcase media: how the real-time capture was checked (Stage B, 2026-12-23; media only)

Nothing in this section is a result of the project. These are checks that the **recording** is honest and smooth. The strike errors on screen are the run's own, on one PC that also renders and records, and the picture says so; every number in a caption or on a card is from [09](09_Testing_And_Benchmarks.md) (batch `2026-11-21_105804_final`).

**Why a real-time capture at all.** The Movie Render Queue shots have a fixed time step and no status lines. The recording shows the plugin working in a packaged game in real time, with the animation updated every 4th frame as in the bench's `uro4` condition. It is two runs of the same schedule, recorded from the same moment with the same camera path and joined with a plain cut: impacts from the notifies in the first, from the event clock in the second. It uses the packaged Showcase build (`Build_Showcase\`); the bench package `Build\` is not used and not changed.

**The probes.** `capture_gameplay.py --probe` runs the same game as a take with the CSV profiler on and reads the frames after the warm-up. Goal: hold a 60 fps cap with GPU time to spare. All at 1920×1080, virtual shadow maps, global illumination, reflections, shadows and effects at High:

| Queue job | Change | Frame median | GPU median | Frames over 17.5 ms |
|---|---|---|---|---|
| `20261223_172708_d7705c` | Full resolution | 34.4 ms | 33.8 ms | all |
| same | Resolution scale 77 % | 25.6 ms | 24.7 ms | all but 1 of 2,400 |
| `20261223_173411_53f357` | The same with the pass breakdown on (`r.GPUCsvStatsEnabled=1`) | 22.5 ms | 21.6 ms | 594 of 600 |
| `20261223_174622_1327e6` | 77 %, hard-edged lamp shadows (0 soft-shadow rays) | 17.0 ms | 15.4 ms | 245 of 600 |
| `20261223_175836_564eb4` | 67 %, 0 rays, coarser moving shadows, 4 lamps with shadows | 16.8 ms | 12.2 ms | **216 of 600** |
| `20261223_180903_ce5540` | The same with almost no GPU work (33 % resolution, no shadows) | 16.9 ms | **3.9 ms** | **339 of 900** |
| same | The 67 % settings without a frame cap | 15.2 ms | 14.4 ms | 157 of 900 |

- **Where the GPU time went:** at 77 %, lighting took 7.1 ms and shadow depths 4.8 ms a frame: more than a dozen shadowed lamps. Fog, reflections, global illumination and shadow resolution made no useful difference. MegaLights was tried and dropped: without hardware ray tracing the engine itself reports that it "won't operate correctly".
- **What was left was not the GPU.** The frame times repeated as 17, 17, 29 ms at every setting, even at 3.9 ms of GPU time. Without the cap the pattern was gone. The engine's limiter sleeps until 2 ms before a frame is due and counts on a 1 ms timer (`UnrealEngine.cpp`, `UpdateTimeAndHandleMaxTickRate`; `timeBeginPeriod(1)` in `WindowsPlatformMisc.cpp:1076`). Windows 11 can ignore that request for a process whose window is covered, and other programs were open on this PC.

One factor at a time, same build and settings, 700 frames each (job `20261223_181753_a115bd`):

| Pacing fix | Frame median / p99 | Frames over 17.5 ms |
|---|---|---|
| None | 16.8 / 30.1 ms | 229 |
| Performance cores only | 16.7 / 30.2 ms | 208 |
| Windows told to honour the 1 ms timer | 16.7 / 17.1 ms | **1** |
| Window kept on top | 16.7 / 17.3 ms | **0** |
| All three | 16.7 / 17.3 ms | 6 |

The recording uses the last two together, without the core limit. Either is enough alone, which fits the explanation; that the window was in fact covered was not observed directly. **This does not touch the bench:** its runs use a fixed time step (`09`), so a late frame cannot move an event in them.

**The take's settings** are set with `-dpcvars=` for that one process: `r.Shadow.Virtual.Enable=1`, `sg.GlobalIlluminationQuality=2`, `sg.ReflectionQuality=2`, `sg.ShadowQuality=2`, `sg.EffectsQuality=2`, `r.Shadow.Virtual.OnePassProjection.MaxLightsPerPixel=32`, `r.Shadow.Virtual.SMRT.RayCountLocal=0`, `r.Shadow.Virtual.ResolutionLodBiasLocalMoving=2`, `r.ScreenPercentage=67`, plus `-AECShowcaseShadowLamps=4` (`05` H5). The film and the stills use the project's own settings and every shadow, so the gameplay video looks plainer than the film.

**The takes.** Twelve were recorded, and most missed the rule for the video: under 2 % repeated frames and no run of 3 or more. A held frame here is a 1/60 s slot in which the game delivered no new picture. The figures cover the usable part of each raw take. Those of the first eight come from an older version of the check, which also counted frames that hardly differ (below):

| Queue job | Takes | Held frames | Longest repeat |
|---|---|---|---|
| `20261223_181753_a115bd` | 1, resolution scale 67 % | 2.7 % | 2 |
| `20261223_183837_79f173` | 3, at 60 / 57 / 50 % | 1.70 / 2.37 / 3.07 % | 3 / 2 / 2 |
| `20261223_185332_4dc04b` | 3, at 67 / 60 / 67 %, recorder moved to the efficiency cores | 5.80 / 7.57 / 4.23 % | 3 / 2 / 4 |
| `20261223_191313_4c2fbe` | 1, at 67 %, other jobs running on the PC | 11.57 % | 3 |
| `20261223_193242_b3613c` | 1 at 67 % with the switch in the middle | 3.82 % | 1 |
| same | Notifies only, 67 % | 3.92 % | 1 |
| same | **Event clock only, 67 % (used)** | **0.31 %** | **1** |
| `20261223_195706_eaa298` | **Notifies only, 67 % (used)** | **0.56 %** | **1** |

- **The last four ran alone.** Nothing else heavy was running, and each came after a pause of 2 to 4 minutes (GPU at 56 to 61 °C at the start).
- **The cause of the remaining held frames was not found.** With the same settings, the same pause and nearly the same starting temperature the result was once 3.9 % and once 0.3 %. Lower resolution did not help, and moving the recorder to the efficiency cores did not help either. Outside load made it worse.
- **So the two best takes were chosen, for smoothness only.** That changes nothing about the events: the choice did not look at the strike errors, and those are illustrative anyway.
- **Why two runs.** A first plan was one run with the switch in the middle. Two shorter runs were smoother, and they show the same moments of the same schedule in both halves. `make_videos.py` starts each half at the start of a 2.5 s cycle, so the beat goes on across the cut (aligned by comparing the pictures: the takes agree within one frame).
- **The parts in the video.** 22.5 s of each take, 1,350 frames at 60 fps: 6 repeats (0.44 %) in the notify part and 3 (0.22 %) in the event-clock part, never two in a row. In the finished file, with captions, 8 of 2,579 frames (0.31 %) count as repeats, never two in a row.
- **A mistake in the check, found late.** `retime` first dropped every raw frame that differed from the one before by less than 0.1 grey levels, as a duplicate. Where the slow camera turns round, real frames differ by only 0.07, so it dropped real frames and left one picture on screen for four frames. The check of the finished file did not see it, because a caption was fading over it. The limit is now 0.02 (no frame of either take is below it) and the rule is checked on each take before captions. One earlier take (60 %, 1.70 %) had been rejected by the old check for a single run of 3 and was not kept, so whether it was really bad is not known.
- **What the picture itself shows.** Over the cycles of each take, the brightening of the strike falls in one frame in the event-clock run, and is spread over about seven frames in the notify run. That agrees with the bench in direction; it is not a measurement of the project.

**How to repeat it.** Package the Showcase (`package_showcase.bat`, through the queue), then `capture_gameplay.py --probe --shadow-lamps … --cvars …` and read the `PROBE` line; then the same without `--probe` and with `--seconds 28 --wait 15`, once with `--switch 900` and once with `--switch 0.01`, on an otherwise idle and cool machine; then `make_videos.py retime` and `gameplay`.
