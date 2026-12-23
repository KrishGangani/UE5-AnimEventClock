"""Copy Epic's UE5 mannequin (mesh, materials, textures, skeleton, physics asset and unarmed animations) from the engine's
template resources into AnimEventClock/Content/Characters/Mannequins (git-ignored). Media only; no Unreal process needed.

    python -I Tools/showcase/copy_mannequins.py

Source: <UE_5.8>/Templates/TemplateResources/High/Characters/Content/Mannequins, the folder Epic's templates copy into a
new project as /Game/Characters/Mannequins. The assets keep that package path, so their references to each other resolve
unchanged. They are Epic content under the Unreal Engine EULA (not CC0): the one exception to the CC0 rule, allowed for
characters (CREDITS.md). The Showcase uses SKM_Manny_Simple and SKM_Quinn_Simple with the unarmed attacks, the walk and the
idle; the Showcase's own montages (ue_build_montages.py) are built from those sequences.
"""
import os
import shutil
import sys

SRC = r"C:\Program Files\Epic Games\UE_5.8\Templates\TemplateResources\High\Characters\Content\Mannequins"
HERE = os.path.dirname(os.path.abspath(__file__))
DEST = os.path.normpath(os.path.join(HERE, "..", "..", "AnimEventClock", "Content", "Characters", "Mannequins"))
# Only what the fighters need; control rigs, weapon and death animations are left out.
PARTS = ["Meshes", "Materials", "Textures", os.path.join("Rigs", "PA_Mannequin.uasset"),
         os.path.join("Anims", "Unarmed", "Attack"), os.path.join("Anims", "Unarmed", "Walk", "MF_Unarmed_Walk_Fwd.uasset"),
         os.path.join("Anims", "Unarmed", "MM_Idle.uasset")]


def main() -> int:
    copied = 0
    for part in PARTS:
        src = os.path.join(SRC, part)
        dst = os.path.join(DEST, part)
        if os.path.isdir(src):
            shutil.copytree(src, dst, dirs_exist_ok=True)
            copied += sum(len(f) for _, _, f in os.walk(src))
        else:
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copy2(src, dst)
            copied += 1
    print(f"OK: {copied} files -> {DEST}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
