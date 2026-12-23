"""Collect the Showcase screenshots (media only; plain Python + Pillow + ffmpeg, no engine).

    python -I make_stills.py raw
        Movie Render Queue 4K stills (the SEQ_Stills_<group> sequences rendered with CFG_Still) ->
        Portfolio/Screenshots/Raw/<nn>_<name>.png (full 3840x2160, git-ignored) and
        Media/Screenshots/Raw/<nn>_<name>_web.jpg (1920 px, committed).
    python -I make_stills.py debug
        Two frames of the real-time takes of the packaged build (1920x1080, with the scene's status lines): the frames
        after a strike that follows the notifies and after one that follows the event clock (DEBUG) -> the same two
        folders. Movie Render Queue cannot show the status lines: see Explanation/08, "Showcase media pipeline".
    python -I make_stills.py compare
        Before/after card: the two real-time frames side by side -> Annotated/09_before_after.
    python -I make_stills.py cover
        The 4:3 part of a still (COVER) used for the upload kit's cover -> _wip/cover_source.png (input of fiverr_kit.json).
    python -I make_stills.py annotated
        Runs Tools/annotate.py on Tools/showcase/annotations.json (full PNGs to Portfolio/Screenshots/Annotated) and copies
        the 1920 px _web.jpg files to Media/Screenshots/Annotated; then the real-time frames' captions.
Every file is written fresh by Pillow, so no metadata from the renderer is carried over.
Adapted from UE5-NetCostLab's Showcase pipeline.
"""
import json
import os
import shutil
import subprocess
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
RENDERS = os.path.join(ROOT, "AnimEventClock", "Saved", "MovieRenders")
FULL = os.path.join(ROOT, "Portfolio", "Screenshots")
WEB = os.path.join(ROOT, "Media", "Screenshots")
CAPTURES = os.path.join(ROOT, "Portfolio", "Video", "_capture")
COVER = ("02_row_profile", 0.62)              # the cover's still and the centre (share of the width) of its 4:3 part
TAKE = os.path.join(CAPTURES, "take_live_60.mkv")
# Real-time frames: (seconds from the cut between the takes, raw still, annotated name, which of make_videos.LABELS). The schedule's cycle
# is 2.5 s, both takes start at the start of one, and the strikes are due 1.158 s into it. Both frames show the
# same moment of the schedule, 13.80 s into each take, so the camera and the fighters are the same.
DEBUG = ((13.80 - 22.5, "13_live_before", "07_live_before_annotated", "before"),
         (13.80, "14_live_after", "08_live_after_annotated", "after"))
HUD_CROP = (50, 872, 690, 986)               # the status lines of a 1920x1080 real-time frame: source and strike errors


def save_pair(img, kind, stem):
    os.makedirs(os.path.join(FULL, kind), exist_ok=True)
    os.makedirs(os.path.join(WEB, kind), exist_ok=True)
    img = img.convert("RGB")
    img.save(os.path.join(FULL, kind, stem + ".png"), optimize=True)
    web = img.resize((1920, round(img.height * 1920 / img.width)), Image.LANCZOS)
    web.save(os.path.join(WEB, kind, stem + "_web.jpg"), quality=90, subsampling=0)
    print(f"{kind}/{stem}: {img.width}x{img.height}")


def raw():
    data = json.load(open(os.path.join(HERE, "shots.json"), encoding="utf-8"))
    for group in data["stills"]:
        folder = os.path.join(RENDERS, "SEQ_Stills_" + group["name"])
        for i, s in enumerate(group["cams"]):
            # Every still is a 2-frame camera cut; Movie Render Queue names the cuts "no shot(1)", "no shot(2)", ... (a
            # group with one camera: "no shot"). The second frame of each cut is kept: a follow camera takes its new
            # settings during the first frame, so that frame blends the previous still into this one. The camera's name
            # carries its number: "P05_crate_lamp" -> 05_crate_lamp.
            src = os.path.join(folder, f"no shot({i + 1}).{2 * i + 1:04d}.png")
            if not os.path.exists(src):
                src = os.path.join(folder, f"no shot.{2 * i + 1:04d}.png")
            if os.path.exists(src):
                number, name = s["name"].split("_", 1)
                save_pair(Image.open(src), "Raw", f"{number[1:]}_{name}")
            else:
                print("missing", src)


def grab(video, seconds):
    tmp = os.path.join(ROOT, "_wip", "frame.png")
    os.makedirs(os.path.dirname(tmp), exist_ok=True)
    subprocess.check_call(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-ss", f"{float(seconds):.3f}", "-i", video,
                           "-frames:v", "1", tmp])
    return Image.open(tmp).convert("RGB")


def debug():
    sys.path.insert(0, HERE)
    import make_videos
    for offset, raw_name, _, _ in DEBUG:
        save_pair(grab(TAKE, make_videos.switch_time() + offset), "Raw", raw_name)


def compare():
    """Before/after card from the real-time takes: each side is the whole frame at a third of its size and, under it, a 1:1
    part of the middle of the same frame and the game's own status lines. 1440x1080, so it also crops to 4:3 cleanly;
    the top-right corner stays empty for the upload kit's author mark. Nothing is drawn over the frames."""
    card = Image.new("RGB", (1440, 1080), (8, 7, 9))
    d = ImageDraw.Draw(card)
    fonts = os.path.join(ROOT, "Tools", "fonts")

    def tracked(x, y, text, f, fill, gap):
        for ch in text:
            d.text((x, y), ch, font=f, fill=fill)
            x += d.textlength(ch, font=f) + gap

    tracked(40, 44, "REAL-TIME CAPTURE  \u00b7  TWO RUNS  \u00b7  LIVE VALUES ILLUSTRATIVE",
            ImageFont.truetype(os.path.join(fonts, "Inter-Medium.ttf"), 15), (170, 170, 170), 3)
    f = ImageFont.truetype(os.path.join(fonts, "Inter-SemiBold.ttf"), 22)
    small = ImageFont.truetype(os.path.join(fonts, "Inter-Regular.ttf"), 17)
    w = 640
    sides = (("BEFORE  \u00b7  ANIM NOTIFIES", (255, 122, 74), "Bench: hits from 2.88 frames early to 3.88 frames late."),
             ("AFTER  \u00b7  EVENT CLOCK", (60, 220, 172), "Bench: never early, at most 1.00 frame late."))
    for k, (label, colour, note) in enumerate(sides):
        x = 40 + 720 * k
        frame = Image.open(os.path.join(FULL, "Raw", DEBUG[k][1] + ".png")).convert("RGB")
        tracked(x, 110, label, f, colour, 4)
        card.paste(frame.resize((w, 360), Image.LANCZOS), (x, 160))
        card.paste(frame.crop((900, 330, 1540, 690)), (x, 534))
        hud = frame.crop(HUD_CROP)
        h = round(hud.height * w / hud.width)
        card.paste(hud.resize((w, h), Image.LANCZOS), (x, 908))
        d.text((x, 908 + h + 16), note, font=small, fill=(190, 190, 190))
    save_pair(card, "Annotated", "09_before_after")


def cover():
    """The upload kit's cover uses a 4:3 part (2880x2160 of 3840x2160) of the still COVER. The lower half is darkened
    towards the bottom edge so the title and the numbers read over the ground; the cover is a designed image, the
    rendered still stays as it is."""
    out = os.path.join(ROOT, "_wip", "cover_source.png")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    name, centre = COVER
    img = Image.open(os.path.join(FULL, "Raw", name + ".png")).convert("RGB")
    left = min(max(round(centre * img.width) - 1440, 0), img.width - 2880)
    img = np.asarray(img.crop((left, 0, left + 2880, 2160)), dtype=np.float32)
    rows = np.linspace(0.0, 1.0, img.shape[0], dtype=np.float32)
    shade = 1.0 - 0.72 * np.clip((rows - 0.45) / 0.45, 0.0, 1.0) ** 1.2
    Image.fromarray(np.clip(img * shade[:, None, None], 0, 255).astype(np.uint8)).save(out)
    print("wrote", out)


def annotated():
    spec = os.path.join(HERE, "annotations.json")
    subprocess.check_call([sys.executable, "-I", os.path.join(ROOT, "Tools", "annotate.py"), spec])
    out = os.path.join(HERE, json.load(open(spec, encoding="utf-8"))["out_dir"])
    os.makedirs(os.path.join(WEB, "Annotated"), exist_ok=True)
    for f in os.listdir(out):
        if f.endswith("_web.jpg"):
            shutil.move(os.path.join(out, f), os.path.join(WEB, "Annotated", f))
            print("Annotated/" + f)
    debug_annotated()


def debug_annotated():
    """The real-time frames get the gameplay video's caption (make_videos.caption), not annotate.py's: that one sits
    bottom-left over a full-width gradient, which is where the game draws its status lines."""
    sys.path.insert(0, HERE)
    import make_videos
    tmp = os.path.join(ROOT, "_wip", "overlay.png")
    mark_font = ImageFont.truetype(os.path.join(ROOT, "Tools", "fonts", "Inter-Medium.ttf"), 14)
    for _, source, name, label in DEBUG:
        make_videos.caption(tmp, *make_videos.LABELS[label], 1920, 1080, dark=True, left=make_videos.LIVE_LEFT)
        img = Image.alpha_composite(Image.open(os.path.join(FULL, "Raw", source + ".png")).convert("RGBA"), Image.open(tmp))
        d = ImageDraw.Draw(img)
        mark = "KRISH GANGANI  \u00b7  UE5  \u00b7  ANIMEVENTCLOCK"
        x = 1920 - 95 - sum(d.textlength(ch, font=mark_font) + 3 for ch in mark)
        for ch in mark:
            d.text((x, 1050), ch, font=mark_font, fill=(255, 255, 255, 200))   # under the caption's note line
            x += d.textlength(ch, font=mark_font) + 3
        save_pair(img, "Annotated", name)


if __name__ == "__main__":
    {"raw": raw, "debug": debug, "compare": compare, "cover": cover, "annotated": annotated}.get(
        sys.argv[1] if len(sys.argv) > 1 else "", lambda: sys.exit(__doc__))()
