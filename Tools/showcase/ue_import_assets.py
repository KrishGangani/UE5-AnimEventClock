"""Import the Showcase art (AnimEventClock/ArtSource, fetched by Tools/fetch_assets.py) into /Game/Showcase/Art.

Runs inside the editor (UE 5.8.4 Python), through the queue:
    Tools/showcase/ue_python.bat Tools/showcase/ue_import_assets.py

- glTF models go through Interchange with copies of Epic's default glTF pipeline stack (BaseEngine.ini,
  ContentImportSettings): Nanite on, no collision (nothing in the Showcase collides), every mesh a static mesh.
  * Single objects (a barrel, the stove, the gate) combine their parts into one static mesh.
  * KITS (the factory facade, the gutters) and objects that come in variants keep each part as its own static mesh
    (combine = DoNotCombine) with its own origin (bake_meshes off), so the scene script can put the parts together.
- Poly Haven marks glass alphaMode BLEND (translucent), which Nanite cannot draw, so the script imports a copy of such a
  .gltf with BLEND changed to MASK (cut-off 0.5), written next to the original as <name>_mask.gltf. The scene script
  gives the facade's glass its own material. The downloaded file itself is never changed (its hash is pinned in
  Tools/assets_lock.json).
- Poly Haven texture sets (their glTF is only a preview sphere) import as plain textures: normal maps as TC_NORMALMAP,
  roughness and the packed AO/roughness/metal map linear.
- The HDRI imports as a long-lat cube map (the texture pipeline's default), used by the sky dome and the fog.
Writes Saved/showcase_import_report.json: every static mesh with its bounds and material slots (the scene script uses it).
Adapted from UE5-NetCostLab's Showcase pipeline (the kits with their own origins are new).
"""
import glob
import json
import os

import unreal

PROJECT = os.path.normpath(unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_dir()))
ART = os.path.join(PROJECT, "ArtSource")
DEST = "/Game/Showcase/Art"
PIPE_COMBINED = "/Game/Showcase/Import/PL_ShowcaseGLTFCombined"
PIPE_SEPARATE = "/Game/Showcase/Import/PL_ShowcaseGLTFSeparate"
GLTF_PIPE = "/Interchange/Pipelines/DefaultGLTFPipeline.DefaultGLTFPipeline"
TEXTURE_SETS = {"floor_pattern_02", "castle_brick_07", "damaged_plaster", "rough_wood"}
KITS = {"modular_factory_facade", "modular_metal_gutter", "rollershutter_door", "rollershutter_window_01",
        "wooden_crate_01", "wooden_crate_02", "water_manhole_cover"}

assets = unreal.EditorAssetLibrary
manager = unreal.InterchangeManager.get_interchange_manager_scripted()


def log(msg):
    unreal.log("SHOWCASE_IMPORT " + msg)


def pipeline_copy(path: str, combine, bake: bool) -> str:
    if not assets.does_asset_exist(path):
        source = unreal.load_asset("/Interchange/Pipelines/DefaultGLTFAssetsPipeline.DefaultGLTFAssetsPipeline")
        assets.duplicate_loaded_asset(source, path)
    pipe = unreal.load_asset(path)
    mesh = pipe.get_editor_property("mesh_pipeline")
    mesh.set_editor_property("combine_static_meshes_behavior", combine)
    mesh.set_editor_property("build_nanite", True)
    mesh.set_editor_property("collision", False)   # bCollision: no collision shapes
    common = pipe.get_editor_property("common_meshes_properties")
    common.set_editor_property("force_all_mesh_as_type", unreal.InterchangeForceMeshType.IFMT_STATIC_MESH)
    common.set_editor_property("bake_meshes", bake)
    assets.save_asset(path, only_if_is_dirty=False)
    return pipe.get_path_name()


def masked_copy(gltf: str) -> str:
    """The .gltf itself, or a sibling copy with every BLEND material turned into MASK (same buffers and textures)."""
    data = json.load(open(gltf, encoding="utf-8"))
    changed = False
    for m in data.get("materials", []):
        if m.get("alphaMode") == "BLEND":
            m["alphaMode"] = "MASK"
            m["alphaCutoff"] = 0.5
            changed = True
    if not changed:
        return gltf
    out = gltf[:-5] + "_mask.gltf"
    with open(out, "w", encoding="utf-8") as f:
        json.dump(data, f)
    return out


def import_file(path: str, content_path: str, pipelines=None) -> None:
    params = unreal.ImportAssetParameters()
    params.is_automated = True
    params.replace_existing = True
    if pipelines:
        params.override_pipelines = [unreal.SoftObjectPath(p) for p in pipelines]
    source = manager.create_source_data(path)
    ok = manager.import_asset(content_path, source, params)
    log(f"{'ok  ' if ok else 'FAIL'} {os.path.basename(path)} -> {content_path}")


def set_texture(path: str, normal: bool, srgb: bool) -> None:
    tex = unreal.load_asset(path)
    if not tex:
        return
    if normal:
        tex.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_NORMALMAP)
        tex.set_editor_property("flip_green_channel", True)   # Poly Haven's nor_gl maps: OpenGL green, Unreal reads DirectX
    tex.set_editor_property("srgb", srgb)
    assets.save_asset(path, only_if_is_dirty=False)


def main():
    # A commandlet doesn't scan the asset registry up front; scan the folders this script reads or lists.
    unreal.AssetRegistryHelpers.get_asset_registry().scan_paths_synchronous(["/Game", "/Interchange"], True)
    combined = pipeline_copy(PIPE_COMBINED, unreal.InterchangeCombineStaticMeshesBehavior.ALL, True)
    separate = pipeline_copy(PIPE_SEPARATE, unreal.InterchangeCombineStaticMeshesBehavior.DO_NOT_COMBINE, False)
    for gltf in sorted(glob.glob(os.path.join(ART, "polyhaven", "*", "*.gltf"))):
        if gltf.endswith("_mask.gltf"):
            continue
        asset_id = os.path.basename(os.path.dirname(gltf))
        if asset_id in TEXTURE_SETS:
            for tex in sorted(glob.glob(os.path.join(os.path.dirname(gltf), "textures", "*.jpg"))):
                import_file(tex, f"{DEST}/{asset_id}")
        else:
            pipe = separate if asset_id in KITS else combined
            import_file(masked_copy(gltf), f"{DEST}/{asset_id}", [pipe, GLTF_PIPE])
    for hdr in sorted(glob.glob(os.path.join(ART, "polyhaven", "*", "*.hdr"))):
        import_file(hdr, f"{DEST}/{os.path.basename(os.path.dirname(hdr))}")
    manager.wait_until_all_tasks_done(False)

    # Texture settings Interchange can't know from a file name: normal maps and linear data maps.
    for asset_id in TEXTURE_SETS:
        for path in assets.list_assets(f"{DEST}/{asset_id}", recursive=True, include_folder=False):
            name = path.rsplit("/", 1)[-1].split(".")[0]
            if "_nor_gl_" in name:
                set_texture(path, normal=True, srgb=False)
            elif "_rough_" in name or "_arm_" in name:
                set_texture(path, normal=False, srgb=False)

    report = {}
    for path in assets.list_assets(DEST, recursive=True, include_folder=False):
        obj = unreal.load_asset(path)
        if isinstance(obj, unreal.StaticMesh):
            box = obj.get_bounding_box()
            report[obj.get_path_name()] = {
                "min": [box.min.x, box.min.y, box.min.z], "max": [box.max.x, box.max.y, box.max.z],
                "slots": [str(m.material_slot_name) + "=" + (m.material_interface.get_path_name() if m.material_interface else "None")
                          for m in obj.get_editor_property("static_materials")],
                "nanite": obj.get_editor_property("nanite_settings").enabled}
        elif not isinstance(obj, (unreal.MaterialInterface,)):
            report[obj.get_path_name()] = {"class": obj.get_class().get_name()}
    out = os.path.join(PROJECT, "Saved", "showcase_import_report.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=1)
    assets.save_directory(DEST, only_if_is_dirty=True, recursive=True)
    log(f"report -> {out} ({len(report)} assets)")


main()
