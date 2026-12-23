"""Render one Showcase Level Sequence with Movie Render Queue from the command line (media only; run it through the queue).

    python -I -u Tools/showcase/run_mrq.py SEQ_Stills_Main CFG_StillPreview [-- extra engine args]

The editor binary runs the map in -game mode and Movie Render Queue renders the sequence with the preset, then quits
(-LevelSequence= / -MoviePipelineConfig=: MovieRenderPipelineCommandLine.cpp:148,153). The benchmark director stays idle
(none of its switches is given), so nothing is measured or written.
Mesh distance fields (needed by Lumen's software tracing) are switched on for this process only; the project's own
config, which the benchmark uses, keeps the engine default.
Adapted from UE5-NetCostLab's Showcase pipeline.
"""
import argparse
import glob
import os
import subprocess
import sys

UE = r"C:\Program Files\Epic Games\UE_5.8\Engine\Binaries\Win64\UnrealEditor-Cmd.exe"
HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT_DIR = os.path.normpath(os.path.join(HERE, "..", "..", "AnimEventClock"))
UPROJECT = os.path.join(PROJECT_DIR, "AnimEventClock.uproject")
MAP = "/Game/Showcase/Maps/Showcase"
SHOWCASE_INI = "-ini:Engine:[/Script/Engine.RendererSettings]:r.GenerateMeshDistanceFields=True"
# Video memory: at 4K the scene must stay inside the 8 GB of the GPU, or every frame waits for memory traffic. Device-profile
# priority (-dpcvars=, DeviceProfileManager.cpp:737-768), so the Cinematic scalability level cannot raise them again.
# The courtyard has many shadowed lamps: at 4K they overflowed the 4,096-page shadow pool (missing shadows) and the 16 lights
# per pixel of the one-pass projection. One mip coarser local-light shadows fit the pool; 32 lights is the next size up
# (VirtualShadowMapArray.cpp:173,482).
MEMORY_CVARS = ("-dpcvars=r.Streaming.PoolSize=1800,r.Shadow.Virtual.MaxPhysicalPages=4096,"
                "r.Shadow.Virtual.ResolutionLodBiasLocal=1,r.Shadow.Virtual.OnePassProjection.MaxLightsPerPixel=32,"
                "r.VolumetricFog.GridPixelSize=16,r.VolumetricFog.GridSizeZ=64,r.TSR.History.ScreenPercentage=100")
# Movie Render Queue (and the sequence tools) for this process only (-EnablePlugins=, PluginManager.cpp:1546): the .uproject
# doesn't list them, because an enabled Movie Render Queue plugin makes every cook try to cook its editor-only widgets.
PLUGINS = "-EnablePlugins=PythonScriptPlugin,EditorScriptingUtilities,SequencerScripting,MovieRenderPipeline"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("sequence")
    ap.add_argument("preset")
    ap.add_argument("extra", nargs="*", help="extra engine arguments, passed through unchanged")
    args = ap.parse_args()

    out_dir = os.path.join(PROJECT_DIR, "Saved", "MovieRenders", args.sequence)
    for old in glob.glob(os.path.join(out_dir, "*.png")):
        os.remove(old)

    cmd = [UE, UPROJECT, MAP, "-game",
           f"-LevelSequence={'/Game/Showcase/Cinematics/' + args.sequence}.{args.sequence}",
           f"-MoviePipelineConfig={'/Game/Showcase/Cinematics/' + args.preset}.{args.preset}",
           "-windowed", "-resx=1280", "-resy=720", "-unattended", "-nosplash", "-nosound", "-log", "-stdout",
           SHOWCASE_INI, PLUGINS, MEMORY_CVARS] + args.extra
    print("RUN", " ".join(cmd), flush=True)
    code = subprocess.call(cmd)
    frames = sorted(glob.glob(os.path.join(out_dir, "*.png")))
    print(f"MRQ exit {code}; {len(frames)} frames in {out_dir}", flush=True)
    return code if code != 0 else (0 if frames else 3)


if __name__ == "__main__":
    sys.exit(main())
