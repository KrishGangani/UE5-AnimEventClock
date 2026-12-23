"""Render the Showcase's stills groups and camera moves with Movie Render Queue (media only; one queue job).

    python -I -u Tools/showcase/render_shots.py stills [--config CFG_Still] [--only Main ...]
    python -I -u Tools/showcase/render_shots.py shots  [--config CFG_Preview] [--only S01_court ...]
A shot's own "preset" in shots.json is used unless --config is given (previews); its "speed" chooses the preset's frame
step: _Step2 for real time, _Step1 for half speed (ue_build_sequences.py).

Every group or shot of Tools/showcase/shots.json is its own run of run_mrq.py (one start of the game per run) with the
options of its "args". A failure stops at the run that failed; the frames of the runs before it stay on disk.
Each run's wall time is printed, so the slowest shot's time per frame can be planned against the render budget.
Output: AnimEventClock/Saved/MovieRenders/SEQ_Stills_<group>/ and SEQ_<shot>/.
Adapted from UE5-NetCostLab's Showcase pipeline.
"""
import argparse
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("what", choices=["stills", "shots"])
    ap.add_argument("--config")
    ap.add_argument("--only", nargs="*")
    args = ap.parse_args()
    data = json.load(open(os.path.join(HERE, "shots.json"), encoding="utf-8"))
    prefix = "SEQ_Stills_" if args.what == "stills" else "SEQ_"
    default = "CFG_Still" if args.what == "stills" else "CFG_Final"
    for item in data[args.what]:
        if args.only and item["name"] not in args.only:
            continue
        seq = prefix + item["name"]
        preset = args.config or item.get("preset", default)   # --config (previews) wins over a shot's own preset
        if args.what == "shots":
            preset += "_Step1" if item["speed"] == 0.5 else "_Step2"
        extra = item.get("args", [])
        print(f"== {seq} {preset} {' '.join(extra)}", flush=True)
        start = time.time()
        code = subprocess.call([sys.executable, "-I", "-u", os.path.join(HERE, "run_mrq.py"), seq, preset, "--"] + extra)
        print(f"== {seq} {preset}: {time.time() - start:.1f} s", flush=True)
        if code != 0:
            print(f"{seq} failed with exit {code}", flush=True)
            return code
    return 0


if __name__ == "__main__":
    sys.exit(main())
