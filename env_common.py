"""
Shared 3D Environment, CC0 PBR Materials, Wet Asphalt Puddles, Twilight Sky/Lighting,
and Cycles QA Helpers for "Omagatoki: The Last Lantern" (Blender 4.2+ bpy, 24 fps).

Mendukung:
  - Hirarki 7 sub-collection: Arch_Shell, L1_Hero, L2_Storytelling, L3_MicroClutter,
    Set_Extension, Background_Dressing, Dynamic_Animated
  - Shader Principled BSDF berbasis 8 paket CC0 Poly Haven (projection='BOX', HSV + tint)
  - Aspal basah pascahujan dengan masker genangan cermin (Roughness 0.02, Coat Weight 1.0)
  - Kubah langit senja Omagatoki (Kachi-iro -> Futa-ai -> Akane-iro / #FFC47C)
  - Disiplin pencahayaan & kalibrasi luma agar kepala putih #FFFFFF karakter tetap menonjol
"""

import math
import os
import random
import bpy
import bmesh
import numpy as np
from mathutils import Vector, Matrix

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
TEX_ROOT = os.path.join(BASE_DIR, "assets", "textures")
HDRI_ROOT = os.path.join(BASE_DIR, "assets", "hdri")
PROP_LIB_PATH = os.path.join(BASE_DIR, "assets", "yokocho_props_lib.blend")


def find_hdri_path():
    if not os.path.isdir(HDRI_ROOT):
        return None
    for root, _, files in os.walk(HDRI_ROOT):
        for fn in sorted(files):
            if fn.lower().endswith((".hdr", ".exr")):
                return os.path.join(root, fn)
    return None


# ====================================================================
# 1. COLOR & SCENE UTILITIES
# ====================================================================
def hex_to_rgb01(h):
    h = h.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    return [int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]


def hex_to_linear(h):
    return tuple(((c + 0.055) / 1.055) ** 2.4 if c > 0.04045 else c / 12.92 for c in hex_to_rgb01(h))


def shift_hex(h, factor, cool=0.0):
    r, g, b = hex_to_rgb01(h)
    cl = lambda v: max(0, min(255, int(round(v * 255))))
    return "#{:02x}{:02x}{:02x}".format(
        cl(r * factor - cool * 0.04),
        cl(g * factor - cool * 0.01),
        cl(b * factor + cool * 0.05),
    )


def reset_env_scene(res_x=720, res_y=540):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    try:
        scene.render.engine = "BLENDER_EEVEE_NEXT"
    except Exception:
        scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = int(res_x)
    scene.render.resolution_y = int(res_y)
    scene.render.resolution_percentage = 100
    scene.render.fps = 24
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "None"
    scene.view_settings.exposure = 0.0
    if not scene.world:
        scene.world = bpy.data.worlds.new("Omagatoki_World")
    return scene


def ensure_col(name, parent=None, scene=None):
    scene = scene or bpy.context.scene
    col = bpy.data.collections.get(name)
    if not col:
        col = bpy.data.collections.new(name)
        if parent is None:
            scene.collection.children.link(col)
        else:
            parent.children.link(col)
    return col


def ensure_env_hierarchy(root_name="Col_Env", scene=None):
    scene = scene or bpy.context.scene
    root = ensure_col(root_name, parent=None, scene=scene)
    subs = {}
    for sn in (
        "Arch_Shell",
        "L1_Hero",
        "L2_Storytelling",
        "L3_MicroClutter",
        "Set_Extension",
        "Background_Dressing",
        "Dynamic_Animated",
    ):
        subs[sn] = ensure_col(f"{root_name}_{sn}", parent=root, scene=scene)
    return root, subs


def move_to_col(obj, col):
    for c in list(obj.users_collection):
        c.objects.unlink(obj)
    col.objects.link(obj)
    return obj


def set_smooth(obj):
    if obj.type == "MESH" and obj.data.polygons:
        obj.data.polygons.foreach_set("use_smooth", [True] * len(obj.data.polygons))


# ====================================================================
# 2. CC0 PBR TEXTURE DISCOVERY & SHADER BUILDERS
# ====================================================================
def find_tex_maps(folder_name):
    folder = os.path.join(TEX_ROOT, folder_name)
    out = {"diff": None, "rough": None, "nor": None, "ao": None}
    if not os.path.isdir(folder):
        return out
    for fn in sorted(os.listdir(folder)):
        lo = fn.lower()
        fp = os.path.join(folder, fn)
        if not lo.endswith((".jpg", ".png", ".exr")):
            continue
        if ("_diff_" in lo or "_col_" in lo) and out["diff"] is None:
            out["diff"] = fp
        elif "_rough_" in lo and "_ao_" not in lo and out["rough"] is None:
            out["rough"] = fp
        elif ("_nor_gl_" in lo or "_normal_" in lo) and out["nor"] is None:
            out["nor"] = fp
        elif "_ao_" in lo and "_rough_" not in lo and out["ao"] is None:
            out["ao"] = fp
    return out


def _load_image_cached(path, colorspace="sRGB"):
    norm = os.path.normpath(path)
    for im in bpy.data.images:
        if os.path.normpath(im.filepath) == norm:
            return im
    im = bpy.data.images.load(norm)
    im.colorspace_settings.name = colorspace
    return im


def make_pbr_mat(
    name,
    tex_folder,
    tint_hex="#FFFFFF",
    tint_mix=0.25,
    sat=1.08,
    val=1.0,
    uv_scale=1.0,
    rough_min=0.35,
    rough_max=0.85,
    bump_strength=0.45,
    metallic=0.0,
    coat=0.0,
):
    existing = bpy.data.materials.get(name)
    if existing:
        return existing
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    n, l = mat.node_tree.nodes, mat.node_tree.links
    n.clear()
    out = n.new("ShaderNodeOutputMaterial")
    bsdf = n.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Metallic"].default_value = float(metallic)
    if "Coat Weight" in bsdf.inputs and coat > 0.0:
        bsdf.inputs["Coat Weight"].default_value = float(coat)
        if "Coat Roughness" in bsdf.inputs:
            bsdf.inputs["Coat Roughness"].default_value = 0.08
    l.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tc = n.new("ShaderNodeTexCoord")
    mp = n.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (float(uv_scale), float(uv_scale), float(uv_scale))
    l.new(tc.outputs["Object"], mp.inputs["Vector"])

    maps = find_tex_maps(tex_folder)
    if maps["diff"]:
        tx_d = n.new("ShaderNodeTexImage")
        tx_d.image = _load_image_cached(maps["diff"], "sRGB")
        tx_d.projection = "BOX"
        tx_d.projection_blend = 0.22
        l.new(mp.outputs["Vector"], tx_d.inputs["Vector"])

        hsv = n.new("ShaderNodeHueSaturation")
        hsv.inputs["Saturation"].default_value = float(sat)
        hsv.inputs["Value"].default_value = float(val)
        l.new(tx_d.outputs["Color"], hsv.inputs["Color"])

        mix_c = n.new("ShaderNodeMix")
        mix_c.data_type = "RGBA"
        mix_c.blend_type = "MULTIPLY"
        mix_c.clamp_factor = True
        mix_c.inputs[0].default_value = float(tint_mix)
        m_in = [s for s in mix_c.inputs if s.type == "RGBA"]
        m_out = [s for s in mix_c.outputs if s.type == "RGBA"][0]
        l.new(hsv.outputs["Color"], m_in[0])
        m_in[1].default_value = (*hex_to_linear(tint_hex), 1.0)
        l.new(m_out, bsdf.inputs["Base Color"])
    else:
        bsdf.inputs["Base Color"].default_value = (*hex_to_linear(tint_hex), 1.0)

    if maps["rough"]:
        tx_r = n.new("ShaderNodeTexImage")
        tx_r.image = _load_image_cached(maps["rough"], "Non-Color")
        tx_r.projection = "BOX"
        tx_r.projection_blend = 0.22
        l.new(mp.outputs["Vector"], tx_r.inputs["Vector"])
        mr = n.new("ShaderNodeMapRange")
        mr.clamp = True
        mr.inputs["To Min"].default_value = float(rough_min)
        mr.inputs["To Max"].default_value = float(rough_max)
        l.new(tx_r.outputs["Color"], mr.inputs["Value"])
        l.new(mr.outputs["Result"], bsdf.inputs["Roughness"])
    else:
        bsdf.inputs["Roughness"].default_value = 0.5 * (rough_min + rough_max)

    if maps["nor"] and bump_strength > 0.001:
        tx_n = n.new("ShaderNodeTexImage")
        tx_n.image = _load_image_cached(maps["nor"], "Non-Color")
        tx_n.projection = "BOX"
        tx_n.projection_blend = 0.22
        l.new(mp.outputs["Vector"], tx_n.inputs["Vector"])
        nm = n.new("ShaderNodeNormalMap")
        nm.inputs["Strength"].default_value = float(bump_strength)
        l.new(tx_n.outputs["Color"], nm.inputs["Color"])
        l.new(nm.outputs["Normal"], bsdf.inputs["Normal"])

    return mat


def make_wet_asphalt_puddle_mat(name="Mat_Yokocho_WetAsphalt"):
    """Aspal basah pascahujan dengan genangan cermin (Roughness 0.02, Coat Weight 1.0)."""
    existing = bpy.data.materials.get(name)
    if existing:
        return existing
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    n, l = mat.node_tree.nodes, mat.node_tree.links
    n.clear()
    out = n.new("ShaderNodeOutputMaterial")
    bsdf = n.new("ShaderNodeBsdfPrincipled")
    l.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tc = n.new("ShaderNodeTexCoord")
    mp = n.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (0.45, 0.45, 0.45)
    l.new(tc.outputs["Object"], mp.inputs["Vector"])

    # Procedural puddle mask (multi-scale noise + soft radial puddle pools along alley center)
    ns = n.new("ShaderNodeTexNoise")
    ns.inputs["Scale"].default_value = 0.34
    ns.inputs["Detail"].default_value = 5.0
    ns.inputs["Roughness"].default_value = 0.58
    l.new(tc.outputs["Object"], ns.inputs["Vector"])

    puddle_ramp = n.new("ShaderNodeValToRGB")
    pr = puddle_ramp.color_ramp
    pr.elements[0].position = 0.41
    pr.elements[0].color = (0.0, 0.0, 0.0, 1.0)  # damp asphalt
    pr.elements[1].position = 0.54
    pr.elements[1].color = (1.0, 1.0, 1.0, 1.0)  # mirror puddle
    l.new(ns.outputs["Fac"], puddle_ramp.inputs["Fac"])

    maps = find_tex_maps("polyhaven-asphalt_pit_lane")
    if maps["diff"]:
        tx_d = n.new("ShaderNodeTexImage")
        tx_d.image = _load_image_cached(maps["diff"], "sRGB")
        tx_d.projection = "BOX"
        l.new(mp.outputs["Vector"], tx_d.inputs["Vector"])
        hsv = n.new("ShaderNodeHueSaturation")
        hsv.inputs["Saturation"].default_value = 0.85
        hsv.inputs["Value"].default_value = 0.62
        l.new(tx_d.outputs["Color"], hsv.inputs["Color"])

        mix_wet = n.new("ShaderNodeMix")
        mix_wet.data_type = "RGBA"
        mix_wet.clamp_factor = True
        m_in = [s for s in mix_wet.inputs if s.type == "RGBA"]
        m_out = [s for s in mix_wet.outputs if s.type == "RGBA"][0]
        l.new(puddle_ramp.outputs["Color"], mix_wet.inputs[0])
        l.new(hsv.outputs["Color"], m_in[0])
        m_in[1].default_value = (*hex_to_linear("#161922"), 1.0)
        l.new(m_out, bsdf.inputs["Base Color"])
    else:
        bsdf.inputs["Base Color"].default_value = (*hex_to_linear("#1E222C"), 1.0)

    # Roughness: 0.28 damp aggregate -> 0.02 mirror puddle
    mr_r = n.new("ShaderNodeMapRange")
    mr_r.clamp = True
    mr_r.inputs["To Min"].default_value = 0.26
    mr_r.inputs["To Max"].default_value = 0.02
    l.new(puddle_ramp.outputs["Color"], mr_r.inputs["Value"])
    l.new(mr_r.outputs["Result"], bsdf.inputs["Roughness"])

    if "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = 0.85
    if "Coat Roughness" in bsdf.inputs:
        bsdf.inputs["Coat Roughness"].default_value = 0.03

    if maps["nor"]:
        tx_n = n.new("ShaderNodeTexImage")
        tx_n.image = _load_image_cached(maps["nor"], "Non-Color")
        tx_n.projection = "BOX"
        l.new(mp.outputs["Vector"], tx_n.inputs["Vector"])
        # Flatten normal inside puddles so reflections stay crisp!
        mr_b = n.new("ShaderNodeMapRange")
        mr_b.clamp = True
        mr_b.inputs["To Min"].default_value = 0.55
        mr_b.inputs["To Max"].default_value = 0.02
        l.new(puddle_ramp.outputs["Color"], mr_b.inputs["Value"])
        nm = n.new("ShaderNodeNormalMap")
        l.new(mr_b.outputs["Result"], nm.inputs["Strength"])
        l.new(tx_n.outputs["Color"], nm.inputs["Color"])
        l.new(nm.outputs["Normal"], bsdf.inputs["Normal"])

    return mat


def make_puddle_mirror_mat(name="Mat_Puddle_Mirror"):
    """Kolam genangan air cermin khusus pada titik pantulan hero SH01, SH02, SH11."""
    existing = bpy.data.materials.get(name)
    if existing:
        return existing
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    n, l = mat.node_tree.nodes, mat.node_tree.links
    n.clear()
    out = n.new("ShaderNodeOutputMaterial")
    bsdf = n.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (*hex_to_linear("#10141E"), 1.0)
    bsdf.inputs["Roughness"].default_value = 0.015
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = 0.85
    if "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = 1.0
    if "Coat Roughness" in bsdf.inputs:
        bsdf.inputs["Coat Roughness"].default_value = 0.01

    tc = n.new("ShaderNodeTexCoord")
    ns = n.new("ShaderNodeTexNoise")
    ns.inputs["Scale"].default_value = 22.0
    ns.inputs["Detail"].default_value = 2.0
    l.new(tc.outputs["Object"], ns.inputs["Vector"])
    bmp = n.new("ShaderNodeBump")
    bmp.inputs["Strength"].default_value = 0.018
    l.new(ns.outputs["Fac"], bmp.inputs["Height"])
    l.new(bmp.outputs["Normal"], bsdf.inputs["Normal"])
    l.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def make_emissive_mat(name, hex_color, strength=4.0, base_hex=None):
    existing = bpy.data.materials.get(name)
    if existing:
        return existing
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    n, l = mat.node_tree.nodes, mat.node_tree.links
    n.clear()
    out = n.new("ShaderNodeOutputMaterial")
    bsdf = n.new("ShaderNodeBsdfPrincipled")
    bhex = base_hex or hex_color
    bsdf.inputs["Base Color"].default_value = (*hex_to_linear(bhex), 1.0)
    bsdf.inputs["Roughness"].default_value = 0.35
    if "Emission Color" in bsdf.inputs:
        bsdf.inputs["Emission Color"].default_value = (*hex_to_linear(hex_color), 1.0)
        bsdf.inputs["Emission Strength"].default_value = float(strength)
    l.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def make_glass_mat(name, tint_hex="#DDEEF8", ior=1.333, roughness=0.06):
    existing = bpy.data.materials.get(name)
    if existing:
        return existing
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    n, l = mat.node_tree.nodes, mat.node_tree.links
    n.clear()
    out = n.new("ShaderNodeOutputMaterial")
    bsdf = n.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (*hex_to_linear(tint_hex), 1.0)
    bsdf.inputs["Roughness"].default_value = float(roughness)
    bsdf.inputs["IOR"].default_value = float(ior)
    if "Transmission Weight" in bsdf.inputs:
        bsdf.inputs["Transmission Weight"].default_value = 0.88
    l.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def make_solid_mat(name, hex_color, roughness=0.65, metallic=0.0):
    existing = bpy.data.materials.get(name)
    if existing:
        return existing
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    n, l = mat.node_tree.nodes, mat.node_tree.links
    n.clear()
    out = n.new("ShaderNodeOutputMaterial")
    bsdf = n.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (*hex_to_linear(hex_color), 1.0)
    bsdf.inputs["Roughness"].default_value = float(roughness)
    bsdf.inputs["Metallic"].default_value = float(metallic)
    l.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


# ====================================================================
# 3. TWILIGHT SKY, LIGHTING & GEOMETRY HELPERS
# ====================================================================
def setup_omagatoki_sky_and_lights(scene, col_rig, mode="twilight"):
    """Langit HDRI senja berawan realistis (belfast_sunset_puresky) + low backlit twilight sun."""
    world = scene.world
    world.use_nodes = True
    wn, wl = world.node_tree.nodes, world.node_tree.links
    wn.clear()
    out = wn.new("ShaderNodeOutputWorld")

    hdri_path = find_hdri_path()
    bg_cam = wn.new("ShaderNodeBackground")
    if hdri_path:
        tc = wn.new("ShaderNodeTexCoord")
        mp = wn.new("ShaderNodeMapping")
        mp.inputs["Location"].default_value = (0.0, 0.0, 0.0)
        mp.inputs["Rotation"].default_value = (0.0, 0.0, math.radians(-78.0))
        wl.new(tc.outputs["Generated"], mp.inputs["Vector"])

        env_tex = wn.new("ShaderNodeTexEnvironment")
        env_tex.image = bpy.data.images.load(hdri_path, check_existing=True)
        wl.new(mp.outputs["Vector"], env_tex.inputs["Vector"])

        gam = wn.new("ShaderNodeGamma")
        gam.inputs["Gamma"].default_value = 1.48
        wl.new(env_tex.outputs["Color"], gam.inputs["Color"])

        hsv = wn.new("ShaderNodeHueSaturation")
        hsv.inputs["Saturation"].default_value = 1.38
        hsv.inputs["Value"].default_value = 1.0
        wl.new(gam.outputs["Color"], hsv.inputs["Color"])

        tint = wn.new("ShaderNodeMix")
        tint.data_type = "RGBA"
        tint.blend_type = "MULTIPLY"
        tint.clamp_factor = True
        tint.inputs[0].default_value = 0.28
        t_in = [s for s in tint.inputs if s.type == "RGBA"]
        t_out = [s for s in tint.outputs if s.type == "RGBA"][0]
        wl.new(hsv.outputs["Color"], t_in[0])
        t_in[1].default_value = (*hex_to_linear("#FFC086" if mode == "climax" else "#FFA86E"), 1.0)
        wl.new(t_out, bg_cam.inputs["Color"])
        # Compensated for exposure (+0.86 / +1.06) so clouds stay rich and unclipped
        bg_cam.inputs["Strength"].default_value = 0.25 if mode == "climax" else 0.29
    else:
        tc = wn.new("ShaderNodeTexCoord")
        sep = wn.new("ShaderNodeSeparateXYZ")
        wl.new(tc.outputs["Generated"], sep.inputs["Vector"])
        cr = wn.new("ShaderNodeValToRGB")
        elts = cr.color_ramp.elements
        elts[0].position = 0.02
        elts[0].color = (*hex_to_linear("#FFC47C" if mode == "climax" else "#FFA66B"), 1.0)
        e_mid = elts.new(0.22)
        e_mid.color = (*hex_to_linear("#614E6E"), 1.0)
        elts[1].position = 0.55
        elts[1].color = (*hex_to_linear("#1E2232"), 1.0)
        wl.new(sep.outputs["Z"], cr.inputs["Fac"])
        bg_cam.inputs["Strength"].default_value = 1.45
        wl.new(cr.outputs["Color"], bg_cam.inputs["Color"])

    # Diffuse sky fill: cool violet-indigo ambient fill calibrated for luma 100-130/255
    bg_fill = wn.new("ShaderNodeBackground")
    bg_fill.inputs["Color"].default_value = (*hex_to_linear("#787DC0"), 1.0)
    bg_fill.inputs["Strength"].default_value = 2.65 if mode == "twilight" else 2.95

    lp = wn.new("ShaderNodeLightPath")
    cam_or_glossy = wn.new("ShaderNodeMath")
    cam_or_glossy.operation = "MAXIMUM"
    wl.new(lp.outputs["Is Camera Ray"], cam_or_glossy.inputs[0])
    wl.new(lp.outputs["Is Glossy Ray"], cam_or_glossy.inputs[1])

    mix_s = wn.new("ShaderNodeMixShader")
    wl.new(cam_or_glossy.outputs["Value"], mix_s.inputs["Fac"])
    wl.new(bg_fill.outputs["Background"], mix_s.inputs[1])
    wl.new(bg_cam.outputs["Background"], mix_s.inputs[2])
    wl.new(mix_s.outputs["Shader"], out.inputs["Surface"])

    scene.view_settings.exposure = 0.86 if mode == "twilight" else 1.06

    # Low backlit twilight sun from +Y casting warm rim across wet alley
    bpy.ops.object.light_add(
        type="SUN",
        location=(3.0, 38.0, 14.0),
        rotation=(math.radians(-78.0), math.radians(10.0), math.radians(-168.0)),
    )
    sun = bpy.context.active_object
    sun.name = "Omagatoki_Twilight_Sun"
    sun.data.color = hex_to_rgb01("#FFB36B")
    sun.data.energy = 3.2 if mode == "twilight" else 2.4
    sun.data.angle = math.radians(2.2)
    move_to_col(sun, col_rig)

    # Soft front-alley cool sky fill light calibrated for luma 100-130/255 (hidden from road glossy reflections)
    bpy.ops.object.light_add(type="AREA", location=(0.0, -3.5, 5.2), rotation=(math.radians(65.0), 0.0, 0.0))
    fill = bpy.context.active_object
    fill.name = "Omagatoki_Alley_Fill"
    fill.data.color = hex_to_rgb01("#9AA8E0")
    fill.data.energy = 345.0 if mode == "twilight" else 365.0
    fill.data.size = 7.0
    fill.visible_glossy = False
    move_to_col(fill, col_rig)
    return sun, fill


def add_box(name, loc, scale, mat, col, rot=(0, 0, 0), bevel=0.012):
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=loc, rotation=rot)
    obj = bpy.context.active_object
    obj.name = name
    obj.scale = scale
    bpy.ops.object.transform_apply(scale=True)
    obj.data.materials.append(mat)
    if bevel > 0.0005:
        bv = obj.modifiers.new("Bevel", "BEVEL")
        bv.width = bevel
        bv.segments = 2
        bv.limit_method = "ANGLE"
    move_to_col(obj, col)
    return obj


def add_cyl(name, loc, radius, depth, mat, col, rot=(0, 0, 0), seg=20, smooth=True):
    bpy.ops.mesh.primitive_cylinder_add(vertices=seg, radius=radius, depth=depth, location=loc, rotation=rot)
    obj = bpy.context.active_object
    obj.name = name
    obj.data.materials.append(mat)
    if smooth:
        set_smooth(obj)
    move_to_col(obj, col)
    return obj


def add_catenary_cable(name, p0, p1, sag, radius, mat, col, steps=12):
    c = bpy.data.curves.new(name + "_C", type="CURVE")
    c.dimensions = "3D"
    c.bevel_depth = radius
    c.bevel_resolution = 3
    s = c.splines.new("POLY")
    s.points.add(steps)
    v0, v1 = Vector(p0), Vector(p1)
    for i in range(steps + 1):
        t = i / float(steps)
        pt = v0.lerp(v1, t)
        pt.z -= sag * 4.0 * t * (1.0 - t)
        s.points[i].co = (pt.x, pt.y, pt.z, 1.0)
    obj = bpy.data.objects.new(name, c)
    obj.data.materials.append(mat)
    move_to_col(obj, col)
    return obj


def add_point_light(name, loc, color_hex, energy, radius, col):
    ld = bpy.data.lights.new(name, type="POINT")
    ld.color = hex_to_rgb01(color_hex)
    ld.energy = float(energy)
    ld.shadow_soft_size = float(radius)
    obj = bpy.data.objects.new(name, ld)
    obj.location = loc
    move_to_col(obj, col)
    return obj


def ground_at_z(obj, z_target=0.0):
    bpy.context.view_layer.update()
    pts = [obj.matrix_world @ Vector(b) for b in obj.bound_box]
    min_z = min(p.z for p in pts)
    obj.location.z += (z_target - min_z)


def load_prop_library(lib_path=PROP_LIB_PATH):
    """Memuat seluruh koleksi Prop_* dari pustaka .blend tanpa menautkan master ke scene root."""
    if not os.path.isfile(lib_path):
        raise FileNotFoundError(f"Prop library not found: {lib_path}")
    with bpy.data.libraries.load(lib_path, link=False) as (data_from, data_to):
        wanted = [n for n in data_from.collections if n.startswith("Prop_") and n not in bpy.data.collections]
        data_to.collections = wanted
    for cname in list(bpy.data.collections.keys()):
        if cname.startswith("Prop_"):
            bpy.data.collections[cname].use_fake_user = True
    return [c.name for c in bpy.data.collections if c.name.startswith("Prop_")]


def place_prop_instance(col_name, name, loc, rot_z=0.0, scale=1.0, target_col=None):
    """Menempatkan Collection Instance properti realistis pada posisi/rotasi/skala yang diminta."""
    src_col = bpy.data.collections.get(col_name)
    if src_col is None:
        raise KeyError(f"Prop collection not loaded: {col_name}")
    obj = bpy.data.objects.new(name, None)
    obj.empty_display_type = "PLAIN_AXES"
    obj.empty_display_size = 0.05
    obj.instance_type = "COLLECTION"
    obj.instance_collection = src_col
    obj.location = Vector(loc)
    obj.rotation_euler = (0.0, 0.0, float(rot_z))
    if isinstance(scale, (tuple, list)):
        obj.scale = tuple(float(v) for v in scale)
    else:
        s = float(scale)
        obj.scale = (s, s, s)
    if target_col is not None:
        target_col.objects.link(obj)
    else:
        bpy.context.scene.collection.objects.link(obj)
    return obj


# ====================================================================
# 4. CYCLES RENDER PREP & 2x2 / GRAYSCALE VALUE AUDIT
# ====================================================================
def prepare_cycles_render(scene, samples=18, keep_transparent=False):
    from characters_bpy import convert_materials_for_cycles_cel
    convert_materials_for_cycles_cel(scene)

    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = int(samples)
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.015
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = "OPENIMAGEDENOISE"
    scene.cycles.max_bounces = 4
    scene.cycles.diffuse_bounces = 2
    scene.cycles.glossy_bounces = 2
    scene.cycles.transmission_bounces = 4
    scene.cycles.volume_bounces = 0
    scene.cycles.sample_clamp_indirect = 10.0
    scene.cycles.transparent_max_bounces = 16
    scene.render.film_transparent = bool(keep_transparent)

    pure_2d_layers = {"VL_Torso_Outline", "VL_Limbs_And_Back", "VL_Head"}
    for vl in scene.view_layers:
        if hasattr(vl, "cycles") and hasattr(vl.cycles, "use_denoising"):
            vl.cycles.use_denoising = vl.name not in pure_2d_layers


def point_camera_at(cam_obj, cam_loc, target_loc, lens=35.0):
    cam_obj.location = Vector(cam_loc)
    direction = (Vector(target_loc) - Vector(cam_loc)).normalized()
    cam_obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    cam_obj.data.lens = float(lens)
    cam_obj.data.sensor_fit = "HORIZONTAL"
    cam_obj.data.sensor_width = 36.0
    cam_obj.data.clip_start = 0.05
    cam_obj.data.clip_end = 450.0


def save_grid_2x2(tl_path, tr_path, bl_path, br_path, out_path):
    def load_arr(p):
        im = bpy.data.images.load(p)
        im.colorspace_settings.name = "Non-Color"
        w, h = im.size
        arr = np.empty(w * h * 4, dtype=np.float32)
        im.pixels.foreach_get(arr)
        bpy.data.images.remove(im)
        return arr.reshape((h, w, 4))

    tl, tr, bl, br = load_arr(tl_path), load_arr(tr_path), load_arr(bl_path), load_arr(br_path)
    top_row = np.concatenate([tl, tr], axis=1)
    bot_row = np.concatenate([bl, br], axis=1)
    grid = np.concatenate([bot_row, top_row], axis=0)
    gh, gw, _ = grid.shape
    out_im = bpy.data.images.new("Grid_2x2", width=gw, height=gh, alpha=True)
    out_im.colorspace_settings.name = "Non-Color"
    out_im.pixels.foreach_set(grid.ravel())
    out_im.filepath_raw = out_path
    out_im.file_format = "PNG"
    out_im.save()
    bpy.data.images.remove(out_im)


def save_grayscale_value_check(src_path, out_path):
    im = bpy.data.images.load(src_path)
    im.colorspace_settings.name = "Non-Color"
    w, h = im.size
    arr = np.empty(w * h * 4, dtype=np.float32)
    im.pixels.foreach_get(arr)
    bpy.data.images.remove(im)

    rgba = arr.reshape((h, w, 4))
    lum = 0.2126 * rgba[:, :, 0] + 0.7152 * rgba[:, :, 1] + 0.0722 * rgba[:, :, 2]
    mean_255 = float(np.mean(lum) * 255.0)
    p98_255 = float(np.percentile(lum, 98) * 255.0)
    print(f"Value Check [{os.path.basename(src_path)}]: mean={mean_255:.1f}/255, p98={p98_255:.1f}/255")

    gray = np.empty_like(rgba)
    gray[:, :, 0] = lum
    gray[:, :, 1] = lum
    gray[:, :, 2] = lum
    gray[:, :, 3] = rgba[:, :, 3]

    out_im = bpy.data.images.new("Gray_ValueCheck", width=w, height=h, alpha=True)
    out_im.colorspace_settings.name = "Non-Color"
    out_im.pixels.foreach_set(gray.ravel())
    out_im.filepath_raw = out_path
    out_im.file_format = "PNG"
    out_im.save()
    bpy.data.images.remove(out_im)
