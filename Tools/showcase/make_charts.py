"""Draw the result charts and the architecture picture for the README and the portfolio folder.

    python -I Tools\\showcase\\make_charts.py

Reads the committed batch manifest Benchmarks\\Raw\\2026-11-21_105804_final_manifest.json and, for the distribution, the
raw event files of the batch (git-ignored: Benchmarks\\README.md). No number is typed here; Tools\\event_stats.py does the
matching, as in the bench. Writes
  Media\\timing_range.png          earliest, latest and p99 error of every path, at engine defaults and at update rate 4
  Media\\timing_distribution.png   every event's error at update rate 4, notifies against the event clock
  Media\\architecture.png          what fires an event on each path
plus the same pictures as Portfolio\\02_result_timing_range.png, 03_result_distribution.png and 04_architecture.png.
Adapted from UE5-NetCostLab's Showcase pipeline.
"""
import json
import os
import shutil
import sys

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
FONTS = os.path.join(HERE, "..", "fonts")
sys.path.insert(0, os.path.join(ROOT, "Tools"))          # python -I leaves it off the path
import event_stats  # noqa: E402

BATCH = "2026-11-21_105804_final"
RAW = os.path.join(ROOT, "Benchmarks", "Raw")
W, H, M = 2400, 1350, 120
SURFACE, INK, SOFT, FAINT, GRID = "#0E1116", "#F2F4F7", "#B4BBC6", "#8A93A1", "#262C36"
COLOURS = {"NQ": "#D95926", "AEC": "#1FA887", "T": "#8A93A1"}   # as in the scene: notify orange, clock teal; timers neutral
NAMES = {"NQ": "Anim notifies (Queued)", "AEC": "Event clock", "T": "Timers"}


def font(name, size):
    return ImageFont.truetype(os.path.join(FONTS, name + ".ttf"), size)


TITLE, SUB = font("InterDisplay-Light", 72), font("Inter-Regular", 34)
HEAD, LABEL, VALUE, NOTE = font("Inter-SemiBold", 36), font("Inter-Regular", 32), font("Inter-SemiBold", 30), font("Inter-Regular", 28)


def signed(v):
    return f"{v:+.2f}".replace("-", "\u2212")


def paragraph(d, x, y, text, f, fill, width, step):
    line = ""
    for word in text.split():
        trial = (line + " " + word).strip()
        if d.textlength(trial, font=f) > width:
            d.text((x, y), line, font=f, fill=fill)
            y, trial = y + step, word
        line = trial
    d.text((x, y), line, font=f, fill=fill)
    return y + step


def canvas(title, sub, footer):
    img = Image.new("RGB", (W, H), SURFACE)
    d = ImageDraw.Draw(img)
    d.text((M, 84), title, font=TITLE, fill=INK)
    paragraph(d, M, 186, sub, SUB, SOFT, W - 2 * M, 46)
    d.text((M, H - 76), footer, font=NOTE, fill=FAINT)
    d.text((W - M - d.textlength("Krish Gangani", font=NOTE), H - 76), "Krish Gangani", font=NOTE, fill=FAINT)
    return img, d


def measured_runs():
    with open(os.path.join(RAW, BATCH + "_manifest.json"), encoding="utf-8") as f:
        runs = [r for r in json.load(f)["runs"] if not r["priming"]]
    by_condition = {c: [r for r in runs if r["cond"] == c] for c in ("def", "uro4")}
    for c, rs in by_condition.items():
        assert len(rs) == 2 and len({r["stats"]["run"]["hash"] for r in rs}) == 1, f"{c}: expected two runs with one fire hash"
    return by_condition


def axis(d, x0, x1, lo, hi, y0, y1, zero_label=True):
    """Vertical grid at every frame, the target band [0, 1] shaded; returns the frame -> x function."""
    def px(v):
        return x0 + (v - lo) / (hi - lo) * (x1 - x0)
    d.rectangle((px(0), y0, px(1), y1), fill="#14231F")
    for v in range(lo, hi + 1):
        d.line((px(v), y0, px(v), y1), fill=INK if v == 0 else GRID, width=3 if v == 0 else 2)
        text = "due" if v == 0 and zero_label else signed(v)[:-3]
        d.text((px(v) - d.textlength(text, font=NOTE) / 2, y1 + 12), text, font=NOTE, fill=SOFT)
    return px


def timing_range(runs):
    img, d = canvas("When an animation event fires, against when it was due",
                    "Bar: earliest to latest event. Dot: 99th percentile of the error's size. In frames at 60 fps (16.67 ms); shaded: "
                    "within one frame. Every 4th frame: update-rate optimisation at rate 4. 64 characters, 1,192 expected events per run and path, two identical runs.",
                    f"Batch {BATCH}, UE 5.8.4, packaged Development")
    x0, x1, lo, hi = 800, W - M - 40, -3, 10
    y0, y1, y = 380, 1090, 392
    px = axis(d, x0, x1, lo, hi, y0, y1)
    for cond, cond_name in (("def", "Engine defaults"), ("uro4", "Updated every 4th frame")):
        for bucket, bucket_name in (("instant+begin", "hits and window starts"), ("end", "window ends")):
            d.text((M, y), cond_name, font=font("Inter-SemiBold", 28), fill=INK)
            d.text((M, y + 36), bucket_name, font=NOTE, fill=SOFT)
            for k, path in enumerate(("NQ", "AEC", "T")):
                s = runs[cond][0]["stats"]["paths"][path][bucket]["error_ms"]
                yy = y + 8 + k * 50
                d.text((x0 - 190 - 24, yy - 6), {"NQ": "Notifies", "AEC": "Event clock", "T": "Timers"}[path], font=NOTE, fill=SOFT)
                d.rounded_rectangle((px(s["min_frames"]), yy, max(px(s["max_frames"]), px(s["min_frames"]) + 8), yy + 22), 6, fill=COLOURS[path])
                c = px(s["abs_p99_frames"])
                d.ellipse((c - 9, yy + 2, c + 9, yy + 20), fill=SURFACE, outline=INK, width=4)
                if path != "T":
                    text = f"{signed(s['min_frames'])} to {signed(s['max_frames'])}   p99 {s['abs_p99_frames']:.2f}"
                    tx = px(s["max_frames"]) + 26
                    d.text((tx, yy - 8), text, font=VALUE, fill=INK)
            y += 176
            if y < y1:
                d.line((M, y - 14, x1, y - 14), fill=GRID, width=2)
    paragraph(d, M, 1160, "At engine defaults only the notifies' window ends miss the one-frame target. Timers are as accurate as the event clock; the "
              "clock's gain is that the events stay authored in the montage. Authority only; no other condition was run with the clock.",
              NOTE, SOFT, W - 2 * M, 42)
    return img


def errors_in_frames(name, path):
    """The error of the first fire of every expected event of one run, in frames, exactly as event_stats matches them."""
    prefix = os.path.join(RAW, name)
    head, actions = event_stats.read_csv(prefix + "_actions.csv")
    _, expected = event_stats.read_csv(prefix + "_expected.csv")
    _, events = event_stats.read_csv(prefix + "_events.csv")
    captured = {a["action"] for a in actions if int(a["in_capture"])}
    due = {(e["action"], e["key"]): float(e["due_game"]) for e in expected if e["action"] in captured and not int(e["interrupted"])}
    first = {}
    for e in events:
        k = (e["action"], e["key"])
        if e["path"] == path and k in due:
            first[k] = min(first.get(k, 1e9), float(e["game"]))
    assert len(first) == len(due), f"{name} {path}: {len(first)} of {len(due)} events fired"
    return [(first[k] - due[k]) / float(head["fixedstep"]) for k in due]


def distribution(runs):
    name = runs["uro4"][0]["name"]
    img, d = canvas("The same events in the same run, on two clocks",
                    "Animation updated every 4th frame (update-rate optimisation at rate 4). How many events fired how far from their due time, "
                    "in quarter-frame steps at 60 fps; shaded: within one frame.",
                    f"Run {name}")
    x0, x1, lo, hi = M + 90, W - M - 20, -3, 7
    data = {p: errors_in_frames(name, p) for p in ("NQ", "AEC")}
    counts = {}
    for p, values in data.items():
        s = runs["uro4"][0]["stats"]["paths"][p]["all"]
        assert len(values) == s["expected"], f"{p}: {len(values)} events, the manifest has {s['expected']}"
        bins = [0] * ((hi - lo) * 4)
        for v in values:
            # The small step back puts a fire exactly on an edge (the clock's latest, 1.00 frame) in the bin before it.
            bins[int((v - lo) * 4 - 0.01)] += 1
        counts[p] = bins
    top = max(max(b) for b in counts.values())
    for k, p in enumerate(("NQ", "AEC")):
        y0, y1 = 360 + k * 390, 640 + k * 390
        px = axis(d, x0, x1, lo, hi, y0, y1)
        d.text((x1 - d.textlength(f"{NAMES[p]}: {len(data[p]):,} events", font=HEAD), y0 + 4), f"{NAMES[p]}: {len(data[p]):,} events", font=HEAD, fill=INK)
        inside = sum(-1e-6 <= v <= 1.0 + 1e-4 for v in data[p])
        text = f"{inside:,} within one frame after due"
        d.text((x1 - d.textlength(text, font=LABEL), y0 + 56), text, font=LABEL, fill=SOFT)
        for i, n in enumerate(counts[p]):
            if n:
                a, b = px(lo + i / 4), px(lo + (i + 1) / 4)
                d.rounded_rectangle((a + 2, y1 - (y1 - y0) * n / top, b - 2, y1 - 2), 6, fill=COLOURS[p])
        d.line((x0, y1, x1, y1), fill=FAINT, width=2)
        for v in (0, 100, 200, 300):
            yy = y1 - (y1 - y0) * v / top
            d.text((x0 - 18 - d.textlength(str(v), font=NOTE), yy - 16), str(v), font=NOTE, fill=FAINT)
        print(p, len(data[p]), "events;", inside, "within one frame after due")
    paragraph(d, M, 1110, "Same montages, same actions, same frames: only what fires the event differs. No event was missed or fired twice on either path. "
              "Values left of \u201cdue\u201d are early: the event fired before its authored moment.", NOTE, SOFT, W - 2 * M, 42)
    return img


def box(d, rect, head, lines, edge=GRID):
    d.rounded_rectangle(rect, 18, fill="#151A21", outline=edge, width=3)
    x, y = rect[0] + 32, rect[1] + 26
    d.text((x, y), head, font=HEAD, fill=INK)
    y += 60
    for line in lines:
        y = paragraph(d, x, y, line, NOTE, SOFT, rect[2] - rect[0] - 64, 38) + 6
    assert y <= rect[3], f"text runs out of the box '{head}'"


def arrow(d, a, b, colour=FAINT):
    d.line((*a, *b), fill=colour, width=4)
    s = 1 if b[0] > a[0] else -1
    d.polygon([(b[0] + 4 * s, b[1]), (b[0] - 18 * s, b[1] - 12), (b[0] - 18 * s, b[1] + 12)], fill=colour)


def architecture():
    img, d = canvas("One authored event, two ways to fire it",
                    "The designer places a notify in the montage, as always. What changes is the clock that decides when it fires.",
                    "Teal: the plugin AnimEventClockCore. Not built: replication of the start time, clock sync, the editor validator.")
    clock, notify = COLOURS["AEC"], COLOURS["NQ"]
    box(d, (M, 480, 720, 900), "Montage",
        ["UAECEventNotify and UAECEventWindowNotifyState: a hit, or a window with a start and an end.", "One source of truth: no second asset."])
    box(d, (860, 340, 1560, 650), "Animation update",
        ["The mesh advances the montage when it updates: skipped or delayed by update-rate optimisation, visibility and the network role."], notify)
    box(d, (1700, 340, W - M, 650), "Notify path",
        ["The event fires in the frame in which the animation happened to update."], notify)
    box(d, (860, 730, 1560, 1110), "FAECMontageTimeline",
        ["The montage's events as a sorted list with stable ids, built from its own notifies when an action starts.",
         "Pure data: tested without a world. Handles play rate, sections and interruption."], clock)
    box(d, (1700, 730, W - M, 1110), "UAECEventClockComponent",
        ["A playhead driven by gameplay time fires each event once, in the first frame at or after its due time."], clock)
    arrow(d, (720, 590), (856, 590), notify)
    arrow(d, (720, 820), (856, 820), clock)
    arrow(d, (1560, 495), (1696, 495), notify)
    arrow(d, (1560, 920), (1696, 920), clock)
    return img


def main():
    runs = measured_runs()
    portfolio = os.path.join(ROOT, "Portfolio")
    os.makedirs(portfolio, exist_ok=True)
    for img, name, copy in ((timing_range(runs), "timing_range.png", "02_result_timing_range.png"),
                            (distribution(runs), "timing_distribution.png", "03_result_distribution.png"),
                            (architecture(), "architecture.png", "04_architecture.png")):
        path = os.path.join(ROOT, "Media", name)
        img.save(path, optimize=True)
        shutil.copyfile(path, os.path.join(portfolio, copy))
        print("wrote", path)


if __name__ == "__main__":
    main()
