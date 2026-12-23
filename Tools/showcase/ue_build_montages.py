"""Make the Showcase's montages from the mannequin's attack and walk sequences, with this project's markers (media only).

Runs inside the editor (UE 5.8.4 Python) through the queue, after copy_mannequins.py:
    Tools/showcase/ue_python.bat Tools/showcase/ue_build_montages.py
Writes /Game/Showcase/Montages/AM_SC_*. The markers are the plugin's own notify classes with the engine's default
(Queued) tick type, exactly as a designer would place them. Times are in seconds. The strike times were read from the
sequences (the frame in which the hand or foot is fastest and furthest forward) and moved to the middle of a 60 Hz frame,
so every fighter's strike is due half a frame before the same frame of the cycle.
The benchmark's montages (/Game/AEC/Montages) are never opened or changed.
"""
import unreal

SRC = "/Game/Characters/Mannequins/Anims/Unarmed"
OUT = "/Game/Showcase/Montages"
TRACK = "AEC"
MONTAGES = {
    "AM_SC_Punch": (f"{SRC}/Attack/MM_Attack_01", [("Commit", 0.15), ("HitWindow", 0.325, 0.183), ("HitR", 0.4083), ("Recover", 0.75)]),
    "AM_SC_Uppercut": (f"{SRC}/Attack/MM_Attack_02", [("Commit", 0.15), ("HitWindow", 0.342, 0.183), ("HitL", 0.4250), ("Recover", 0.75)]),
    "AM_SC_KickCombo": (f"{SRC}/Attack/MM_Attack_03", [("Commit", 0.108), ("KickWindow", 0.292, 0.15), ("KickR", 0.3583),
                                                        ("HitWindow", 0.742, 0.15), ("HitL", 0.8083), ("Recover", 1.25)]),
    "AM_SC_Charged": (f"{SRC}/Attack/MM_ChargedAttack", [("Commit", 0.5083), ("HitWindow", 1.025, 0.183), ("HitR", 1.1083), ("Recover", 1.508)]),
    "AM_SC_Walk": (f"{SRC}/Walk/MF_Unarmed_Walk_Fwd", [("StepR", 0.1083), ("StepL", 0.4917), ("StepR2", 0.8750), ("StepL2", 1.2417)]),
}
assets = unreal.EditorAssetLibrary
library = unreal.AnimationLibrary


def make(name, source, markers):
    path = f"{OUT}/{name}"
    if assets.does_asset_exist(path):
        assets.delete_asset(path)
    factory = unreal.AnimMontageFactory()
    factory.set_editor_property("source_animation", unreal.load_asset(source))
    montage = unreal.AssetToolsHelpers.get_asset_tools().create_asset(name, OUT, unreal.AnimMontage, factory)
    if not montage:
        raise RuntimeError(f"could not create {path}")
    library.add_animation_notify_track(montage, TRACK)
    for marker in markers:
        if len(marker) == 2:
            notify = library.add_animation_notify_event(montage, TRACK, marker[1], unreal.AECEventNotify)
        else:
            notify = library.add_animation_notify_state_event(montage, TRACK, marker[1], marker[2], unreal.AECEventWindowNotifyState)
        if not notify:
            raise RuntimeError(f"{name}: could not add {marker[0]}")
        notify.set_editor_property("event_name", marker[0])
    assets.save_loaded_asset(montage)
    unreal.log(f"SHOWCASE_MONTAGE {path}: {montage.get_play_length():.4f} s, {len(markers)} markers")


def main():
    unreal.AssetRegistryHelpers.get_asset_registry().scan_paths_synchronous(["/Game"], True)
    for name, (source, markers) in MONTAGES.items():
        make(name, source, markers)


main()
