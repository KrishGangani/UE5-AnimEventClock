"""Assemble the Showcase videos (media only; Pillow + numpy + ffmpeg, no engine).

    python -I make_videos.py cards
        Title card, bench card, end card and the caption overlays (Inter, drawn by Pillow) -> Portfolio/Video/_parts/
    python -I make_videos.py retime
        Portfolio/Video/_capture/take_before_raw.mkv and take_after_raw.mkv (capture_gameplay.py: two runs of the same
        schedule, the impacts on the notifies in one and on the event clock in the other; every frame the game presented,
        with the time it reached the desktop) -> take_live_60.mkv: the same frames, in order, at a constant 60 fps, the
        second run after the first with a plain cut, plus take_live_60.json with the frame-pacing numbers of both.
    python -I make_videos.py gameplay
        Portfolio/Video/AnimEventClock_Gameplay_1080p60.mp4: the two takes, 1920x1080 at 60 fps, labelled "before" and
        "after"; ambience only. Then counts the repeated frames of the finished file
        (gameplay_repeats.json); it must pass the smoothness rule.
    python -I make_videos.py cinematic
        Portfolio/Video/AnimEventClock_Cinematic_4K.mp4: title, the Movie Render Queue shots (3840x2160, 30 fps), one clip
        of the real-time takes, the same seconds of both runs (scaled up from 1920x1080, labelled), the bench card, end card; 0.8 s
        cross-fades; CC0 ambience plus a quiet CC0 music bed.
Both files: H.264 High, yuv420p, +faststart, no metadata (-map_metadata -1, and the muxer's own tags are switched off).
Every number on a card or caption comes from one bench batch, 2026-11-21_105804_final (64 characters, 60 fps, two runs
per condition; Explanation/09); none comes from the Showcase.
Adapted from UE5-NetCostLab's Showcase pipeline; the cards, captions and cut are this project's.
"""
import json
import os
import shutil
import subprocess
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)     # python -I leaves the script's folder off the path
import measure_repeats  # noqa: E402  (same folder)
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
FONTS = os.path.join(ROOT, "Tools", "fonts")
VIDEO = os.path.join(ROOT, "Portfolio", "Video")
PARTS = os.path.join(VIDEO, "_parts")
CAPTURES = os.path.join(VIDEO, "_capture")
GAMEPLAY = os.path.join(VIDEO, "AnimEventClock_Gameplay_1080p60.mp4")
TAKE = os.path.join(CAPTURES, "take_live_60.mkv")
# The two raw takes and the seconds dropped from the start of each: past the stall Windows Graphics Capture starts with, up
# to the start of a 2.5 s cycle of the schedule, so the beat goes on across the cut and both show the same camera path.
HALVES = ((os.path.join(CAPTURES, "take_before_raw.mkv"), 1.95), (os.path.join(CAPTURES, "take_after_raw.mkv"), 1.93))
TAKE_SECONDS = 45.0    # length of the gameplay video: nine cycles of each take (a capture is 28 s; the end is spare)
# How a take's frames are placed on the 60 fps time line (placed): each frame goes to the 1/60 s slot of the moment
# it reached the desktop, never before the slot after the previous frame's. The arrival times jitter by a refresh or two
# of the 165 Hz desktop, so a frame is only moved later when it arrived more than JITTER_SLOTS of a slot after its own
# slot: jitter is absorbed, while a frame the game really delivered late leaves its earlier frame on screen longer, as
# it was. The output lasts as long as the take did, within JITTER_SLOTS / 60 s.
JITTER_SLOTS = 0.75
DUPLICATE = 0.02       # a raw frame that differs from the one before by less is the same frame delivered twice. Not 0.1, the
                       # threshold for the finished file: where the slow camera turns round, new frames differ by only 0.07
STALL_MS = 80.0        # a frame this long means the game or the capture stalled: record again
LIVE_LEFT = 2150       # the real-time captions start here (3840-wide units): right of the game's own status lines
HUD_LINE = (60, 880, 480, 34)   # x, y, w, h of the status line that names the impacts' source, orange or teal
RENDERS = os.path.join(ROOT, "AnimEventClock", "Saved", "MovieRenders")
AUDIO = os.path.join(ROOT, "AnimEventClock", "ArtSource", "url")
# Loudness as measured: crickets -27.5 LUFS (an 11 s loop), fire -40.6 LUFS (a 29 s loop), music -12.6 LUFS.
CRICKETS = os.path.join(AUDIO, "crickets_night", "crickets_1.mp3")
FIRE = os.path.join(AUDIO, "fireplace_loop", "fire.wav")
MUSIC = os.path.join(AUDIO, "tribal", "tribal.mp3")
ACCENT = (60, 220, 172)        # the event clock's teal, as in the scene
NOTIFY = (255, 122, 74)        # the notifies' orange-red
FADE = 0.8
ENCODE_TAIL = ["-map_metadata", "-1", "-fflags", "+bitexact", "-movflags", "+faststart"]
# The labels of the two takes: (kicker, title, note). The facts are the bench's (batch final, two runs); the numbers on
# screen are the takes' own and illustrative.
LABELS = {
    "before": ("Before  \u00b7  anim notifies", "Hits scatter.",
               "Bench: \u22122.88 to +3.88 frames. On-screen values: illustrative."),
    "after": ("After  \u00b7  event clock", "Hits land together.",
              "Bench: +0.03 to +1.00 frame. On-screen values: illustrative."),
}
# The cinematic, in order: ("card", file, seconds) | ("shot", name, seconds used, caption or None)
#   | ("live", start in each take, seconds, caption).
# 75.5 s of parts minus 11 cross-fades of 0.8 s = 66.7 s: inside the brief's 60-68 s.
CUT = [("card", "title.png", 4.5),
       ("shot", "S01_court", 6.0, None),
       ("shot", "S02_gate", 5.0, None),
       ("shot", "S03_row_notify", 7.0, "cap_before_4k.png"),
       ("shot", "S04_row_clock", 7.0, "cap_after_4k.png"),
       ("shot", "S05_dial", 7.0, "cap_dial_4k.png"),
       ("live", 12.5, 6.0, "cap_live_4k.png"),
       ("card", "bench.png", 7.5),
       ("shot", "S06_steps", 6.0, "cap_steps_4k.png"),
       ("shot", "S07_faces", 6.0, "cap_author_4k.png"),
       ("shot", "S08_high", 6.0, "cap_honest_4k.png"),
       ("card", "end.png", 7.5)]


def font(name, size):
    return ImageFont.truetype(os.path.join(FONTS, name), size)


def tracked(d, xy, text, f, fill, tr):
    x, y = xy
    for ch in text:
        d.text((x, y), ch, font=f, fill=fill)
        x += d.textlength(ch, font=f) + tr


def card(path, lines, w=3840, h=2160):
    """lines: (kind, text) drawn top to bottom, left-aligned at a fixed margin, vertically centred as a block."""
    s = w / 3840
    img = Image.new("RGB", (w, h), (8, 7, 9))
    d = ImageDraw.Draw(img)
    styles = {"kicker": (font("Inter-SemiBold.ttf", int(36 * s)), ACCENT, 8, 90),
              "title": (font("InterDisplay-Light.ttf", int(210 * s)), (255, 255, 255), 0, 290),
              "head": (font("InterDisplay-Light.ttf", int(120 * s)), (255, 255, 255), 0, 190),
              "sub": (font("Inter-Regular.ttf", int(58 * s)), (255, 255, 255, 215), 0, 96),
              "fact": (font("InterDisplay-Light.ttf", int(64 * s)), (235, 235, 235), 0, 92),
              "note": (font("Inter-Regular.ttf", int(36 * s)), (170, 170, 170), 0, 60),
              "gap": (None, None, 0, 60),
              "author": (font("Inter-Medium.ttf", int(32 * s)), (190, 190, 190), 7, 60)}
    total = sum(int(styles[k][3] * s) for k, _ in lines)
    x, y = int(300 * s), (h - total) // 2
    for kind, text in lines:
        f, fill, tr, step = styles[kind]
        if f is not None:
            if kind == "kicker":
                d.rectangle([x, y - int(40 * s), x + int(120 * s), y - int(36 * s)], fill=ACCENT)
            if tr:
                tracked(d, (x, y), text.upper(), f, fill, int(tr * s))
            else:
                d.text((x, y), text, font=f, fill=fill)
        y += int(step * s)
    img.save(path)


def bench_card(path, w=3840, h=2160):
    """The batch's three paths side by side, as plain figures: both runs of a condition gave the same fire hash."""
    img = Image.new("RGB", (w, h), (8, 7, 9))
    d = ImageDraw.Draw(img)
    x0 = 300
    d.rectangle([x0, 250, x0 + 120, 254], fill=ACCENT)
    tracked(d, (x0, 290), "MEASURED ON THE BENCH  \u00b7  64 CHARACTERS, 60 FPS  \u00b7  TWO IDENTICAL RUNS",
            font("Inter-SemiBold.ttf", 36), ACCENT, 8)
    d.text((x0, 370), "When does an animation event fire?", font=font("InterDisplay-Light.ttf", 130), fill=(255, 255, 255))
    cols = (x0, x0 + 1290, x0 + 2080, x0 + 2790)
    head = font("Inter-SemiBold.ttf", 32)
    for x, label, colour in zip(cols, ("ANIMATION UPDATED EVERY 4TH FRAME", "ANIM NOTIFIES", "EVENT CLOCK", "TIMERS"),
                                ((170, 170, 170), NOTIFY, ACCENT, (170, 170, 170))):
        tracked(d, (x, 690), label, head, colour, 6)
    rows = (("Hits and window starts, p99", "3.88 frames", "1.00 frame", "0.88 frame"),
            ("Earliest / latest hit", "\u22122.88 / +3.88", "+0.03 / +1.00", "0.00 / +0.88"),
            ("Window ends, p99", "6.88 frames", "0.88 frame", "0.88 frame"),
            ("Missed / duplicate events", "0 / 0", "0 / 0", "0 / 0"))
    big = font("InterDisplay-Light.ttf", 76)
    for k, row in enumerate(rows):
        y = 790 + k * 165
        d.line([x0, y - 26, w - 300, y - 26], fill=(48, 46, 50), width=2)
        for x, text in zip(cols, row):
            d.text((x, y), text, font=big, fill=ACCENT if x == cols[2] and k < 3 else (235, 235, 235))
    note = font("Inter-Regular.ttf", 34)
    lines = ("Error = fired minus due, in 60 fps frames (16.67 ms); 1,192 expected events per run. Batch 2026-11-21_105804_final.",
             "At engine defaults notifies are fine for hits (p99 1.00 frame) and late for window ends (1.88 frames).",
             "Timers are as accurate. The clock's gain is timer-grade timing while the events stay authored in the montage.",
             "Authority only: the replicated client side is not built, and no other frame rate or condition was run with the clock.")
    for k, text in enumerate(lines):
        d.text((x0, 1530 + k * 58), text, font=note, fill=(170, 170, 170))
    img.save(path)


def caption(path, kicker, title, note, w=3840, h=2160, dark=False, left=190):
    """Transparent overlay: a caption at the bottom over a soft gradient, starting `left` (in 3840-wide units) from the left
    edge. dark: a stronger gradient, for the real-time clips (their own debug text is bright). With left > 190 the
    gradient also fades out towards the left, so the game's status lines in the bottom-left corner of the real-time picture
    stay as bright as the game drew them."""
    s = w / 3840
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    grad = Image.new("L", (1, h), 0)
    for y in range(int(h * 0.62), h):
        t = max(0.0, (y - h * 0.62) / (h * 0.38))
        grad.putpixel((0, y), int((235 if dark else 185) * t ** (1.1 if dark else 1.5)))
    shade = Image.new("RGBA", (w, h), (0, 0, 0, 255))
    alpha = np.asarray(grad.resize((w, h)), dtype=np.float32)
    if left > 190:
        columns = np.arange(w, dtype=np.float32)
        ramp = np.clip((columns - (left - 560) * s) / (600 * s), 0.0, 1.0)
        alpha *= (ramp * ramp * (3 - 2 * ramp))[None, :]            # smoothstep: no visible edge
    shade.putalpha(Image.fromarray(alpha.astype(np.uint8)))
    img = Image.alpha_composite(img, shade)
    d = ImageDraw.Draw(img)
    x, y = int(left * s), h - int(430 * s)
    d.rectangle([x, y, x + int(120 * s), y + int(4 * s)], fill=ACCENT + (255,))
    tracked(d, (x, y + int(48 * s)), kicker.upper(), font("Inter-SemiBold.ttf", int(34 * s)), (255, 255, 255, 220), int(7 * s))
    d.text((x, y + int(110 * s)), title, font=font("InterDisplay-Light.ttf", int(110 * s)), fill=(255, 255, 255, 255))
    d.text((x, y + int(260 * s)), note, font=font("Inter-Regular.ttf", int(36 * s)), fill=(255, 255, 255, 170))
    img.save(path)


def cards():
    os.makedirs(PARTS, exist_ok=True)
    card(os.path.join(PARTS, "title.png"), [
        ("kicker", "Project 06  \u00b7  Unreal Engine 5.8  \u00b7  C++"), ("title", "AnimEventClock"),
        ("sub", "Animation events that fire on the gameplay clock"), ("gap", ""), ("author", "Krish Gangani")])
    bench_card(os.path.join(PARTS, "bench.png"))
    card(os.path.join(PARTS, "end.png"), [
        ("kicker", "Measured on the bench  \u00b7  animation updated every 4th frame"), ("title", "AnimEventClock"),
        ("fact", "Anim notifies: hits from 2.88 frames early to 3.88 late, window ends up to 6.88 late"),
        ("fact", "Event clock: never early, at most 1.00 frame late, 0 missed, 0 duplicates"),
        ("fact", "The events stay where designers put them: in the montage"), ("gap", ""),
        ("note", "Authority only. Timers are as accurate. Not built: replication and clock sync. Not measured: clients, 30 and 144 fps, cost per event."),
        ("note", "The courtyard is for show, not a benchmark. Art: Poly Haven (CC0)  \u00b7  Music: Of Far Different Nature (CC0)  \u00b7  Crickets: Wolfgang_ (CC0)"),
        ("note", "Fire: PagDev (CC0)  \u00b7  Mannequins and animations: Epic Games"),
        ("gap", ""), ("author", "Krish Gangani")])
    uro = "Movie render, animation updated every 4th frame. "
    for name, text in {
        "before": ("Before  \u00b7  impacts follow the anim notifies  \u00b7  half speed", "One beat. The hits scatter.",
                   uro + "Bench, same setting: hits from 2.88 frames early to 3.88 late."),
        "after": ("After  \u00b7  impacts follow the event clock  \u00b7  half speed", "Same beat. One frame.",
                  uro + "Bench, same runs: never early, at most 1.00 frame late, 0 missed, 0 duplicates."),
        "dial": ("The dial  \u00b7  one segment is one frame", "White: due. Teal: clock. Orange: notify.",
                 "Movie render, half speed. The dial draws this scene's own events; the results come from the bench."),
        "steps": ("Footsteps  \u00b7  half speed", "Every footfall is an authored event.",
                  "Teal ring: where the foot was when the clock fired. Orange ring: when the notify did."),
        "author": ("Authoring", "Designers still use the montage.",
                   "The clock reads the notifies already placed in the montage and fires them on gameplay time."),
        "honest": ("Honest limits", "Authority side only.",
                   "Replication and clock sync are designed, not built. The clock was run at 60 fps, at engine defaults and at update rate 4."),
    }.items():
        caption(os.path.join(PARTS, f"cap_{name}_4k.png"), *text)
    caption(os.path.join(PARTS, "cap_live_4k.png"), "Real time  \u00b7  two runs, same schedule", "Notifies, then the clock.",
            "1080p capture; the cut changes the run. On-screen values: illustrative.", dark=True, left=LIVE_LEFT)
    for name, text in LABELS.items():
        caption(os.path.join(PARTS, f"cap_take_{name}_1080.png"), *text, 1920, 1080, dark=True, left=LIVE_LEFT)
    print("cards written to", PARTS)


def find_switch(path):
    """The time in the 60 fps take at which the status line that names the impacts' source turns from orange to
    teal: the cut between the takes. Any other pattern means a take shows the wrong source."""
    x, y, w, h = HUD_LINE
    data = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-vf", f"crop={w}:{h}:{x}:{y},format=rgb24", "-f", "rawvideo", "-"],
                          capture_output=True, check=True).stdout
    px = np.frombuffer(data, dtype=np.uint8).reshape(-1, w * h, 3).astype(np.int16)
    lit = px.max(axis=2) > 140
    diff = np.where(lit, px[:, :, 1] - px[:, :, 0], 0).sum(axis=1)      # green minus red of the letters
    teal = diff > 0
    first = int(np.argmax(teal))
    if not teal.any() or teal[:first].any() or (~teal[first:]).any() or first == 0:
        sys.exit(f"{path}: no single orange-to-teal switch found in the status line")
    return first / 60.0


def placed(raw, trim, wanted):
    """Which frames of a raw take are written, and for how many frames of the 60 fps file each one stays.
    A raw take holds every frame the game presented, once, stamped with the time it reached the desktop. The desktop is
    composed at the display's refresh rate, so a frame of the 60 fps game stays up for a whole number of refreshes,
    16.7 ms on average. Sampling that at a fixed 60 Hz clock (ffmpeg's fps filter) repeats one frame and drops another
    every time two of them land in the same 16.7 ms slot, although the game made 60 frames every second. So the frames
    are kept in order and each one goes to the 1/60 s slot of its arrival, never before the slot after the previous
    frame's, with JITTER_SLOTS of tolerance for the desktop's arrival jitter. Nothing is interpolated or dropped; a frame
    the game delivered late leaves the frame before it on screen for longer, as it was (the json lists every frame shown
    for 2 or more slots). A gap of STALL_MS or more stops the script (record again).
    Returns ({packet index: frames on screen}, the pacing numbers)."""
    raw_meta = json.load(open(os.path.splitext(raw)[0] + ".json", encoding="utf-8"))
    pts = sorted(float(x) for x in subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "packet=pts_time", "-of", "csv=p=0", raw],
        capture_output=True, text=True, check=True).stdout.split())
    diffs, _ = measure_repeats.frame_differences(raw)
    if len(diffs) + 1 != len(pts):
        sys.exit(f"{raw}: {len(pts)} packets but {len(diffs) + 1} decoded frames")
    pts = np.array(pts) - pts[0]
    new = np.concatenate([[True], diffs >= DUPLICATE])
    keep = np.flatnonzero(new & (pts >= trim))
    gaps = np.diff(pts[keep]) * 1000.0                          # how long each kept frame stayed up
    slots = (pts[keep] - pts[keep[0]]) * 60.0                   # each kept frame's arrival, in 1/60 s slots
    pos = np.zeros(len(keep), dtype=int)
    for i in range(1, len(keep)):
        pos[i] = max(pos[i - 1] + 1, int(np.floor(slots[i] - JITTER_SLOTS)))
    hold = np.concatenate([np.diff(pos), [1]])                  # output frames each kept frame stays on screen
    first_out = np.concatenate([[0], np.cumsum(hold)])          # the output frame each kept frame starts at
    if first_out[-1] < wanted:
        sys.exit(f"{raw}: only {first_out[-1]} output frames after the first {trim} s; {wanted} needed")
    used = int(np.searchsorted(first_out, wanted, side="left"))  # kept frames that are written
    keep, gaps, hold = keep[:used], gaps[:used], hold[:used]
    hold[-1] = wanted - first_out[used - 1]

    held = [{"seconds": round(float(first_out[i]) / 60.0, 3), "ms": round(float(gaps[i]), 1), "frames_held": int(hold[i])}
            for i in np.flatnonzero(hold[:-1] >= 2)]
    stalls = [round(float(g), 1) for g in gaps if g >= STALL_MS]
    refreshes = np.rint(gaps * raw_meta["capture_hz"] / 1000.0).astype(int)
    meta = {"source": os.path.basename(raw), "trim_seconds": trim, "frames": wanted, "captured_frames": int(len(pts)),
            "repeated_frames_skipped": int((~new[keep[0]:keep[-1] + 1]).sum()), "game_frames_written": used,
            "real_seconds": round(float(pts[keep[-1]] - pts[keep[0]]) + 1 / 60.0, 3), "capture_hz": raw_meta["capture_hz"],
            "refreshes_on_screen": {str(int(k)): int((refreshes == k).sum()) for k in np.unique(refreshes)},
            "gap_ms_mean_p99_max": [round(float(gaps.mean()), 2), round(float(np.percentile(gaps, 99)), 2),
                                    round(float(gaps.max()), 2)],
            "jitter_slots": JITTER_SLOTS, "output_repeats": int((hold - 1).sum()),
            "output_repeats_percent": round(100.0 * float((hold - 1).sum()) / wanted, 2),
            "longest_hold_frames": int(hold.max()), "held_frames": held}
    print(json.dumps({k: v for k, v in meta.items() if k != "held_frames"}, indent=1), flush=True)
    if stalls:
        sys.exit(f"{raw}: stalled frames: {stalls}: record again")
    if meta["output_repeats_percent"] >= 2.0 or meta["longest_hold_frames"] > 3:
        sys.exit(f"{raw}: the take fails the smoothness rule: record again")
    return {int(k): int(n) for k, n in zip(keep, hold)}, meta


def retime():
    """The two raw takes, each placed on the 60 fps time line (placed), written one after the other with a plain cut."""
    size = 1920 * 1080 * 3 // 2              # one yuv420p frame
    enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "yuv420p", "-s", "1920x1080",
                            "-framerate", "60", "-i", "-", "-c:v", "libx264", "-preset", "fast", "-crf", "10",
                            "-pix_fmt", "yuv420p", "-map_metadata", "-1", TAKE], stdin=subprocess.PIPE)
    parts = []
    for raw, trim in HALVES:
        times, meta = placed(raw, trim, int(round(TAKE_SECONDS * 30)))
        parts.append(meta)
        dec = subprocess.Popen(["ffmpeg", "-v", "error", "-i", raw, "-an", "-fps_mode", "passthrough", "-pix_fmt", "yuv420p",
                                "-f", "rawvideo", "-"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        index = 0
        while True:
            frame = dec.stdout.read(size)
            if len(frame) < size:
                break
            for _ in range(times.get(index, 0)):
                enc.stdin.write(frame)
            index += 1
        if dec.wait() != 0:
            sys.exit(f"ffmpeg could not read {raw}")
    enc.stdin.close()
    if enc.wait() != 0:
        sys.exit("ffmpeg failed")
    switch = round(find_switch(TAKE), 3)
    if abs(switch - TAKE_SECONDS / 2) > 0.001:
        sys.exit(f"the status line changes at {switch} s, not at the cut: a take shows the wrong source")
    json.dump({"seconds": TAKE_SECONDS, "switch_seconds": switch, "parts": parts},
              open(os.path.splitext(TAKE)[0] + ".json", "w", encoding="utf-8"), indent=1)
    print("wrote", TAKE, "cut at", switch, "s", flush=True)


def run(cmd):
    print(" ".join(cmd), flush=True)
    subprocess.check_call(cmd)


def repeats(path):
    """Repeated frames of the finished file (the first and last second are left out: the fades). It must keep the
    smoothness rule: under 2 % and no run of 3. A caption that fades makes held frames look new, so the same rule is also
    checked on the placement itself, take by take (placed)."""
    diffs, fps = measure_repeats.frame_differences(path)
    repeat = diffs < 0.1
    part = repeat[int(fps):len(repeat) - int(fps)]
    longest = run_length = 0
    for r in part:
        run_length = run_length + 1 if r else 0
        longest = max(longest, run_length)
    out = {"video": os.path.basename(path), "threshold": 0.1, "frames": int(len(part)), "repeated_frames": int(part.sum()),
           "repeated_percent": round(100.0 * float(part.sum()) / max(1, len(part)), 3), "longest_run": longest}
    out["pass"] = out["repeated_percent"] < 2.0 and longest < 3
    return out


def switch_time():
    return json.load(open(os.path.splitext(TAKE)[0] + ".json", encoding="utf-8"))["switch_seconds"]


def gameplay():
    switch, total, f = switch_time(), TAKE_SECONDS, 0.4
    inputs = ["-i", TAKE]
    for name in ("before", "after"):
        inputs.extend(["-loop", "1", "-framerate", "60", "-t", str(total), "-i", os.path.join(PARTS, f"cap_take_{name}_1080.png")])
    inputs.extend(["-stream_loop", "-1", "-i", CRICKETS, "-stream_loop", "-1", "-i", FIRE])
    chain = [f"[1:v]format=rgba,fade=t=in:st=0.4:d={f}:alpha=1,fade=t=out:st={switch - f:.3f}:d={f}:alpha=1[b]",
             f"[2:v]format=rgba,fade=t=in:st={switch:.3f}:d={f}:alpha=1[a]",
             "[0:v]setsar=1[t];[t][b]overlay=0:0:format=auto[tb];[tb][a]overlay=0:0:format=auto,"
             f"fade=t=in:d=0.5,fade=t=out:st={total - 1:.3f}:d=1,format=yuv420p[vout]",
             f"[3:a]volume=0.8[c];[4:a]volume=6.0[fi];[c][fi]amix=inputs=2:normalize=0,atrim=0:{total:.3f},"
             f"alimiter=limit=0.9,afade=t=in:d=2,afade=t=out:st={total - 3:.3f}:d=3[aout]"]
    run(["ffmpeg", "-hide_banner", "-y", *inputs, "-filter_complex", ";".join(chain), "-map", "[vout]", "-map", "[aout]",
         "-c:v", "libx264", "-profile:v", "high", "-preset", "slow", "-crf", "17", "-pix_fmt", "yuv420p", "-r", "60",
         "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-t", f"{total:.3f}", *ENCODE_TAIL, GAMEPLAY])
    result = repeats(GAMEPLAY)
    print(json.dumps(result, indent=1), flush=True)
    json.dump(result, open(os.path.join(CAPTURES, "gameplay_repeats.json"), "w", encoding="utf-8"), indent=1)
    if not result["pass"]:
        sys.exit("the gameplay video fails the smoothness rule")


def numbered(sequence):
    """The frames of a rendered shot as 0000, 0001, ... (hard links): a real-time shot renders every 2nd frame of its
    60 fps sequence, so Movie Render Queue numbers them 0000, 0002, 0004, ... Returns (ffmpeg pattern, frames)."""
    source, links = os.path.join(RENDERS, sequence), os.path.join(PARTS, sequence)
    shutil.rmtree(links, ignore_errors=True)
    os.makedirs(links)
    frames = sorted((f for f in os.listdir(source) if f.endswith(".png")), key=lambda f: int(f.split(".")[-2]))
    for k, f in enumerate(frames):
        os.link(os.path.join(source, f), os.path.join(links, f"{k:04d}.png"))
    return os.path.join(links, "%04d.png"), len(frames)


def cinematic():
    norm = "fps=30,scale=3840:2160:flags=lanczos,format=yuv420p,setsar=1,settb=AVTB"
    inputs, chains, durations, labels = [], [], [], []
    idx = 0
    for k, item in enumerate(CUT):
        kind, seconds, source = item[0], item[2], None
        if kind == "card":
            inputs.extend(["-loop", "1", "-framerate", "30", "-t", str(seconds), "-i", os.path.join(PARTS, item[1])])
            cap = None
        elif kind == "shot":
            pattern, count = numbered("SEQ_" + item[1])
            if count < seconds * 30:
                sys.exit(f"SEQ_{item[1]}: {count} frames, {seconds * 30:.0f} needed")
            inputs.extend(["-framerate", "30", "-t", str(seconds), "-i", pattern])
            cap = item[3]
        else:
            # The same seconds of both runs, one after the other: the same camera and the same beat, before and after.
            for start in (item[1], switch_time() + item[1]):
                inputs.extend(["-ss", f"{start:.3f}", "-t", str(seconds / 2), "-i", TAKE])
            chains.append(f"[{idx}:v][{idx + 1}:v]concat=n=2:v=1:a=0[live{k}]")
            idx += 1
            source, cap = f"live{k}", item[3]
        if cap:
            inputs.extend(["-loop", "1", "-framerate", "30", "-t", str(seconds), "-i", os.path.join(PARTS, cap)])
            chains.append(f"[{source or f'{idx}:v'}]{norm}[c{k}];[{idx + 1}:v]format=rgba,scale=3840:2160,fade=t=in:st=0.6:d=0.6:alpha=1,"
                          f"fade=t=out:st={seconds - 1.2:.2f}:d=0.6:alpha=1[o{k}];"
                          f"[c{k}][o{k}]overlay=0:0:format=auto,format=yuv420p,settb=AVTB[v{k}]")
            idx += 2
        else:
            chains.append(f"[{idx}:v]{norm}[v{k}]")
            idx += 1
        durations.append(seconds)
        labels.append(f"v{k}")
    prev, offset = labels[0], 0.0
    for k in range(1, len(labels)):
        offset += durations[k - 1] - FADE
        chains.append(f"[{prev}][{labels[k]}]xfade=transition=fade:duration={FADE}:offset={offset:.3f}[x{k}]")
        prev = f"x{k}"
    total = sum(durations) - FADE * (len(durations) - 1)
    chains.append(f"[{prev}]fade=t=in:d=1.0,fade=t=out:st={total - 1.5:.3f}:d=1.5[vout]")
    a, b, m = idx, idx + 1, idx + 2
    inputs.extend(["-stream_loop", "-1", "-i", CRICKETS, "-stream_loop", "-1", "-i", FIRE, "-i", MUSIC])
    chains.append(f"[{a}:a]atrim=0:{total:.3f},volume=0.45,afade=t=in:d=2,afade=t=out:st={total - 3:.3f}:d=3[cri];"
                  f"[{b}:a]atrim=0:{total:.3f},volume=5.0,afade=t=in:d=2,afade=t=out:st={total - 3:.3f}:d=3[fir];"
                  f"[{m}:a]atrim=0:{total:.3f},volume=0.3,afade=t=in:d=3,afade=t=out:st={total - 4:.3f}:d=4[mus];"
                  f"[cri][fir][mus]amix=inputs=3:normalize=0,alimiter=limit=0.9[aout]")
    out = os.path.join(VIDEO, "AnimEventClock_Cinematic_4K.mp4")
    print(f"cinematic: {total:.2f} s", flush=True)
    if not 60.0 <= total <= 68.0:
        sys.exit(f"cinematic: {total:.2f} s is outside the brief's 60-68 s; change CUT")
    run(["ffmpeg", "-hide_banner", "-y", *inputs, "-filter_complex", ";".join(chains), "-map", "[vout]", "-map", "[aout]",
         "-c:v", "libx264", "-profile:v", "high", "-preset", "slow", "-crf", "17", "-pix_fmt", "yuv420p", "-r", "30",
         "-c:a", "aac", "-b:a", "256k", "-ar", "48000", "-t", f"{total:.3f}", *ENCODE_TAIL, out])


if __name__ == "__main__":
    {"cards": cards, "retime": retime, "gameplay": gameplay, "cinematic": cinematic}.get(sys.argv[1] if len(sys.argv) > 1 else "",
                                                                             lambda: sys.exit(__doc__))()
