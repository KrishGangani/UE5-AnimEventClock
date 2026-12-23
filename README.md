# P06 · AnimEventClock: gameplay events on the gameplay clock

**Author:** Krish Gangani · [github.com/KrishGangani](https://github.com/KrishGangani)

**Domain:** Animation–gameplay sync · multiplayer roles · **Difficulty:** ★★★★☆ · **Engine:** UE 5.8.4

> **Status: core system built and measured on the authority; network half not built.** The event clock (`UAECEventClockComponent`) fires the events authored in a montage from the gameplay clock, and is measured against Queued notifies and timers in the same runs. Its replicated client side, clock sync and the editor validator (planned steps S7, S8) were **not built** (owner decision, 2026-11-21): the network numbers below are **baselines of the engine's paths only**. Every number comes from a named batch in [Benchmarks/](Benchmarks/README.md). **Verified 2026-12-21:** the editor and game targets build with 0 errors and 0 warnings and all 14 automation tests pass ([09, Verification pass](Explanation/09_Testing_And_Benchmarks.md)); that pass added one test and no measurement, and the list of what is still open is there.

| Phase | 1 Problem | 2 Research | 3 Architecture | 4 Foundation | 5 Implementation | 6 Explanation | 7 Testing | 8 Profiling | 9 Review | 10 Portfolio |
|---|---|---|---|---|---|---|---|---|---|---|
| State | ✓ | ✓ | ✓ final | ✓ | S1–S6 ✓ (S7, S8 dropped) | ✓ for S1–S6 | 14 tests | short batch only | — | this page; charts, Showcase stills and videos (2026-12-23) |

---

## Problem statement

Hit windows, spawn points and ability commit points usually live in **anim notifies**, and a notify fires only in a frame in which its mesh's animation updates. Update-rate optimisation and the Animation Budget Allocator move such events by several frames, early as well as late, "only tick when rendered" stops them off-screen and on dedicated servers, a server advances a remote player's montage once per client move, and client-side position corrections can skip or repeat them. BranchingPoint notifies don't help: they are precise inside an update frame but don't create update frames. All of this was read in the 5.8.4 source and **measured before anything was built**: the single-process effects in step S3 and the network ones in S4 (below, with three the source reading had not predicted). Details: [Explanation/01_Problem_Analysis.md](Explanation/01_Problem_Analysis.md) and [01b_Research_Findings.md](Explanation/01b_Research_Findings.md).

**What Phase 2 changed in this statement:**
- The effects are **conditional**: with engine defaults a montage notify is within one frame of its time. The project measures them under the settings large projects enable, and claims nothing for a condition the baselines don't fail (the "problem gate", `01` §6.4).
- The 5.6.1 server bug (UE-308913, repeated notify-state begin/end on a dedicated server) **cannot be confirmed open in 5.8.4**: the code path was restructured in 5.8. It is measured here, not assumed.
- "Early in look-ahead mode" holds only for "root motion from everything" meshes.

**What the single-process baselines measured (step S3, 5.8.4, before any event-clock code):** see [Benchmark results](#benchmark-results).

## Engineering approach

Keep notifies as the **authoring** tool, so designers place events in the montage editor exactly as today. At run time, fire them from a **playhead driven by the gameplay clock** (a latency-compensated server time on clients), built from the montage's own notify data. Replicate each action's **start time** and an action id, and give every event a stable id, so each role fires it **exactly once**, whatever the animation does. The montage keeps playing as the visual layer and is only corrected when it drifts far. Compared against Queued and BranchingPoint notifies, hand-written timers and GAS montage replication. Details: [Explanation/02_System_Architecture.md](Explanation/02_System_Architecture.md).

![One authored event, two ways to fire it](Media/architecture.png)

## Main Unreal Engine technologies

`UAnimMontage`, notifies (Queued / BranchingPoint), URO (`FAnimUpdateRateParameters`), the Animation Budget Allocator, `VisibilityBasedAnimTickOption`, component replication and RPCs, character server moves, `RepRootMotion`, GAS montage replication (baseline), an editor validator and a commandlet, net emulation (`-PktLag`), the CSV profiler.

## Success criteria (targets, defined before implementation)

The full table is in [01_Problem_Analysis.md §6.4](Explanation/01_Problem_Analysis.md). In short:
- **SC1** on the authority, every event fires in [0, 1 frame) of its due time, in every condition;
- **SC2** 0 missed and 0 duplicate events per 1,000 on every role, at 0 / 100 / 200 ms;
- **SC3–SC4** on clients, p99 ≤ 1 client frame + 1 server frame for events due after the action is known; clock sync within one server frame;
- **SC5** ≤ 2 µs per dispatched event; **SC6** the animation still follows; **SC7** no new authoring workflow.

## Existing work it is compared against

BranchingPoint notifies, `a.EnableQueuedAnimEventsOnServer` (and 5.8's new `a.Notifies.DispatchPolicy`), `RepRootMotion`, GAS montage replication, Mover's sim-driven montages (Experimental), Motion Warping windows, hand-written timers, and the Able Ability System.

**The gap it targets (medium, lowered from "strong" in Phase 2):** events authored in the montage, fired on the gameplay clock on every network role, each exactly once, with a latency-compensated start on clients, as a drop-in for `ACharacter`/GAS projects, **with published measurements** of the failure modes. Mover, Able and timers each already cover part of this idea; see [01b §5](Explanation/01b_Research_Findings.md).

## Before / after comparison

Batch `2026-11-21_105804_final` ([summary](Benchmarks/Summaries/2026-11-21_105804_final_summary.md)): packaged Development, 64 NPCs, fixed step 60 fps, 20 s capture, 2 runs per condition after a priming run, pinned to the performance cores. The event clock (AEC) records **in the same runs** as the Queued notifies (NQ) and timers (T): same montages, same actions, same frames. Each run of a condition gave the same fire hash. Error = fire − due, in frames at 60 fps; 1,192 expected events per run.

| Condition | Path | p99 error | Earliest / latest | Missed / duplicate | Gate (01 §6.4) |
|---|---|---|---|---|---|
| Engine defaults | NQ, instants and window begins | 1.00 frame | +0.03 / +1.00 | 0 / 0 | pass |
| Engine defaults | NQ, window ends | 1.88 frames | +1.08 / +1.88 | 0 / 0 | **problem** |
| Engine defaults | **AEC** | **1.00 frame** (ends 0.88) | +0.03 / +1.00 | **0 / 0** | pass |
| URO at rate 4 | NQ, instants and window begins | 3.88 frames | **−2.88** / +3.88 | 0 / 0 | **problem** |
| URO at rate 4 | NQ, window ends | 6.88 frames | +1.68 / +6.88 | 0 / 0 | **problem** |
| URO at rate 4 | **AEC** | **1.00 frame** (ends 0.88) | +0.03 / +1.00 | **0 / 0** | pass |
| either | T (timers) | 0.88 frame | 0.00 / +0.88 | 0 / 0 | pass |

![Earliest, latest and p99 error of every path](Media/timing_range.png)

![Every event of one run at update rate 4, notifies against the event clock](Media/timing_distribution.png)

**What it shows.** Under URO the notify path spreads events from 2.9 frames early to 6.9 frames late; the event clock's distribution does not move (identical under defaults and URO), never early, and at most one frame late, like a timer, while the events stay authored in the montage. Honest limits: the clock's latest event is **exactly one frame** late (16.67 ms), so SC1's strict "below one frame" holds for p99 but its maximum sits on the boundary; only two conditions were run with the clock (the full M1 matrix, the budget, look-ahead and visibility conditions, 30 and 144 fps were **not measured** with it); its per-event cost (SC5) and the animation's follow error (SC6) were **not measured**.

## Benchmark results

**Single-process baselines (S3, M1):** 64 NPCs, fixed step, packaged Development, pinned to the performance cores, 2 interleaved runs per combination, every combination bit-identical across its runs (same fire hash). Error = fire − due, in frames of the run; the **problem gate** (01 §6.4) is p99 |error| > 1 frame or any missed / duplicate event. Full tables: [09 S3](Explanation/09_Testing_And_Benchmarks.md), batches in [Benchmarks/](Benchmarks/README.md).

| Condition | Queued (NQ) | BranchingPoint (NB) | Timers (T) | Gate |
|---|---|---|---|---|
| Engine defaults, 30/60/144 fps | instants and window begins 0–1 frame; **window ends always 1–2 frames late** | 0–1 frame | 0–0.88 frame | **problem for Queued window ends only** |
| URO (engine rates, forced 2, forced 4) | **2.9 frames early to 3.9 late** (window ends up to 7.4 late), nothing lost | the same range | 0–0.88 | **problem** |
| Budget allocator, forced rate 2 / 4 | the same as URO at that rate (−1…+2, −2.9…+3.9 frames) | the same | 0–0.88 | **problem** |
| Look-ahead (root motion from everything + URO 4) | **drifts up to 0.7 s early** (the animation runs ~12.5% fast at 60 fps) | the same drift | 0–0.88 | **problem** |
| Root motion from everything, URO off | **every Queued instant notify of a rendered mesh is lost** (59% of them here); timing otherwise as defaults | unaffected | 0–0.88 | **problem** |
| `OnlyTickPoseWhenRendered` | **off-screen: nothing fires**; far, small meshes: 24% lost | the same | nothing lost | **problem** |
| Start order (montage started before vs after the mesh's tick) | moves every event by up to one frame (early vs late) | the same | unaffected | a definition issue, not a failure |

**What this means for the claims.** On the authority, a timer started with the action is already within one frame in every condition, so the single-process target for AnimEventClock (SC1) is **not** "more accurate than timers": it is timer-grade timing while the events stay authored in the montage, with play rate, sections and interruption handled in one place, and (S7) replicated. The event clock's own numbers are in the before/after section above.

**Network baselines (S4, M2):** dedicated server (30 Hz) and listen server, one client at 60 fps, 16 NPCs + 1 remote player, real time with 0 / 100 / 200 ms (+ jitter) added round trip, 2 runs per combination, 40 runs. Full tables: [09 S4](Explanation/09_Testing_And_Benchmarks.md).

| Role | Queued notifies (NQ) | GAS montage replication (G) | Timers (T) | Gate |
|---|---|---|---|---|
| Server, NPCs, defaults | instants ≤ 1 server frame; **window ends 2 frames late** (66 ms at 30 Hz) | the same | ≤ 1 frame | **problem (ends)** |
| Server, the remote player's character | **up to 2 frames early** (−62 ms), up to 1.7 late | the same | ≤ 1 frame | **problem** |
| Server, URO / `OnlyTickPoseWhenRendered` | 3 frames early to 4 late / **every notify lost** | the same | ≤ 1 frame | **problem** |
| Client (simulated proxies) | late by the one-way delay + up to 2 frames (p99 83 ms at 100 ms round trip, 149 ms at 200) | the same, plus **7–140 duplicate events per 1,000** at every latency | as late (started by the same message) | **problem** |

![Client duplicates, NQ vs GAS](Media/chart_client_duplicates.png)

Nothing was missed at defaults on any role. **UE-308913** (repeated notify-state begin/end on servers, reported in 5.6.1): **not reproduced on 5.8.4**, 0 repeats in about 5,000 server windows, including the remote player's (`09` S4-c).

## Recorded demonstration

A 4K cinematic and a 1080p60 real-time recording of the Showcase build, described below and in [Media/README.md](Media/README.md). The videos are not in git; they are in the portfolio's shared drive folder. Planned and still open: the side-by-side recording on a client at 200 ms, which needs the client side (S7).

## Showcase

| | |
|---|---|
| ![](Media/Screenshots/Annotated/01_overview_annotated_web.jpg) | ![](Media/Screenshots/Annotated/02_problem_annotated_web.jpg) |

![Two real-time runs of the same schedule: impacts from the notifies, then from the event clock](Media/Screenshots/Annotated/09_before_after_web.jpg)

Six fighters strike hanging tyres in a brick courtyard after rain. All of them are due to hit in the same frame of a 2.5 s cycle. It is a separate map with separate actors ([05, Part H](Explanation/05_Line_By_Line_Code_Explanation.md)); the bench map and the bench package don't contain it.
- **Colours:** teal is the event clock, orange the anim notify, a white tick the due time.
- **The dial** at each fighter's feet has one segment per frame: the inner ring shows when the clock fired, the outer ring when the notify did.
- **The sparks** follow one of the two paths: the notifies in "before", the clock in "after". The animation runs at the bench's update rate 4 in both.
- **The rings behind the walker** are footsteps: two rings apart are the distance walked between the two firings.
- **Videos:** `AnimEventClock_Cinematic_4K.mp4` (3840×2160, 30 fps: Movie Render Queue shots, one real-time clip and the bench card) and `AnimEventClock_Gameplay_1080p60.mp4` (two real-time takes of the packaged build with the same schedule, joined with a plain cut: impacts from the notifies, then from the clock).
- **Stills:** 12 at 3840×2160 (16 spatial samples), 6 of them annotated; the 1920 px copies are in [Media/Screenshots](Media/README.md).

**Honesty note.** The Showcase is for show and measures nothing. Every number in a caption, card or label is copied from the results above (batch `2026-11-21_105804_final`). The strike errors on screen in the real-time media are those runs' own and are labelled illustrative. How the recording was checked: [08 §2](Explanation/08_Debugging_And_Profiling.md); every job and render time: [09, Stage B](Explanation/09_Testing_And_Benchmarks.md#stage-b--showcase-media-2026-12-23-media-only-no-result-changed). Art and audio credits: [CREDITS.md](CREDITS.md).

## Why studios care

Animation appears in 11 of 57 reviewed gameplay postings: Respawn (Lead Animation Engineer), The Coalition (Senior Gameplay Animation Engineer, UE5), Hangar 13 (GAS + animation), Ubisoft Montréal (animation programmer on a UE multiplayer team). Hitman: Absolution's animation-vs-steering authority trade-off is the same tension. Sources: [Explanation/Research/01_job_market.md](Explanation/Research/01_job_market.md), [02_technical_challenges.md](Explanation/Research/02_technical_challenges.md).

## Source code

The UE project is in [AnimEventClock/](AnimEventClock/) (UE 5.8.4, C++):
- the reusable system is the plugin `AnimEventClockCore` (runtime module + editor module for validation);
- the demo and benchmark code is in the game module `AnimEventClock` (+ an editor module for the demo-asset commandlet).

**Assets:** the demo character is the engine's tutorial mannequin, **referenced by path and never copied** into this repository (it is Starter Content under the Unreal Engine EULA). This is the project's reading of the EULA, not legal advice. **No engine or template content is ever committed.** The project's own montages are generated by a commandlet. See [01b #13](Explanation/01b_Research_Findings.md) and [the licence notes](Explanation/Phase2_Raw_Notes/D_existing_work_and_assets.md).

## Documentation

| File | Contents |
|---|---|
| [00_Project_Overview](Explanation/00_Project_Overview.md) | Identity, demonstration, presentation, industry relevance |
| [01_Problem_Analysis](Explanation/01_Problem_Analysis.md) | Problem, existing work, root-cause hypotheses, workload, configurations, metrics, success criteria, measurement plan |
| [01b_Research_Findings](Explanation/01b_Research_Findings.md) | Phase 2: verified engine behaviour (UE 5.8.4) and what it changed in the design |
| [02_System_Architecture](Explanation/02_System_Architecture.md) | Final v1.0: modules, classes, the playhead, replication and clock sync, per-frame flows, safety rules, rejected alternatives |
| [03_Implementation_Roadmap](Explanation/03_Implementation_Roadmap.md) | The small, ordered build steps; baselines captured before the event clock |
| [04](Explanation/04_CPP_Fundamentals.md) · [05](Explanation/05_Line_By_Line_Code_Explanation.md) · [06](Explanation/06_Unreal_APIs_And_Macros.md) | Language fundamentals, line-by-line code, APIs and macros, written step by step with the code (current to S6) |
| [09](Explanation/09_Testing_And_Benchmarks.md) | Every check and benchmark batch so far, with its job or batch name |
| [07](Explanation/07_Common_Mistakes.md) · [08](Explanation/08_Debugging_And_Profiling.md) · [10](Explanation/10_Interview_Questions.md) · [11](Explanation/11_Optimization_Decisions.md) · [12](Explanation/12_Future_Scalability.md) | Common mistakes, debugging and profiling, interview questions, optimisation candidates, future scalability |
| [Phase2_Raw_Notes/](Explanation/Phase2_Raw_Notes/README.md) | The Phase 2 audit trail, with every quote |
| [Research/](Explanation/Research/) | The portfolio-wide research this project draws on: job market, technical challenges, existing solutions, local engine verification |

## Folder layout

```text
P06_AnimEventClock\
├── README.md        ← this page (the project's portfolio page)
├── Explanation\     ← 00–12, raw research notes, portfolio research
├── Benchmarks\      ← Raw\ + Summaries\
├── Media\           ← diagrams, screenshots, demo video
├── Tools\           ← build, package, smoke, run and statistics scripts; showcase\ = the media pipeline
└── AnimEventClock\  ← the Unreal Engine project
```

## License

MIT, see [LICENSE](LICENSE). Unreal Engine itself, and any engine content this project references by path, is not included and is covered by Epic Games' own license. The Showcase uses CC0 art and audio and Epic's mannequins, none of which is in this repository; see [CREDITS.md](CREDITS.md).
