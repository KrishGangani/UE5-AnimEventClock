"""Real-time capture of the Showcase for the gameplay video (media only; run it through the queue).

    python -I -u Tools/showcase/capture_gameplay.py --switch 900  --shadow-lamps 4 --out .../take_before_raw.mkv
    python -I -u Tools/showcase/capture_gameplay.py --switch 0.01 --shadow-lamps 4 --out .../take_after_raw.mkv
    python -I -u Tools/showcase/capture_gameplay.py --probe

One take of one run of the packaged Showcase build. The gameplay video joins two of them, a run on the notifies and one on
the event clock, recorded from the same moment of the same schedule (make_videos.py "retime"):
  1. The game opens the Showcase map live (-AECShowcaseLive, AECShowcaseDirector.h) in a borderless 1920x1080 window at
     the top-left of the display, capped at 60 fps, with the animation updated every 4th frame (the benchmark's "uro4"
     condition). Until --switch seconds of the schedule the impacts follow the anim notifies, after that the event clock;
     the fighters, the montages and the camera path are the same in every run. The status lines show both paths' strike
     errors all the time.
  2. --wait seconds after the schedule started (shaders, Lumen and the window settle), --seconds of the window are
     recorded with ffmpeg's gfxcapture source (Windows Graphics Capture: it follows the window, not the desktop). Every
     frame the game presents is written once, with the time it reached the desktop (-fps_mode passthrough; max_framerate =
     the display's refresh rate). make_videos.py "retime" turns the frames into a 60 fps file. NVENC, CQ 14.
  3. The game is stopped by its process id; <out>.json records the settings and when the switch happened in the take.
Probe (--probe): no recording. The run uses the CSV profiler (-csvCaptureFrames=, CsvProfiler.cpp:5177) and exits when it
  is complete (-ExitAfterCsvProfiling, :4309); the frame, game, render-thread and GPU times after --probe-skip frames
  are printed.
Render cost: --cvars is set for this process only, with device-profile priority (-dpcvars=,
  DeviceProfileManager.cpp:737-768). No config file is written.
The results of this project come from the benchmark batches (Benchmarks/), never from this capture.
Adapted from UE5-NetCostLab's and UE5-GCBudget's Showcase pipelines.
"""
import argparse
import csv
import ctypes
import datetime as dt
import glob
import json
import os
import re
import statistics
import subprocess
import sys
import time

# Per-monitor-v2 DPI awareness for this script, so window rectangles are physical pixels.
ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "Tools"))     # python -I leaves it off the path
import cpu_affinity  # noqa: E402
GAME_DIR = os.path.join(ROOT, "Build_Showcase", "Windows", "AnimEventClock")
EXE = os.path.join(GAME_DIR, "Binaries", "Win64", "AnimEventClock.exe")
CSV_DIR = os.path.join(GAME_DIR, "Saved", "Profiling", "CSV")
CAPTURES = os.path.join(ROOT, "Portfolio", "Video", "_capture")
MAP = "/Game/Showcase/Maps/Showcase"
W, H = 1920, 1080
TIMES = ("FrameTime", "GameThreadTime", "RenderThreadTime", "GPUTime")
START_LINE, SWITCH_LINE = "LogAECShowcase: Display: Cue 0:", "LogAECShowcase: Display: Live: impacts from the event clock"
STAMP = re.compile(r"^\[(\d{4})\.(\d\d)\.(\d\d)-(\d\d)\.(\d\d)\.(\d\d):(\d{3})\]")   # UTC (LogTimes=UTC is the engine's default)


def find_window(timeout_s):
    """The game's top-level window (class UnrealWindow) once its client area is W x H at the top-left of the screen and has
    kept the same size for three polls; (hwnd, client rect in pixels)."""
    user32 = ctypes.windll.user32
    end = time.time() + timeout_s
    hwnd, client, same = None, None, 0
    while time.time() < end:
        hwnd = user32.FindWindowW("UnrealWindow", None)
        if hwnd:
            rect = (ctypes.c_long * 4)()
            user32.GetClientRect(hwnd, rect)
            pt = (ctypes.c_long * 2)(0, 0)
            user32.ClientToScreen(hwnd, pt)
            now = (pt[0], pt[1], rect[2], rect[3])
            same = same + 1 if now == client else 0
            client = now
            if same >= 2 and client == (0, 0, W, H):
                break
        time.sleep(0.5)
    return hwnd, client


def keep_timer_resolution(pid):
    """Tells Windows to honour this process's 1 ms timer request always (SetProcessInformation, ProcessPowerThrottling,
    IGNORE_TIMER_RESOLUTION off). The engine's frame limiter sleeps until 2 ms before the frame is due (UnrealEngine.cpp,
    UpdateTimeAndHandleMaxTickRate) and asks for a 1 ms timer (WindowsPlatformMisc.cpp:1076); Windows 11 may ignore that
    for a process whose window is covered. A sleep then ends on the 15.6 ms timer: a 60 fps cap gave a 17/17/29 ms cycle."""
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.restype = ctypes.c_void_p
    kernel.SetProcessInformation.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_ulong]
    kernel.CloseHandle.argtypes = [ctypes.c_void_p]
    handle = kernel.OpenProcess(0x0200, False, pid)          # PROCESS_SET_INFORMATION
    state = (ctypes.c_ulong * 3)(1, 0x4, 0)                  # version, control mask, state mask
    ok = bool(handle) and bool(kernel.SetProcessInformation(handle, 4, state, ctypes.sizeof(state)))
    if handle:
        kernel.CloseHandle(handle)
    print("timer policy set" if ok else f"timer policy NOT set (error {ctypes.get_last_error()})", flush=True)


def keep_on_top(hwnd):
    """Puts the game's window above every other window without moving, sizing or activating it, so nothing covers it."""
    user32 = ctypes.windll.user32
    user32.SetWindowPos.argtypes = [ctypes.c_void_p, ctypes.c_void_p] + [ctypes.c_int] * 4 + [ctypes.c_uint]
    ok = user32.SetWindowPos(hwnd, ctypes.c_void_p(-1), 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010)   # NOSIZE, NOMOVE, NOACTIVATE
    print(f"window on top: {bool(ok)}", flush=True)


def display_refresh_hz():
    """The primary display's refresh rate (GetDeviceCaps VREFRESH = 116)."""
    hdc = ctypes.windll.user32.GetDC(0)
    hz = ctypes.windll.gdi32.GetDeviceCaps(hdc, 116)
    ctypes.windll.user32.ReleaseDC(0, hdc)
    return hz if hz > 1 else 60


def logged_time(log, text):
    """UTC time of the first log line that holds text, or None."""
    if os.path.exists(log):
        with open(log, encoding="utf-8", errors="replace") as f:
            for line in f:
                m = STAMP.match(line) if text in line else None
                if m:
                    y, mo, d, h, mi, s, ms = (int(g) for g in m.groups())
                    return dt.datetime(y, mo, d, h, mi, s, ms * 1000, tzinfo=dt.timezone.utc)
    return None


def game_command(args, log):
    # A packaged game is not DPI aware by default ([/Script/Engine.UserInterfaceSettings] bAllowHighDPIInGameMode=False,
    # BaseEngine.ini, read by FSlateApplication::InitHighDPI), so on a scaled display Windows would stretch the back
    # buffer. Turning it on for this run makes -ResX/-ResY physical pixels; -ForceRes stops the engine shrinking the window
    # to fit the work area (GameEngine.cpp:413-414). -novsync: UnrealEngine.cpp:2559. -FORCELOGFLUSH
    # (OutputDeviceFile.cpp:575) writes every log line at once, so this script sees the schedule start when it does.
    return [EXE, MAP, "-windowed", f"-ResX={W}", f"-ResY={H}", "-ForceRes", "-WinX=0", "-WinY=0",
            "-ini:Engine:[/Script/Engine.UserInterfaceSettings]:bAllowHighDPIInGameMode=True",
            "-ini:Game:[/Script/EngineSettings.GeneralProjectSettings]:bUseBorderlessWindow=True",
            "-ini:Engine:[/Script/Engine.RendererSettings]:r.GenerateMeshDistanceFields=True",
            "-AECShowcaseLive", f"-AECShowcaseRate={args.rate}", f"-AECShowcaseSwitch={args.switch:g}",
            f"-AECShowcaseShadowLamps={args.shadow_lamps}",
            # The engine's own on-screen warnings are off: they would sit in the picture. They stay in game.log.
            f"-ExecCmds=t.MaxFPS {args.max_fps},DisableAllScreenMessages", f"-abslog={log}", "-novsync", "-FORCELOGFLUSH", "-nosound", "-nosplash",
            "-traceautostart=0"] + \
        ([f"-dpcvars={args.cvars}"] if args.cvars else []) + \
        ([f"-csvCaptureFrames={args.probe_frames}", "-ExitAfterCsvProfiling"] if args.probe else [])


def summarize(values):
    v = sorted(values)
    return {"median": round(statistics.median(v), 2), "p99": round(v[int(0.99 * (len(v) - 1))], 2), "max": round(v[-1], 2)}


def report_probe(before, skip):
    new = sorted(set(glob.glob(os.path.join(CSV_DIR, "*.csv"))) - before, key=os.path.getmtime)
    if not new:
        print("probe: no CSV written", flush=True)
        return 3
    csv.field_size_limit(1 << 30)            # the CSV's last row holds the run's metadata in one long field
    with open(new[-1], newline="", encoding="utf-8", errors="replace") as f:
        rows = list(csv.reader(f))
    col = {name: rows[0].index(name) for name in TIMES}
    values = {name: [] for name in TIMES}
    for row in rows[1 + skip:]:
        try:
            frame = {k: float(row[i]) for k, i in col.items()}
        except (ValueError, IndexError):
            continue                          # the metadata rows at the end
        for k in TIMES:
            values[k].append(frame[k])
    frames = values["FrameTime"]
    print("PROBE", json.dumps({"frames": len(frames), "over_17_5_ms": sum(v > 17.5 for v in frames),
                               "over_25_ms": sum(v > 25.0 for v in frames), **{k: summarize(v) for k, v in values.items()}}), flush=True)
    return 0


def record(args, out, log, hwnd, client):
    """The game is running: wait for its schedule, record its window."""
    print(f"window {hwnd or 0:#x}, client area (x, y, w, h) = {client}", flush=True)
    if client != (0, 0, W, H):
        print(f"client area is not {W}x{H} at 0,0; refusing to record a scaled or clipped capture", flush=True)
        return 4, None
    end = time.time() + 60.0
    while logged_time(log, START_LINE) is None:
        if time.time() > end:
            print("the director never started its schedule", flush=True)
            return 5, None
        time.sleep(0.1)
    started = logged_time(log, START_LINE)
    time.sleep(max(0.0, args.wait - (dt.datetime.now(dt.timezone.utc) - started).total_seconds()))
    hz = display_refresh_hz()
    ff = ["ffmpeg", "-hide_banner", "-y", "-f", "lavfi",
          "-i", f"gfxcapture=hwnd={hwnd}:capture_cursor=0:max_framerate={hz},hwdownload,format=bgra",
          "-t", str(args.seconds), "-fps_mode", "passthrough", "-c:v", "h264_nvenc", "-preset", "p5", "-tune", "hq",
          "-rc", "vbr", "-cq", "14", "-b:v", "0", "-pix_fmt", "yuv420p", "-map_metadata", "-1", out]
    print("FFMPEG", " ".join(ff), flush=True)
    start = dt.datetime.now(dt.timezone.utc)
    # High priority: a recorder that is scheduled late loses frames the game did present.
    code = subprocess.call(ff, creationflags=subprocess.HIGH_PRIORITY_CLASS)
    switched = logged_time(log, SWITCH_LINE)
    return code, {"capture_start_utc": start.isoformat(), "seconds": args.seconds, "wait_seconds": args.wait,
                  "switch_capture_seconds": round((switched - start).total_seconds(), 3) if switched else None,
                  "max_fps": args.max_fps, "anim_update_rate": args.rate, "shadow_lamps": args.shadow_lamps,
                  "pace": args.pace, "cvars": args.cvars, "capture_hz": hz, "ffmpeg_exit": code}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seconds", type=float, default=28.0)
    ap.add_argument("--wait", type=float, default=15.0, help="seconds between the start of the schedule and the recording")
    ap.add_argument("--switch", type=float, default=900.0,
                    help="-AECShowcaseSwitch: schedule time from which the impacts follow the clock")
    ap.add_argument("--rate", type=int, default=4, help="-AECShowcaseRate: animation update rate (4 = the bench's uro4)")
    ap.add_argument("--shadow-lamps", type=int, default=-1, help="-AECShowcaseShadowLamps: lamps that keep their shadows (-1: all)")
    ap.add_argument("--max-fps", type=int, default=60)
    ap.add_argument("--cvars", default="", help="-dpcvars= for this process only")
    ap.add_argument("--pace", nargs="*", default=["timer", "top"], choices=["pin", "timer", "top"],
                    help="what keeps the frame limiter exact: the timer policy, the window on top, performance cores only")
    ap.add_argument("--probe", action="store_true")
    ap.add_argument("--probe-frames", type=int, default=3600)
    ap.add_argument("--probe-skip", type=int, default=1200, help="first frames of the probe left out (warm-up)")
    ap.add_argument("--out", default=os.path.join(CAPTURES, "take_before_raw.mkv"))
    args = ap.parse_args()
    os.makedirs(CAPTURES, exist_ok=True)
    log = os.path.join(CAPTURES, "game.log")
    if os.path.exists(log):
        os.remove(log)
    csv_before = set(glob.glob(os.path.join(CSV_DIR, "*.csv")))
    command = game_command(args, log)
    print("GAME", " ".join(command), flush=True)
    if "pin" in args.pace:                    # the game inherits this script's cores: the performance cores, as on the bench
        cpu_affinity.pin_self(cpu_affinity.performance_core_mask() or 0xFFFF)
    game = subprocess.Popen(command)
    meta = None
    try:
        if "timer" in args.pace:
            keep_timer_resolution(game.pid)
        hwnd, client = find_window(120)
        if "top" in args.pace and hwnd:
            keep_on_top(hwnd)
        if args.probe:
            game.wait(timeout=400)
            return report_probe(csv_before, args.probe_skip)
        code, meta = record(args, args.out, log, hwnd, client)
    finally:
        if game.poll() is None:
            subprocess.call(["taskkill", "/T", "/F", "/PID", str(game.pid)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            game.wait(timeout=30)              # until it is gone it holds game.log open
    if meta:
        with open(os.path.splitext(args.out)[0] + ".json", "w", encoding="utf-8") as f:
            json.dump(meta, f, indent=1)
        print("META", json.dumps(meta), flush=True)
        if meta["switch_capture_seconds"] is None and args.switch < args.wait + args.seconds:
            print("the switch to the event clock is not in the log", flush=True)
            return code or 6
    return code


if __name__ == "__main__":
    sys.exit(main())
