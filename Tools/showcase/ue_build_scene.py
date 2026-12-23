"""Build the Showcase map /Game/Showcase/Maps/Showcase: "The Lantern Courtyard", a cobbled back-alley courtyard between
brick factory walls just after rain, at the end of dusk. Six mannequins train on hanging tyre stacks and one walks round
them; the dials in front of their feet, the impacts and the footprints come from AAECShowcaseFighter and
AAECShowcaseWalker, which are ordinary users of UAECEventClockComponent. Media only: the benchmark map
(/Engine/Maps/Templates/Template_Default) is never opened or changed here.

Runs inside the editor (UE 5.8.4 Python) through the queue, after ue_import_assets.py, copy_mannequins.py and
ue_build_montages.py:
    Tools/showcase/ue_python.bat Tools/showcase/ue_build_scene.py
The map and every material are rebuilt from scratch on each run, so the scene is reproducible from this file alone.
Materials and placement helpers copied from UE5-GCBudget's Showcase pipeline and adapted.

Units are centimetres. The courtyard's inside runs X -1350..1350 and Y -900..900, ground at Z 0; the walls are built from
3 m modules (Poly Haven's Modular Factory Facade). The gate and the passage behind it are in the east wall.
"""
import glob
import json
import math
import os
import random

import unreal

ART = "/Game/Showcase/Art"
MAT = "/Game/Showcase/Materials"
MAP = "/Game/Showcase/Maps/Showcase"
MONTAGES = "/Game/Showcase/Montages"
MANNY = "/Game/Characters/Mannequins"
MEL = unreal.MaterialEditingLibrary
assets = unreal.EditorAssetLibrary
actors = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
PROJECT = os.path.normpath(unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_dir()))
COUNTS = {}


def log(msg):
    unreal.log("SHOWCASE_SCENE " + msg)


def mesh(asset_id):
    """The imported mesh of a single object. Models with glass were imported from their "_mask" copy."""
    for suffix in ("_2k", "_2k_mask"):
        path = f"{ART}/{asset_id}/{asset_id}{suffix}/StaticMeshes/{asset_id}{suffix}"
        if assets.does_asset_exist(path):
            return unreal.load_asset(path)
    raise RuntimeError(f"no mesh for {asset_id}")


def part(asset_id, name, suffix="_2k"):
    """One part of a kit, by its asset name (the glTF mesh name)."""
    path = f"{ART}/{asset_id}/{asset_id}{suffix}/StaticMeshes/{name}"
    if not assets.does_asset_exist(path):
        raise RuntimeError(f"no part {path}")
    return unreal.load_asset(path)


def load_facade_names():
    """The facade kit names its nodes ("wall_pier_standard_01") but Interchange names the assets after the glTF meshes
    ("Plane_172"), so the scene looks the names up in the glTF."""
    path = glob.glob(os.path.join(PROJECT, "ArtSource", "polyhaven", "modular_factory_facade", "*_2k.gltf"))[0]
    data = json.load(open(path, encoding="utf-8"))
    return {n["name"].replace("modular_factory_facade_", ""): data["meshes"][n["mesh"]]["name"].replace(".", "_")
            for n in data["nodes"] if "mesh" in n}


FACADE = load_facade_names()


def facade(name):
    return part("modular_factory_facade", FACADE[name], "_2k_mask")


def tex(path):
    return unreal.load_asset(f"{ART}/{path}")


# --- Materials ------------------------------------------------------------------------------------------------------------------
def new_material(name):
    path = f"{MAT}/{name}"
    if assets.does_asset_exist(path):
        assets.delete_asset(path)
    return unreal.AssetToolsHelpers.get_asset_tools().create_asset(name, MAT, unreal.Material, unreal.MaterialFactoryNew())


def expr(mat, cls, x, y, **props):
    e = MEL.create_material_expression(mat, cls, x, y)
    for k, v in props.items():
        e.set_editor_property(k, v)
    return e


def scalar(mat, name, value, x, y):
    return expr(mat, unreal.MaterialExpressionScalarParameter, x, y, parameter_name=name, default_value=value)


def vector(mat, name, rgb, x, y):
    return expr(mat, unreal.MaterialExpressionVectorParameter, x, y, parameter_name=name,
                default_value=unreal.LinearColor(rgb[0], rgb[1], rgb[2], 1.0))


def custom_input(name):
    """A Custom node input (the struct has no keyword constructor in Python, so its field is set by name)."""
    ci = unreal.CustomInput()
    ci.set_editor_property("input_name", name)
    return ci


def link(a, b, b_input, a_output=""):
    if not MEL.connect_material_expressions(a, a_output, b, b_input):
        raise RuntimeError(f"connect failed: {a.get_name()}.{a_output} -> {b.get_name()}.{b_input}")


def to_prop(a, prop, a_output=""):
    if not MEL.connect_material_property(a, a_output, prop):
        raise RuntimeError(f"property connect failed: {a.get_name()} -> {prop}")


def world_uv(mat, plane, tile_cm, x, y):
    """World position projected on one plane ("xy", "xz" or "yz") / tile size: UVs that don't depend on a mesh's own UVs,
    so a stretched cube shows its texture at true scale (no stretching)."""
    wp = expr(mat, unreal.MaterialExpressionWorldPosition, x, y)
    mask = {"xy": dict(r=True, g=True, b=False), "xz": dict(r=True, g=False, b=True), "yz": dict(r=False, g=True, b=True)}[plane]
    m = expr(mat, unreal.MaterialExpressionComponentMask, x + 150, y, a=False, **mask)
    link(wp, m, "")
    div = expr(mat, unreal.MaterialExpressionDivide, x + 300, y, const_b=tile_cm)
    link(m, div, "A")
    return div


def texture_sample(mat, texture, uv, x, y, normal=False):
    t = expr(mat, unreal.MaterialExpressionTextureSample, x, y, texture=texture)
    if normal:
        t.set_editor_property("sampler_type", unreal.MaterialSamplerType.SAMPLERTYPE_NORMAL)
    elif not texture.get_editor_property("srgb"):
        t.set_editor_property("sampler_type", unreal.MaterialSamplerType.SAMPLERTYPE_LINEAR_COLOR)
    link(uv, t, "UVs")
    return t


def finish(mat, usages=()):
    MEL.layout_material_expressions(mat)
    for usage in usages:
        MEL.set_base_material_usage(mat, usage, True)
    MEL.recompile_material(mat)
    assets.save_loaded_asset(mat)
    return mat


def texture_set(asset_id, res="2k"):
    """The colour, normal and roughness maps of a Poly Haven texture set . Roughness comes from its own map, or from
    the green channel of the packed AO/roughness/metal map when only that one exists. Most sets call the colour map
    "diff", a few "col"."""
    base = f"{asset_id}/{asset_id}"

    def first(*suffixes):
        return next(tex(f"{base}_{s}_{res}") for s in suffixes if assets.does_asset_exist(f"{ART}/{base}_{s}_{res}"))

    rough = (first("rough"), "R") if assets.does_asset_exist(f"{ART}/{base}_rough_{res}") else (first("arm"), "G")
    return first("diff", "col"), first("nor_gl"), rough


NANITE = unreal.MaterialUsage.MATUSAGE_NANITE
INSTANCED = unreal.MaterialUsage.MATUSAGE_INSTANCED_STATIC_MESHES


def make_surface(name, asset_id, tile_cm, tint, rough_range):
    """A surface for stretched cubes: one texture set on world UVs, projected along each face's own axis, so nothing
    stretches whatever size the cube has."""
    m = new_material(name)
    diff, nor, (rough, rough_channel) = texture_set(asset_id)
    wp = expr(m, unreal.MaterialExpressionWorldPosition, -1900, 0)
    normal = expr(m, unreal.MaterialExpressionVertexNormalWS, -1900, 150)
    uv = expr(m, unreal.MaterialExpressionCustom, -1600, 0, output_type=unreal.CustomMaterialOutputType.CMOT_FLOAT2,
              code="float3 a = abs(N); float3 q = P / Tile;\n"
                   "return a.z > max(a.x, a.y) ? q.xy : (a.x > a.y ? float2(q.y, -q.z) : float2(q.x, -q.z));",
              inputs=[custom_input("P"), custom_input("N"), custom_input("Tile")])
    link(wp, uv, "P")
    link(normal, uv, "N")
    link(scalar(m, "TileCm", tile_cm, -1900, 300), uv, "Tile")
    mul = expr(m, unreal.MaterialExpressionMultiply, -600, -300)
    link(texture_sample(m, diff, uv, -1100, -300), mul, "A", "RGB")
    link(vector(m, "Tint", tint, -1100, 550), mul, "B")
    to_prop(mul, unreal.MaterialProperty.MP_BASE_COLOR)
    lerp = expr(m, unreal.MaterialExpressionLinearInterpolate, -600, 300, const_a=rough_range[0], const_b=rough_range[1])
    link(texture_sample(m, rough, uv, -1100, 300), lerp, "Alpha", rough_channel)
    to_prop(lerp, unreal.MaterialProperty.MP_ROUGHNESS)
    to_prop(texture_sample(m, nor, uv, -1100, 0, normal=True), unreal.MaterialProperty.MP_NORMAL, "RGB")
    return finish(m)


NOISE = """
float2 P = Pos.xy / Scale;
float total = 0.0; float amp = 0.55;
for (int k = 0; k < 4; k++)
{
    float2 i = floor(P); float2 f = frac(P); f = f * f * (3.0 - 2.0 * f);
    float4 h = frac(sin(float4(dot(i, float2(127.1, 311.7)), dot(i + float2(1, 0), float2(127.1, 311.7)),
                               dot(i + float2(0, 1), float2(127.1, 311.7)), dot(i + float2(1, 1), float2(127.1, 311.7)))) * 43758.5453);
    total += amp * lerp(lerp(h.x, h.y, f.x), lerp(h.z, h.w, f.x), f.y);
    amp *= 0.5; P = P * 2.03 + 17.3;
}
"""


def make_wet_cobbles():
    """Wet cobblestones: the arc pattern on world UVs; water stands in the joints and in shallow puddles (a smooth noise),
    where the surface is darker, nearly a mirror, and the stones' normal fades out."""
    m = new_material("M_SC_WetCobbles")
    diff, nor, (rough, channel) = texture_set("floor_pattern_02", "4k")
    uv = world_uv(m, "xy", COBBLE_TILE, -1700, 0)
    col = texture_sample(m, diff, uv, -1200, -400)
    nrm = texture_sample(m, nor, uv, -1200, 0, normal=True)
    rgh = texture_sample(m, rough, uv, -1200, 400)
    wp = expr(m, unreal.MaterialExpressionWorldPosition, -1200, 700)
    water = expr(m, unreal.MaterialExpressionCustom, -850, 500, output_type=unreal.CustomMaterialOutputType.CMOT_FLOAT1,
                 code=NOISE + "float lum = dot(C, float3(0.3, 0.59, 0.11));\n"
                              "return saturate((total - Level + (0.22 - lum) * 0.9) * 5.0);",
                 inputs=[custom_input("Pos"), custom_input("Scale"), custom_input("Level"), custom_input("C")])
    link(wp, water, "Pos")
    link(scalar(m, "PuddleScale", 420.0, -1200, 850), water, "Scale")
    link(scalar(m, "PuddleLevel", PUDDLE_LEVEL, -1200, 950), water, "Level")
    link(col, water, "C", "RGB")
    shade = expr(m, unreal.MaterialExpressionCustom, -500, -300, output_type=unreal.CustomMaterialOutputType.CMOT_FLOAT4,
                 code="return float4(C * T * lerp(0.8, 0.42, W), lerp(lerp(0.16, 0.5, R), 0.02, W));",
                 inputs=[custom_input("C"), custom_input("T"), custom_input("R"), custom_input("W")])
    link(col, shade, "C", "RGB")
    link(vector(m, "Tint", COBBLE_TINT, -850, -500), shade, "T")
    link(rgh, shade, "R", channel)
    link(water, shade, "W")
    rgb = expr(m, unreal.MaterialExpressionComponentMask, -200, -300, r=True, g=True, b=True, a=False)
    link(shade, rgb, "")
    to_prop(rgb, unreal.MaterialProperty.MP_BASE_COLOR)
    alpha = expr(m, unreal.MaterialExpressionComponentMask, -200, -100, r=False, g=False, b=False, a=True)
    link(shade, alpha, "")
    to_prop(alpha, unreal.MaterialProperty.MP_ROUGHNESS)
    flat = expr(m, unreal.MaterialExpressionCustom, -500, 100, output_type=unreal.CustomMaterialOutputType.CMOT_FLOAT3,
                code="return normalize(lerp(N, float3(0, 0, 1), W * 0.94));", inputs=[custom_input("N"), custom_input("W")])
    link(nrm, flat, "N", "RGB")
    link(water, flat, "W")
    to_prop(flat, unreal.MaterialProperty.MP_NORMAL)
    return finish(m)


def make_pane(name, color, strength):
    """An old factory window pane. Lit from inside: brighter towards the lamp near the ceiling, with a soft unevenness per
    window; strength 0 is a dark pane that only reflects."""
    m = new_material(name)
    to_prop(vector(m, "Base", (0.012, 0.014, 0.018), -500, -400), unreal.MaterialProperty.MP_BASE_COLOR)
    to_prop(scalar(m, "Roughness", 0.12, -500, -250), unreal.MaterialProperty.MP_ROUGHNESS)
    if strength > 0.0:
        wp = expr(m, unreal.MaterialExpressionWorldPosition, -900, 0)
        glow = expr(m, unreal.MaterialExpressionCustom, -500, 0, output_type=unreal.CustomMaterialOutputType.CMOT_FLOAT3,
                    code=NOISE + "float h = frac(Pos.z / 300.0);\n"
                                 "float room = frac(sin(dot(floor(Pos.xyz / 300.0 + 0.01), float3(12.9, 78.2, 37.7))) * 43758.5);\n"
                                 "return C * S * lerp(0.25, 1.0, smoothstep(0.15, 0.85, h)) * lerp(0.55, 1.15, room) * lerp(0.6, 1.2, total);",
                    inputs=[custom_input("Pos"), custom_input("Scale"), custom_input("C"), custom_input("S")])
        link(wp, glow, "Pos")
        link(scalar(m, "Scale", 40.0, -900, 150), glow, "Scale")
        link(vector(m, "GlowColor", color, -900, 250), glow, "C")
        link(scalar(m, "GlowStrength", strength, -900, 400), glow, "S")
        to_prop(glow, unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    return finish(m, (NANITE,))


def make_instance_glow():
    """The dials and the sparks: dark metal that glows with the instance's custom data 0..2 (set in C++)."""
    m = new_material("M_SC_InstanceGlow")
    to_prop(vector(m, "Base", (0.02, 0.022, 0.025), -500, -300), unreal.MaterialProperty.MP_BASE_COLOR)
    to_prop(scalar(m, "Roughness", 0.3, -500, -150), unreal.MaterialProperty.MP_ROUGHNESS)
    data = expr(m, unreal.MaterialExpressionPerInstanceCustomData3Vector, -800, 100, data_index=0,
                const_default_value=unreal.LinearColor(0, 0, 0, 0))
    mul = expr(m, unreal.MaterialExpressionMultiply, -400, 150)
    link(data, mul, "A")
    link(scalar(m, "GlowStrength", INSTANCE_GLOW, -800, 300), mul, "B")
    to_prop(mul, unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    return finish(m, (INSTANCED,))


def make_ring():
    """Additive ring on a plane: colour from custom data 0..2, size (0..1 of the plane) from 3."""
    m = new_material("M_SC_Ring")
    m.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_UNLIT)
    m.set_editor_property("blend_mode", unreal.BlendMode.BLEND_ADDITIVE)
    m.set_editor_property("two_sided", True)
    uv = expr(m, unreal.MaterialExpressionTextureCoordinate, -1000, 0)
    color = expr(m, unreal.MaterialExpressionPerInstanceCustomData3Vector, -1000, 150, data_index=0,
                 const_default_value=unreal.LinearColor(0, 0, 0, 0))
    size = expr(m, unreal.MaterialExpressionPerInstanceCustomData, -1000, 300, data_index=3, const_default_value=0.0)
    ring = expr(m, unreal.MaterialExpressionCustom, -600, 0, output_type=unreal.CustomMaterialOutputType.CMOT_FLOAT3,
                code="float r = length(UV - 0.5) * 2.0;\n"
                     "float edge = exp(-pow((r - Size * 0.86) / 0.035, 2.0));\n"
                     "float fill = saturate(r / max(Size * 0.86, 0.01)); fill = r < Size * 0.86 ? 0.22 * pow(fill, 3.0) : 0.0;\n"
                     "return Color * Gain * (edge + fill) * saturate((1.0 - r) * 12.0);",
                inputs=[custom_input("UV"), custom_input("Color"), custom_input("Size"), custom_input("Gain")])
    link(uv, ring, "UV")
    link(color, ring, "Color")
    link(size, ring, "Size")
    link(scalar(m, "Gain", RING_GLOW, -1000, 450), ring, "Gain")
    to_prop(ring, unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    return finish(m, (INSTANCED,))


def make_plain(name, rgb, roughness, metallic=0.0):
    m = new_material(name)
    to_prop(vector(m, "Color", rgb, -500, -200), unreal.MaterialProperty.MP_BASE_COLOR)
    to_prop(scalar(m, "Roughness", roughness, -500, 0), unreal.MaterialProperty.MP_ROUGHNESS)
    to_prop(scalar(m, "Metallic", metallic, -500, 150), unreal.MaterialProperty.MP_METALLIC)
    return finish(m)


def make_glow(name, color, strength):
    """Opaque glowing surface (a lamp's diffuser): opaque, so it shows in reflections and Lumen's screen traces."""
    m = new_material(name)
    to_prop(vector(m, "Base", (0.9, 0.9, 0.9), -500, -200), unreal.MaterialProperty.MP_BASE_COLOR)
    glow = vector(m, "GlowColor", color, -700, 100)
    gain = scalar(m, "GlowStrength", strength, -700, 250)
    mul = expr(m, unreal.MaterialExpressionMultiply, -400, 150)
    link(glow, mul, "A")
    link(gain, mul, "B")
    to_prop(mul, unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    return finish(m, (NANITE,))


def make_sky():
    """Unlit sky dome: the HDRI cube map seen along the view direction, rotated by Yaw."""
    m = new_material("M_SC_Sky")
    m.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_UNLIT)
    m.set_editor_property("two_sided", True)
    m.set_editor_property("is_sky", True)
    cam = expr(m, unreal.MaterialExpressionCameraVectorWS, -900, 0)
    yaw = scalar(m, "YawDegrees", SKY_YAW, -900, 150)
    rot = expr(m, unreal.MaterialExpressionCustom, -600, 0, output_type=unreal.CustomMaterialOutputType.CMOT_FLOAT3,
               code="float s = sin(radians(Yaw)); float c = cos(radians(Yaw)); float3 d = -Dir;\n"
                    "return float3(c * d.x - s * d.y, s * d.x + c * d.y, d.z);",
               inputs=[custom_input("Dir"), custom_input("Yaw")])
    link(cam, rot, "Dir")
    link(yaw, rot, "Yaw")
    cube = expr(m, unreal.MaterialExpressionTextureSampleParameterCube, -300, 0, parameter_name="Sky", texture=tex(HDRI))
    link(rot, cube, "UVs")
    gain = scalar(m, "Intensity", SKY_INTENSITY, -300, 250)
    mul = expr(m, unreal.MaterialExpressionMultiply, 0, 0)
    link(cube, mul, "A", "RGB")
    link(gain, mul, "B")
    to_prop(mul, unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    return finish(m)


# --- Actors -------------------------------------------------------------------------------------------------------------------
def spawn(cls, loc, rot=(0.0, 0.0, 0.0), label=None, folder=None):
    a = actors.spawn_actor_from_class(cls, unreal.Vector(*loc), unreal.Rotator(roll=rot[0], pitch=rot[1], yaw=rot[2]))
    if label:
        a.set_actor_label(label)
    if folder:
        a.set_folder_path(folder)
    return a


def place(static_mesh, loc, yaw=0.0, scale=1.0, label=None, folder="Dressing", materials=None, shadows=True, pitch=0.0, roll=0.0):
    a = spawn(unreal.StaticMeshActor, loc, (roll, pitch, yaw), label, folder)
    c = a.static_mesh_component
    c.set_mobility(unreal.ComponentMobility.STATIC)
    c.set_static_mesh(static_mesh)
    c.set_world_scale3d(unreal.Vector(scale, scale, scale) if not isinstance(scale, tuple) else unreal.Vector(*scale))
    c.set_collision_enabled(unreal.CollisionEnabled.NO_COLLISION)
    c.set_editor_property("cast_shadow", shadows)
    for i, mat in (materials or {}).items():
        c.set_material(i, mat)
    COUNTS[folder] = COUNTS.get(folder, 0) + 1
    return a


def rotate(v, roll, pitch, yaw):
    """A vector turned by an Unreal rotator (degrees): the rows of FRotationMatrix (RotationTranslationMatrix.h:72-85), as a row vector."""
    sp, cp = math.sin(math.radians(pitch)), math.cos(math.radians(pitch))
    sy, cy = math.sin(math.radians(yaw)), math.cos(math.radians(yaw))
    sr, cr = math.sin(math.radians(roll)), math.cos(math.radians(roll))
    rows = ((cp * cy, cp * sy, sp), (sr * sp * cy - cr * sy, sr * sp * sy + cr * cy, -sr * cp),
            (-(cr * sp * cy + sr * sy), cy * sr - cr * sp * sy, cr * cp))
    return tuple(v[0] * rows[0][i] + v[1] * rows[1][i] + v[2] * rows[2][i] for i in range(3))


BOUNDS = {}


def bounds(asset_id):
    if asset_id not in BOUNDS:
        b = mesh(asset_id).get_bounding_box()
        BOUNDS[asset_id] = ((b.min.x, b.min.y, b.min.z), (b.max.x, b.max.y, b.max.z))
    return BOUNDS[asset_id]


def place_centred(asset_id, centre_xy, base_z, yaw=0.0, scale=1.0, folder="Dressing", pitch=0.0, roll=0.0, shadows=True):
    """Places a mesh by the centre of its turned bounds (XY) and their lowest point (Z), so a scan's arbitrary pivot and a
    prop laid on its side don't matter: the eight corners of the bounds are turned and scaled, then measured."""
    lo, hi = bounds(asset_id)
    s = scale if isinstance(scale, tuple) else (scale, scale, scale)
    corners = [rotate((x * s[0], y * s[1], z * s[2]), roll, pitch, yaw)
               for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])]
    cx = 0.5 * (min(c[0] for c in corners) + max(c[0] for c in corners))
    cy = 0.5 * (min(c[1] for c in corners) + max(c[1] for c in corners))
    loc = (centre_xy[0] - cx, centre_xy[1] - cy, base_z - min(c[2] for c in corners))
    return place(mesh(asset_id), loc, yaw, scale, folder=folder, pitch=pitch, roll=roll, shadows=shadows)


def box(centre, size, material, folder="Building", label=None, shadows=True):
    """An engine cube (100 cm) stretched to size (cm) around centre; its material uses world UVs, so nothing stretches."""
    return place(unreal.load_asset("/Engine/BasicShapes/Cube"), centre, 0.0, (size[0] / 100.0, size[1] / 100.0, size[2] / 100.0),
                 label=label, folder=folder, materials={0: material}, shadows=shadows)


def span_box(x0, x1, y0, y1, z0, z1, material, folder="Building", shadows=True):
    return box(((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2), (x1 - x0, y1 - y0, z1 - z0), material, folder, shadows=shadows)


def cylinder(centre, radius, height, material, folder="Building", shadows=True):
    return place(unreal.load_asset("/Engine/BasicShapes/Cylinder"), (centre[0], centre[1], centre[2]), 0.0,
                 (radius / 50.0, radius / 50.0, height / 100.0), folder=folder, materials={0: material}, shadows=shadows)


def rod(a, b, radius, material, folder, shadows=False):
    """A thin cylinder from a to b."""
    d = [b[i] - a[i] for i in range(3)]
    length = math.sqrt(sum(v * v for v in d))
    pitch = math.degrees(math.asin(max(-1.0, min(1.0, d[2] / length))))
    yaw = math.degrees(math.atan2(d[1], d[0]))
    mid = [(a[i] + b[i]) / 2 for i in range(3)]
    return place(unreal.load_asset("/Engine/BasicShapes/Cylinder"), mid, yaw, (radius / 50.0, radius / 50.0, length / 100.0),
                 folder=folder, materials={0: material}, shadows=shadows, pitch=pitch - 90.0)


def light(cls, loc, rot, label, folder, lumens, kelvin, radius, shadows, source=5.0, fog=1.0, cone=None):
    a = spawn(cls, loc, rot, label=label, folder=folder)
    c = a.light_component
    c.set_mobility(unreal.ComponentMobility.MOVABLE)
    c.set_editor_property("intensity_units", unreal.LightUnits.LUMENS)
    c.set_editor_property("intensity", lumens)
    c.set_editor_property("use_temperature", True)
    c.set_editor_property("temperature", kelvin)
    c.set_editor_property("attenuation_radius", radius)
    c.set_editor_property("source_radius", source)
    c.set_editor_property("cast_shadows", shadows)
    c.set_editor_property("volumetric_scattering_intensity", fog)
    if cone:
        c.set_editor_property("inner_cone_angle", cone[0])
        c.set_editor_property("outer_cone_angle", cone[1])
    return a


# --- The walls ---------------------------------------------------------------------------------------------------------------
HX, HY = 1350.0, 900.0            # inside half-sizes
MODULE = 300.0
STOREY = 300.0


def direction(yaw):
    return math.cos(math.radians(yaw)), math.sin(math.radians(yaw))


class Wall:
    """One wall of 3 m modules. start is its left end seen from inside the courtyard's opposite side in module order; yaw
    turns the kit's outward side (+Y) into the courtyard."""

    def __init__(self, start, yaw, folder):
        self.start, self.yaw, self.folder = start, yaw, folder
        self.dx, self.dy = direction(yaw)

    def point(self, along, out=0.0, z=0.0):
        """World position: along the wall from its start, out into the courtyard, height."""
        return (self.start[0] + self.dx * along - self.dy * out, self.start[1] + self.dy * along + self.dx * out, z)

    def put(self, name, end, z, materials=None):
        """A kit part whose right end (the kit's origin) is `end` modules from the start."""
        p = facade(name)
        a = place(p, self.point(end * MODULE, 0.0, z), self.yaw, folder=self.folder)
        for i, slot in enumerate(p.get_editor_property("static_materials")):
            if "glass" in str(slot.material_slot_name) and materials:
                a.static_mesh_component.set_material(i, materials)
        return a

    def build(self, storeys, mats, rnd, top):
        """storeys: per storey one entry per module: a window or door name, "wall", or None (an opening)."""
        n = len(storeys[0])
        for s, row in enumerate(storeys):
            z = s * STOREY
            k = 0
            while k < n:
                item = row[k]
                width = 2 if item and "garage" in item else 1
                if item:
                    end = k + width
                    if item == "wall":
                        self.put("wall_standard_standard_01", end, z)
                    else:
                        self.put("wall_" + item, end, z)
                        lit = rnd.random()
                        pane = mats["pane_warm"] if lit < 0.40 else mats["pane_dim"] if lit < 0.62 else mats["pane_dark"]
                        self.put(item, end, z, mats["pane_warm"] if "door" in item else pane)
                    if s == 0:
                        dado = {"door_recessed_small_01": "dado_door_recessed_small_01", "door_garage_centered_01": "dado_garage_centered_01",
                                "door_recessed_large_01": "dado_door_recessed_large_01"}.get(item, "dado_standard_standard_01")
                        self.put(dado, end, 0.0)
                    elif s == 1:
                        for j in range(width):
                            self.put("cornice02_standard_standard_01", end - j, z - 8.0)
                    else:
                        for j in range(width):
                            self.put("cornice01_standard_standard_01", end - j, z - 8.0)
                k += width
            for k in range(0, n + 1):                         # brick piers between the modules
                opening = (k < n and row[k] is None) or (k > 0 and row[k - 1] is None)
                inside_garage = any(row[j] and "garage" in row[j] and k == j + 1 for j in range(n) if j < n - 1 and (j == 0 or row[j - 1] is not row[j]))
                if inside_garage or (k in (0, n)):
                    continue
                place(facade("wall_pier_standard_01"), self.point(k * MODULE, 0.0, z), self.yaw, folder=self.folder)
        z = len(storeys) * STOREY
        for k in range(n):
            self.put("crown_standard_standard_01", k + 1, z)
        # A dark core behind the thin brick skin: it stops light leaking through and closes the dark windows.
        for s, row in enumerate(storeys):
            for k, item in enumerate(row):
                if item is None:
                    continue
                c = self.point((k + 0.5) * MODULE, -75.0, s * STOREY + STOREY / 2)
                place(unreal.load_asset("/Engine/BasicShapes/Cube"), c, self.yaw, (MODULE / 100.0, 0.4, STOREY / 100.0 + 0.001),
                      folder=self.folder, materials={0: mats["black"]})


def walls(mats):
    rnd = random.Random(FACADE_SEED)
    W = "window_centered_double_01"
    L = "window_centered_large_01"
    M = "window_centered_medium_01"
    H = "window_centered_large_03"            # a high, low window over things that lean on the wall
    north = Wall((HX, HY), 180.0, "NorthWall")
    north.build([["door_recessed_small_01", H, H, "door_garage_centered_01", "door_garage_centered_01", H, H, "door_recessed_small_01", H],
                 [W, L, W, L, W, L, W, L, W], [M, W, M, W, M, W, M, W, M]], mats, rnd, True)
    south = Wall((-HX, -HY), 0.0, "SouthWall")
    south.build([[H, "door_recessed_small_01", "wall", "wall", H, "wall", "wall", "door_recessed_small_01", H],
                 [L, W, L, W, L, W, L, W, L], [W, M, W, M, W, M, W, M, W]], mats, rnd, True)
    east = Wall((HX, -HY), 90.0, "EastWall")
    east.build([["wall", H, "wall", None, H, "wall"], [W, L, W, L, W, L], [M, W, M, W, M, W]], mats, rnd, True)
    west = Wall((-HX, HY), -90.0, "WestWall")
    west.build([["wall", H, "wall", "wall", H, "wall"], [L, W, L, W, L, W], [W, M, W, M, W, M]], mats, rnd, True)
    return north, south, east, west


def passage(mats):
    """The gate (east wall, Y 0..300) and the lane behind it, with a lantern far down: depth behind the bars."""
    y0, y1, x0, x1 = 0.0, 300.0, HX, HX + 1500.0
    # The lane's walls start behind the facade's skin and its windows' recess; stone jambs close the gap at the opening.
    for y, side in ((y0, -1), (y1, 1)):
        span_box(x0 + 32, x1, min(y, y + side * 60), max(y, y + side * 60), 0.0, 420.0, mats["brick"], folder="Passage")
        span_box(x0 + 1, x0 + 32, min(y, y + side * 12), max(y, y + side * 12), 0.0, 300.0, mats["stone"], folder="Passage")
    span_box(x0 - 2, x0 + 60, y0, y1, 292.0, 310.0, mats["stone"], folder="Passage")
    span_box(x1, x1 + 40, y0 - 60, y1 + 60, 0.0, 420.0, mats["brick"], folder="Passage")
    place(mesh("large_iron_gate"), (HX + 30.0, 150.0, 1.0), 90.0, folder="Passage")
    lantern(x1 - 30.0, 60.0, 270.0, 90.0, 700.0, "PassageEnd", fog=2.0)
    light(unreal.SpotLight, (HX + 700.0, 150.0, 380.0), (0.0, -22.0, 180.0), "GateBeam", "Passage", GATE_LUMENS, 5200.0, 2600.0, True,
          source=10.0, fog=4.0, cone=(18.0, 34.0))


LANTERN_BULB = None              # the lanterns' glowing bulb (set in main)


def lantern(x, y, z, yaw, lumens, label, fog=1.6, shadows=True):
    """A wall lantern (its back at x, y; yaw turns its outward side, the scan's +Y), with a point light in its glass."""
    lamp = mesh("street_lamp_02")
    bulb = [i for i, slot in enumerate(lamp.get_editor_property("static_materials")) if "bulb" in str(slot.material_slot_name)]
    place(lamp, (x, y, z), yaw, folder="Lanterns", shadows=False, materials={bulb[0]: LANTERN_BULB})
    dx, dy = direction(yaw + 90.0)
    light(unreal.PointLight, (x + dx * 60.0, y + dy * 60.0, z + 78.0), (0, 0, 0), "Lantern_" + label, "Lanterns", lumens, LANTERN_KELVIN,
          1500.0, shadows, source=9.0, fog=fog)


def festoons(mats):
    """Strings of bulbs from wall to wall: a sagging cable, a bulb every 60 cm and a soft light at every fourth."""
    n = 0
    sphere = unreal.load_asset("/Engine/BasicShapes/Sphere")
    for i, (a, b, sag) in enumerate(FESTOONS):
        length = math.dist(a, b)
        count = int(length / 62.0)
        points = []
        for k in range(count + 1):
            t = k / count
            p = [a[j] + (b[j] - a[j]) * t for j in range(3)]
            p[2] -= sag * 4.0 * t * (1.0 - t)
            points.append(p)
        for k in range(count):
            rod(points[k], points[k + 1], 0.7, mats["rubber"], "Festoon")
        for k in range(1, count):
            x, y, z = points[k]
            cylinder((x, y, z - 4.0), 1.6, 6.0, mats["rubber"], folder="Festoon", shadows=False)
            place(sphere, (x, y, z - 10.0), scale=0.085, folder="Festoon", materials={0: mats["bulb"]}, shadows=False)
            if k % 4 == 2:
                light(unreal.PointLight, (x, y, z - 22.0), (0, 0, 0), f"Festoon_{i}_{k}", "Festoon", FESTOON_LUMENS, 2500.0, 900.0, False,
                      source=4.0, fog=0.5)
                n += 1
    return n


# --- The training row ----------------------------------------------------------------------------------------------------------
BEAM_Y, BEAM_Z = 60.0, 425.0
ROW_X = (-750.0, -450.0, -150.0, 150.0, 450.0, 750.0)


def training_row(mats):
    span_box(-930, 930, BEAM_Y - 9, BEAM_Y + 9, BEAM_Z, BEAM_Z + 24, mats["timber"], folder="Row")
    for x in (-915.0, 0.0, 915.0):
        span_box(x - 9, x + 9, BEAM_Y - 9, BEAM_Y + 9, 0.0, BEAM_Z, mats["timber"], folder="Row")
        span_box(x - 16, x + 16, BEAM_Y - 16, BEAM_Y + 16, 0.0, 14.0, mats["stone"], folder="Row")
        for side in (-1, 1):
            if abs(x + side * 95) < 930:
                rod((x, BEAM_Y, BEAM_Z - 95), (x + side * 95, BEAM_Y, BEAM_Z), 5.5, mats["timber"], "Row", shadows=True)
    strikes = [f"{MONTAGES}/AM_SC_Punch", f"{MONTAGES}/AM_SC_Uppercut"]
    reaches = [f"{MONTAGES}/AM_SC_KickCombo", f"{MONTAGES}/AM_SC_Charged"]
    bodies = [f"{MANNY}/Meshes/SKM_Manny_Simple", f"{MANNY}/Meshes/SKM_Quinn_Simple"]
    for i, x in enumerate(ROW_X):
        near = i % 2 == 1
        distance = 126.0 if near else 142.0
        f = spawn(unreal.AECShowcaseFighter, (x, BEAM_Y - distance, 0.0), (0.0, 0.0, 90.0), label=f"Fighter_{i}", folder="Row")
        set_mannequin(f, bodies[(i // 2 + i) % 2], 0.9 * i, mats)
        # A list per reach: every fighter swaps its two montages each cycle, and neighbours differ.
        f.set_editor_property("montages", [unreal.load_asset(p) for p in (strikes if near else reaches)])
        f.set_editor_property("fighter_index", i // 2)
        f.set_editor_property("tyre_mesh", mesh("old_tyre"))
        f.set_editor_property("chain_material", mats["steel"])
        f.set_editor_property("bag_distance", distance)
        f.set_editor_property("bag_radius", 34.5)
        f.set_editor_property("tyre_scale", 1.15)
        f.set_editor_property("tyre_thickness", 18.6)
        f.set_editor_property("tyre_rotation", unreal.Rotator(roll=90.0, pitch=0.0, yaw=0.0))
        f.set_editor_property("bag_pivot_height", BEAM_Z)
        f.set_editor_property("dial_beat_yaw", -90.0)
        f.set_editor_property("impact_candelas", IMPACT_CANDELAS)
    w = spawn(unreal.AECShowcaseWalker, (0, 0, 0), label="Walker", folder="Row")
    set_mannequin(w, bodies[1], 0.0, mats)
    w.set_editor_property("walk_montage", unreal.load_asset(f"{MONTAGES}/AM_SC_Walk"))
    w.set_editor_property("path_centre", unreal.Vector(0.0, -60.0, 0.0))
    w.set_editor_property("path_half_length", 740.0)
    w.set_editor_property("path_radius", 345.0)
    w.set_editor_property("path_start", 0.0)


def set_mannequin(actor, body, idle_start, mats):
    actor.set_editor_property("body_mesh", unreal.load_asset(body))
    actor.set_editor_property("idle_anim", unreal.load_asset(f"{MANNY}/Anims/Unarmed/MM_Idle"))
    actor.set_editor_property("idle_start", idle_start)
    actor.set_editor_property("glow_material", mats["instance_glow"])
    actor.set_editor_property("ring_material", mats["ring"])


# --- The dressing --------------------------------------------------------------------------------------------------------------
def downpipe(x, y, yaw, top, mats):
    """A drain pipe down the wall, from 1 m sections with brackets."""
    dx, dy = direction(yaw + 90.0)
    px, py = x + dx * 16.0, y + dy * 16.0
    for k in range(int(top // 100)):
        place(part("modular_metal_gutter", "Cylinder_069"), (px, py, 25.0 + 100.0 * k), yaw, folder="Pipes")
        if k % 2 == 0:
            place(part("modular_metal_gutter", "Cylinder_059"), (x + dx * 1.0, y + dy * 1.0, 60.0 + 100.0 * k), yaw, folder="Pipes")
    place(part("modular_metal_gutter", "Cylinder_057"), (px, py, 25.0 + 100.0 * int(top // 100)), yaw, folder="Pipes")
    place(part("modular_metal_gutter", "Cylinder_058"), (px, py, 25.0), yaw + 180.0, folder="Pipes", roll=0.0)


def dress(mats):
    # West wall: the old door between two lanterns, a bench of crates.
    place(mesh("large_castle_door"), (-HX + 12.0, 0.0, 3.0), -90.0, folder="WestWall")
    span_box(-HX, -HX + 60, -130, 130, 0.0, 10.0, mats["stone"], folder="WestWall")
    lantern(-HX, 210.0, 250.0, -90.0, LANTERN_LUMENS, "W1")
    lantern(-HX, -210.0, 250.0, -90.0, LANTERN_LUMENS, "W2")
    # North wall: lanterns at the piers beside the big doors.
    for i, x in enumerate((-750.0, -150.0, 450.0, 1050.0)):
        lantern(x, HY - 8.0, 255.0, 180.0, LANTERN_LUMENS, f"N{i}")
    # South wall: graffiti shutters and a lantern pair.
    for x, g in ((-300.0, True), (-180.0, False)):
        place(part("rollershutter_door", "Plane_002" if g else "Plane_010"), (x, -HY + 1.0, 0.0), 0.0, folder="SouthWall")
    place(part("rollershutter_window_01", "window_1_001"), (450.0, -HY + 1.0, 60.0), 0.0, folder="SouthWall")
    for i, x in enumerate((-450.0, 150.0, 750.0)):
        lantern(x, -HY + 8.0, 255.0, 0.0, LANTERN_LUMENS, f"S{i}")
    # East wall: lanterns beside the gate.
    lantern(HX - 8.0, -110.0, 250.0, 90.0, LANTERN_LUMENS, "E1")
    lantern(HX - 8.0, 410.0, 250.0, 90.0, LANTERN_LUMENS, "E2")
    for x, y, yaw in ((-1050.0, HY, 180.0), (750.0, HY, 180.0), (-1050.0, -HY, 0.0), (HX, -600.0, 90.0), (-HX, 600.0, -90.0)):
        downpipe(x, y, yaw, 880.0, mats)
    for asset, loc, yaw in (("exterior_aircon_unit", (1040.0, HY - 24.0, 360.0), 180.0), ("exterior_aircon_unit", (-HX + 24.0, -470.0, 360.0), -90.0),
                            ("security_camera_01", (HX - 34.0, 330.0, 330.0), 90.0)):
        place(mesh(asset), loc, yaw, folder="Props")
    for item in PROPS:
        asset_id, centre, base, yaw = item[:4]
        place_centred(asset_id, centre, base, yaw, item[4] if len(item) > 4 else 1.0, folder="Props",
                      pitch=item[5] if len(item) > 5 else 0.0, roll=item[6] if len(item) > 6 else 0.0)
    for x, y, yaw in CRATES:
        place(part("wooden_crate_02", "Cube_006"), (x, y, 1.0), yaw, folder="Props")
        place(part("wooden_crate_02", "Cube_008"), (x, y, 45.0), yaw, folder="Props")
    for x, y in ((-520.0, -560.0), (880.0, -420.0), (240.0, 560.0)):
        place(part("water_manhole_cover", "Cylinder_008"), (x, y, -2.6), 20.0, folder="Props")
        place(part("water_manhole_cover", "Cylinder_001"), (x, y, -2.6), 20.0, folder="Props")
    # The stove: embers in its opening and the fire's light.
    sx, sy = STOVE
    place_centred("barrel_stove", (sx, sy), 0.0, 215.0, folder="Props")
    cylinder((sx, sy, 60.0), 24.0, 2.0, mats["embers"], folder="Props", shadows=False)
    light(unreal.PointLight, (sx, sy, 104.0), (0, 0, 0), "StoveFire", "Props", STOVE_LUMENS, 1900.0, 900.0, True, source=14.0, fog=1.5)
    # Lanterns standing about.
    for x, y, z in TABLE_LANTERNS:
        place(mesh("Lantern_01"), (x, y, z), 30.0, folder="Lanterns", shadows=False)
        place(unreal.load_asset("/Engine/BasicShapes/Sphere"), (x, y, z + 12.0), scale=0.03, folder="Lanterns", materials={0: mats["bulb"]}, shadows=False)
        light(unreal.PointLight, (x, y, z + 14.0), (0, 0, 0), "TableLantern", "Lanterns", 55.0, 2100.0, 420.0, False, source=2.0, fog=0.6)


def build_map(mats):
    les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    if assets.does_asset_exist(MAP):
        assets.delete_asset(MAP)
    if not les.new_level(MAP):
        raise RuntimeError("new_level failed")

    sky = place(unreal.load_asset("/Engine/BasicShapes/Sphere"), (0, 0, 0), scale=200000.0, label="SkyDome", folder="Lighting",
                materials={0: mats["sky"]}, shadows=False)
    sky.static_mesh_component.set_mobility(unreal.ComponentMobility.MOVABLE)
    skylight = spawn(unreal.SkyLight, (0, 0, 2000), label="SkyLight", folder="Lighting")
    slc = skylight.light_component
    slc.set_mobility(unreal.ComponentMobility.MOVABLE)
    slc.set_editor_property("source_type", unreal.SkyLightSourceType.SLS_CAPTURED_SCENE)
    slc.set_editor_property("real_time_capture", True)
    slc.set_editor_property("intensity", SKYLIGHT_INTENSITY)
    moon = spawn(unreal.DirectionalLight, (0, 0, 1500), MOON_ROTATION, label="Moon", folder="Lighting")
    mc = moon.light_component
    mc.set_mobility(unreal.ComponentMobility.MOVABLE)
    mc.set_editor_property("intensity", MOON_LUX)
    mc.set_editor_property("light_color", unreal.Color(r=150, g=185, b=255, a=255))
    mc.set_editor_property("volumetric_scattering_intensity", 0.5)
    mc.set_editor_property("dynamic_shadow_distance_movable_light", 6000.0)
    fog = spawn(unreal.ExponentialHeightFog, (0, 0, 0), label="HeightFog", folder="Lighting")
    fc = fog.component
    fc.set_editor_property("fog_density", FOG_DENSITY)
    fc.set_editor_property("fog_height_falloff", 0.05)
    fc.set_editor_property("fog_inscattering_luminance", unreal.LinearColor(0.018, 0.030, 0.060, 1.0))
    fc.set_editor_property("enable_volumetric_fog", True)
    fc.set_editor_property("volumetric_fog_scattering_distribution", 0.55)
    fc.set_editor_property("volumetric_fog_extinction_scale", VOL_EXTINCTION)
    ppv = spawn(unreal.PostProcessVolume, (0, 0, 0), label="PostProcess", folder="Lighting")
    ppv.set_editor_property("unbound", True)
    s = ppv.settings
    for prop, value in POST.items():
        s.set_editor_property("override_" + prop, True)
        s.set_editor_property(prop, value)
    ppv.set_editor_property("settings", s)

    span_box(-HX - 200, HX + 1700, -HY - 200, HY + 200, -20.0, 0.0, mats["cobbles"], folder="Ground")
    walls(mats)
    passage(mats)
    training_row(mats)
    dress(mats)
    bulbs = festoons(mats)

    d = spawn(unreal.AECShowcaseDirector, (0, 0, 200), label="Director", folder="Row")
    for prop, value in LIVE.items():
        d.set_editor_property(prop, value)
    # The default pawn spawns at the PlayerStart; keep it far below the ground, out of every shot.
    spawn(unreal.PlayerStart, (0, 0, -20000), label="PlayerStart_OutOfView", folder="Gameplay")
    log(f"{bulbs} festoon lights; actors per folder {COUNTS}")
    if not les.save_current_level():
        raise RuntimeError("save_current_level failed")
    log(f"map saved: {MAP}")


# --- Scene data (tuned by looking at preview renders) -----------------------------------------------------------------------
HDRI = "evening_road_01_puresky/evening_road_01_puresky_4k"
SKY_YAW = 0.0
SKY_INTENSITY = 0.35
SKYLIGHT_INTENSITY = 3.4
MOON_ROTATION = (0.0, -48.0, 215.0)
MOON_LUX = 1.1
FOG_DENSITY = 0.006
VOL_EXTINCTION = 3.0
LANTERN_LUMENS = 240.0
LANTERN_KELVIN = 2900.0
FESTOON_LUMENS = 60.0
GATE_LUMENS = 1500.0
STOVE_LUMENS = 420.0
IMPACT_CANDELAS = 42.0
INSTANCE_GLOW = 7.0
RING_GLOW = 4.0
COBBLE_TILE = 260.0
COBBLE_TINT = (0.62, 0.64, 0.70)
PUDDLE_LEVEL = 0.50
FACADE_SEED = 11
STOVE = (-1130.0, -640.0)
FESTOONS = [((-1200.0, HY, 610.0), (-700.0, -HY, 590.0), 90.0), ((-700.0, -HY, 590.0), (-150.0, HY, 610.0), 95.0),
            ((-150.0, HY, 610.0), (420.0, -HY, 590.0), 95.0), ((420.0, -HY, 590.0), (980.0, HY, 610.0), 95.0),
            ((980.0, HY, 610.0), (HX, -500.0, 600.0), 70.0)]
TABLE_LANTERNS = [(-1262.0, -300.0, 48.0), (-905.0, -805.0, 48.0), (1230.0, -330.0, 87.0), (300.0, 815.0, 48.0)]
CRATES = [(-1270.0, -330.0, 5.0), (-930.0, -830.0, 95.0), (270.0, 835.0, 88.0), (1262.0, 640.0, 0.0), (1150.0, -820.0, 80.0)]
PROPS = [
    ("Barrel_01", (1235.0, -330.0), 0.0, 20.0), ("Barrel_01", (1250.0, -400.0), 0.0, 130.0), ("Barrel_01", (-1255.0, 760.0), 0.0, 60.0),
    ("metal_trash_can", (690.0, -820.0), 0.0, 0.0), ("utility_box_01", (-600.0, -873.0), 90.0, 0.0),
    ("old_tyre", (1090.0, 800.0), 0.0, 20.0, 1.15, 0.0, 90.0), ("old_tyre", (1094.0, 796.0), 18.5, 70.0, 1.15, 0.0, 90.0),
    ("old_tyre", (1086.0, 803.0), 37.0, 140.0, 1.15, 0.0, 90.0), ("old_tyre", (1180.0, 862.0), 0.0, 180.0, 1.15, 0.0, 12.0),
    ("old_tyre", (-1160.0, 850.0), 0.0, 175.0, 1.15, 0.0, 14.0), ("boombox", (-930.0, -838.0), 48.0, 8.0, 0.8),
    ("planter_box_02", (40.0, 850.0), 0.0, 0.0), ("plastic_crate_01", (-1240.0, -470.0), 0.0, 30.0), ("plastic_crate_01", (-1238.0, -468.0), 26.0, 12.0),
    ("baseball_bat", (-1300.0, -250.0), 0.0, 0.0, 1.0, 82.0, 0.0), ("spray_paint_bottles_02", (-215.0, -850.0), 0.0, 40.0),
    ("wooden_handle_saber", (1322.0, -250.0), 0.0, 90.0, 1.0, 0.0, 10.0),
]
LIVE = {"live_from": unreal.Vector(-1080.0, -640.0, 175.0), "live_to": unreal.Vector(-760.0, -760.0, 235.0),
        "live_look": unreal.Vector(150.0, 60.0, 85.0), "live_seconds": 20.0}
POST = {
    "dynamic_global_illumination_method": unreal.DynamicGlobalIlluminationMethod.LUMEN,
    "reflection_method": unreal.ReflectionMethod.LUMEN,
    "auto_exposure_method": unreal.AutoExposureMethod.AEM_MANUAL,
    "auto_exposure_apply_physical_camera_exposure": False,
    "auto_exposure_bias": -1.0,
    "color_saturation": unreal.Vector4(1.05, 1.05, 1.05, 1.0),
    "color_contrast": unreal.Vector4(1.05, 1.05, 1.05, 1.0),
    "bloom_intensity": 0.75,
    "vignette_intensity": 0.4,
    "film_grain_intensity": 0.06,
    "scene_fringe_intensity": 0.12,
    "lumen_final_gather_quality": 2.0,
    "lumen_reflection_quality": 2.0,
    "lumen_scene_lighting_quality": 1.0,
}


def enable_nanite_on_imported_materials():
    """Interchange's glTF material instances don't carry the Nanite usage flag; without it a cooked or -game run draws the
    default material on every Nanite mesh ("missing usage flag Nanite"). An instance-level usage override fixes that."""
    for path in assets.list_assets(ART, recursive=True, include_folder=False):
        mi = unreal.load_asset(path)
        if isinstance(mi, unreal.MaterialInstanceConstant) and not MEL.has_material_usage(mi, NANITE):
            MEL.set_material_usage_override(mi, NANITE, True, True)
            assets.save_loaded_asset(mi)


def main():
    unreal.AssetRegistryHelpers.get_asset_registry().scan_paths_synchronous(["/Game"], True)
    enable_nanite_on_imported_materials()
    mats = {
        "sky": make_sky(),
        "cobbles": make_wet_cobbles(),
        "brick": make_surface("M_SC_Brick", "castle_brick_07", 250.0, (0.6, 0.55, 0.52), (0.45, 0.95)),
        "stone": make_surface("M_SC_Stone", "damaged_plaster", 200.0, (0.4, 0.4, 0.42), (0.3, 0.8)),
        "timber": make_surface("M_SC_Timber", "rough_wood", 130.0, (0.42, 0.36, 0.32), (0.35, 0.85)),
        "rubber": make_plain("M_SC_Rubber", (0.012, 0.012, 0.012), 0.7),
        "steel": make_plain("M_SC_Steel", (0.16, 0.16, 0.17), 0.38, 1.0),
        "black": make_plain("M_SC_Black", (0.004, 0.004, 0.005), 0.95),
        "bulb": make_glow("M_SC_Bulb", (1.0, 0.62, 0.28), BULB_GLOW),
        "embers": make_glow("M_SC_Embers", (1.0, 0.20, 0.03), 45.0),
        "pane_warm": make_pane("M_SC_PaneWarm", (1.0, 0.50, 0.17), 3.4),
        "pane_dim": make_pane("M_SC_PaneDim", (1.0, 0.56, 0.24), 0.9),
        "pane_dark": make_pane("M_SC_PaneDark", (0, 0, 0), 0.0),
        "instance_glow": make_instance_glow(),
        "ring": make_ring(),
    }
    globals()["LANTERN_BULB"] = mats["bulb"]
    build_map(mats)


BULB_GLOW = 30.0
main()
