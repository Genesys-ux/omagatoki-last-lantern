"""
Omagatoki: The Last Lantern — 2.5D Character Builder, Animator & Turnaround Renderer
(Blender 4.2+ EEVEE Next / Cycles CPU)

Memadukan secara presisi:
  1. Global Rule (GEMINI.md): Masking Effect 2.5D Rig 3D — kepala bulat agak melebar putih datar (#FFFFFF),
     mata oval gelap (#2A1612) tinggi & berdekatan di bawah kelopak datar, mulut deadpan minimalis,
     TANPA hidung & TANPA rona pipi; tubuh pir (bodyW 0.82, roundBottom), tabung lengan (#3A2418) &
     kaki (#2B2230) lengkung (noodle), tangan sarung putih (mitten), dan garis luar cokelat gelap (#2A1612).
  2. Skill (3d-cinematic-animation-director/SKILL.md §2): Arsitektur `Character_25D_Root` terpadu Blender (`bpy`),
     penapakan tanah presisi z=0.000, dan animasi wajah/tubuh non-linear + on-twos (12 fps @ 24 fps).
  3. Production Bible "Omagatoki: The Last Lantern" §2: Palet Dentōshoku (Ai-iro, Shu-iro, Shironeri,
     Sumi-iro, Kachi-iro, Kitsune-iro, Yamabuki-iro, Futa-ai) untuk 7 karakter:
     - Main Cast (4): renji, renji_lit, kitsune_leader, kitsune_attendant
     - Secondary Cast (3): grandfather, izakaya_master, commuter_npc

Jalankan headless:
    blender --background --python characters_bpy.py -- --mode all --engine cycles_cpu
"""

import argparse
import json
import math
import os
import sys
import bpy
import bmesh
import numpy as np
from mathutils import Vector, Matrix

# ====================================================================
# 1. PALET DENTŌSHOKU & PRESET KARAKTER "OMAGATOKI: THE LAST LANTERN"
# ====================================================================
PALETTE = {
    "AI_IRO":       "#264348",
    "AI_IRO_BORO":  "#355961",
    "SHU_IRO":      "#FF3500",
    "SHIRONERI":    "#FCFAF2",
    "SUMI_IRO":     "#27221F",
    "KACHI_IRO":    "#181B26",
    "KITSUNE_IRO":  "#985629",
    "YAMABUKI_IRO": "#FFA400",
    "WASHI_LIT":    "#FFE082",
    "FUTA_AI":      "#524163",
    "RENJI_HAIR":   "#1A2130",
    "INK_ESPRESSO": "#2A1612",
    "ARM_NOODLE":   "#3A2418",
    "LEG_NOODLE":   "#2B2230",
    "WHITE_FLAT":   "#FFFFFF",
}

MAIN_CAST_ORDER = ["renji", "renji_lit", "kitsune_leader", "kitsune_attendant"]
SECONDARY_CAST_ORDER = ["grandfather", "izakaya_master", "commuter_npc"]
ALL_CAST_ORDER = MAIN_CAST_ORDER + SECONDARY_CAST_ORDER

CHARACTER_PRESETS = {
    "renji": {
        "displayName": "Renji Kurosawa (19, Pemagang Kyō-Chōchin — Unlit, 174 cm)",
        "role": "main",
        "heightCm": 174,
        "bodyWidth": 0.82,
        "headShape": "bean",
        "shadingMode": "flat2d",
        "skinColor": "#FFFFFF",
        "hair": "wolf_cut_damp",
        "hairColor": "#1A2130",
        "expr": "deadpan_resolve",
        "liveFace": True,
        "mouthOverride": "auto",
        "dialogueText": "Not yet. Don't go dark yet.",
        "pose": "lantern_cradle",
        "outfit": "renji_noragi",
        "primaryColor": "#264348",
        "secondaryColor": "#181B26",
        "accentColor": "#FF3500",
        "headgear": "none",
        "handprop": "kyo_chochin_unlit",
        "backprop": "none",
        "sumiKnuckle": True,
        "bg": "studio",
        "outlineScale": 1.0,
        "lightAngle": -32,
    },
    "renji_lit": {
        "displayName": "Renji Kurosawa — Klimaks SH11 (Lit Kitsunebi, 174 cm)",
        "role": "main",
        "heightCm": 174,
        "bodyWidth": 0.82,
        "headShape": "bean",
        "shadingMode": "flat2d",
        "skinColor": "#FFFFFF",
        "hair": "wolf_cut_damp",
        "hairColor": "#1A2130",
        "expr": "gentle_smile",
        "liveFace": True,
        "mouthOverride": "auto",
        "dialogueText": "The alley remembers who still keeps its light.",
        "pose": "lantern_offer",
        "outfit": "renji_noragi",
        "primaryColor": "#264348",
        "secondaryColor": "#181B26",
        "accentColor": "#FFA400",
        "headgear": "none",
        "handprop": "kyo_chochin_lit",
        "backprop": "none",
        "sumiKnuckle": True,
        "bg": "studio",
        "outlineScale": 1.0,
        "lightAngle": -32,
    },
    "kitsune_leader": {
        "displayName": "Kitsune no Gyōretsu — Pemimpin Roh Rubah (178 cm)",
        "role": "main",
        "heightCm": 178,
        "bodyWidth": 0.82,
        "headShape": "bean",
        "shadingMode": "flat2d",
        "skinColor": "#FFFFFF",
        "hair": "spirit_long_swept",
        "hairColor": "#1E2230",
        "expr": "spirit_serene",
        "liveFace": True,
        "mouthOverride": "auto",
        "dialogueText": "",
        "pose": "spirit_bow",
        "outfit": "spirit_sumi_robe",
        "primaryColor": "#1E2230",
        "secondaryColor": "#27221F",
        "accentColor": "#FFA400",
        "headgear": "kitsune_mask_leader",
        "handprop": "kitsunebi_lantern",
        "backprop": "spirit_ribbon",
        "sumiKnuckle": False,
        "bg": "studio",
        "outlineScale": 1.0,
        "lightAngle": -32,
    },
    "kitsune_attendant": {
        "displayName": "Kitsune no Gyōretsu — Pengiring Roh Rubah (162 cm)",
        "role": "main",
        "heightCm": 162,
        "bodyWidth": 0.80,
        "headShape": "bean",
        "shadingMode": "flat2d",
        "skinColor": "#FFFFFF",
        "hair": "spirit_bob",
        "hairColor": "#252338",
        "expr": "spirit_serene",
        "liveFace": True,
        "mouthOverride": "auto",
        "dialogueText": "",
        "pose": "spirit_glide",
        "outfit": "spirit_futaai_robe",
        "primaryColor": "#524163",
        "secondaryColor": "#1E2230",
        "accentColor": "#FFA400",
        "headgear": "kitsune_mask_attendant",
        "handprop": "kitsunebi_orb",
        "backprop": "spirit_ribbon",
        "sumiKnuckle": False,
        "bg": "studio",
        "outlineScale": 1.0,
        "lightAngle": -32,
    },
    "grandfather": {
        "displayName": "Kakek Kurosawa (72, Empu Lentera / V.O., 164 cm)",
        "role": "secondary",
        "heightCm": 164,
        "bodyWidth": 0.84,
        "headShape": "bean",
        "shadingMode": "flat2d",
        "skinColor": "#FFFFFF",
        "hair": "elder_tidy_white",
        "hairColor": "#E6E3DC",
        "expr": "weathered_calm",
        "liveFace": True,
        "mouthOverride": "auto",
        "dialogueText": "They call twilight tasogare—the hour you can no longer read a face.",
        "pose": "hold_item",
        "outfit": "samue_craft",
        "primaryColor": "#3A4A54",
        "secondaryColor": "#4E3A2A",
        "accentColor": "#FCFAF2",
        "headgear": "none",
        "handprop": "fude_brush",
        "backprop": "none",
        "sumiKnuckle": False,
        "bg": "studio",
        "outlineScale": 1.0,
        "lightAngle": -32,
    },
    "izakaya_master": {
        "displayName": "Penjaga Kedai Yakitori (45, NPC Yokocho, 170 cm)",
        "role": "secondary",
        "heightCm": 170,
        "bodyWidth": 0.86,
        "headShape": "round",
        "shadingMode": "flat2d",
        "skinColor": "#FFFFFF",
        "hair": "cropped_yokocho",
        "hairColor": "#1E1C1B",
        "expr": "deadpan_resolve",
        "liveFace": True,
        "mouthOverride": "auto",
        "dialogueText": "",
        "pose": "hold_item",
        "outfit": "happi_izakaya",
        "primaryColor": "#264348",
        "secondaryColor": "#181B26",
        "accentColor": "#FF3500",
        "headgear": "hachimaki",
        "handprop": "uchiwa_fan",
        "backprop": "none",
        "sumiKnuckle": False,
        "bg": "studio",
        "outlineScale": 1.0,
        "lightAngle": -32,
    },
    "commuter_npc": {
        "displayName": "Komuter Pascahujan (32, NPC Yokocho, 176 cm)",
        "role": "secondary",
        "heightCm": 176,
        "bodyWidth": 0.82,
        "headShape": "oval",
        "shadingMode": "flat2d",
        "skinColor": "#FFFFFF",
        "hair": "salaryman_neat",
        "hairColor": "#1E1F28",
        "expr": "deadpan_tired",
        "liveFace": True,
        "mouthOverride": "auto",
        "dialogueText": "",
        "pose": "umbrella_hold",
        "outfit": "commuter_trench",
        "primaryColor": "#3B4352",
        "secondaryColor": "#1F242D",
        "accentColor": "#985629",
        "headgear": "none",
        "handprop": "vinyl_kasa",
        "backprop": "none",
        "sumiKnuckle": False,
        "bg": "studio",
        "outlineScale": 1.0,
        "lightAngle": -32,
    },
}

# ====================================================================
# 1B. ANATOMY & BULLETPROOF 2.5D OUTLINE CONSTANTS (#2A1612 ESPRESSO)
# ====================================================================
# Uniform rounded slightly wide bean head (headR ~ 0.30, H/W ~ 0.93)
Z_HEAD, HEAD_RX, HEAD_RY, HEAD_RZ = 1.385, 0.312, 0.302, 0.290
# Pear-shaped torso base (roundBottom: true, bodyW: 0.82)
Z_TORSO, TORSO_RX, TORSO_RY, TORSO_HZ = 0.855, 0.214, 0.212, 0.285

HEAD_SHAPES = {
    "bean":  dict(rx=1.00, ry=1.00, rz=1.00, cheek=0.052, cz=-0.20, cw=0.44, top=-0.036, jaw=0.000, chin=0.000, cflat=-0.035, cpt=0.000, sq=0.00, wb=0.45),
    "round": dict(rx=1.06, ry=1.02, rz=0.98, cheek=0.072, cz=-0.12, cw=0.54, top=-0.020, jaw=0.025, chin=0.000, cflat=-0.020, cpt=0.000, sq=0.01, wb=0.25),
    "oval":  dict(rx=0.94, ry=0.95, rz=1.05, cheek=0.024, cz=-0.10, cw=0.48, top=-0.028, jaw=0.000, chin=-0.055, cflat=0.010, cpt=0.020, sq=0.00, wb=0.25),
}

# Calibrated to ~4.5 px screen space at 1000 px frame height; never pure black
HEAD_OUTLINE_THICKNESS = 0.025
HEAD_OUTLINE_MIN_FACTOR = 0.76
HAIR_OUTLINE_THICKNESS = 0.024
HAIR_OUTLINE_MIN_FACTOR = 0.78
TORSO_OUTLINE_BASE = 0.022
TORSO_OUTLINE_VAR = 0.008


def compute_head_ink_weight(co, sp, hair_style="wolf_cut_damp"):
    """Variable-width espresso ink (#2A1612) thicker on lower/shadow contour, unbroken on 3/4."""
    rz_eff = HEAD_RZ * sp["rz"]
    nz = max(-1.0, min(1.0, (co.z - Z_HEAD) / rz_eff))
    ang = math.atan2(co.y, co.x)
    w = max(
        HEAD_OUTLINE_MIN_FACTOR,
        min(
            1.0,
            0.46
            + 0.56 * (((1.0 - nz) * 0.5) ** 1.15)
            + (0.08 * math.sin(2.0 * ang + 0.5) + 0.05 * math.cos(3.0 * ang - 0.3))
            * (0.4 + 0.6 * (1.0 - abs(nz))),
        ),
    )
    if hair_style not in ("bald",) and nz > 0.60 and co.y > 0.08:
        scalp_fade = max(0.0, 1.0 - (nz - 0.60) / 0.22) * max(0.0, 1.0 - (co.y - 0.08) / 0.14)
        w *= max(0.0, min(1.0, scalp_fade))
    return w


def compute_hair_ink_weight(co, ring_idx, rz_eff):
    if ring_idx < 2:
        return 0.0
    ht = max(0.0, 1.0 - max(0.0, (co.z - Z_HEAD) / rz_eff - 0.18) * 0.65)
    ang = math.atan2(co.y, co.x)
    bw_ink = 0.09 * math.sin(2.0 * ang + 0.8) + 0.05 * math.cos(4.0 * ang)
    ef = min(1.0, max(0.0, (ring_idx - 2) - 0.5) / 3.5)
    return max(0.0, min(1.0, ef * max(0.66, 0.66 + 0.34 * ht + bw_ink)))


def compute_torso_ink_weight(co):
    """Dynamic line weight matching compute_head_ink_weight (thicker on lower/shadow contour)."""
    sz = max(-1.0, min(1.0, (co.z - Z_TORSO) / TORSO_HZ))
    ang = math.atan2(co.y, co.x)
    w = max(
        HEAD_OUTLINE_MIN_FACTOR,
        min(
            1.0,
            0.48
            + 0.54 * (((1.0 - sz) * 0.5) ** 1.15)
            + (0.08 * math.sin(2.0 * ang - 0.4) + 0.05 * math.cos(3.0 * ang))
            * (0.4 + 0.6 * (1.0 - abs(sz))),
        ),
    )
    return w


def compute_torso_outline_offset(co, normal, body_w=0.82):
    sz = max(-1.0, min(1.0, (co.z - Z_TORSO) / TORSO_HZ))
    w = compute_torso_ink_weight(co)
    radial_thick = TORSO_OUTLINE_BASE + TORSO_OUTLINE_VAR * w
    z_taper = 1.0 if sz <= 0.85 else max(0.85, 1.0 - (sz - 0.85) / 0.50)
    return Vector((
        co.x + normal.x * radial_thick,
        co.y + normal.y * radial_thick,
        co.z + normal.z * radial_thick * z_taper,
    ))


# ====================================================================
# 2. COLOR & SHADER HELPERS (EEVEE & CYCLES IDENTICAL + MASKING HEAD)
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
    return "#{:02x}{:02x}{:02x}".format(cl(r * factor - cool * 0.04), cl(g * factor - cool * 0.01), cl(b * factor + cool * 0.05))


def lift_hex(h, mix_w):
    r, g, b = hex_to_rgb01(h)
    cl = lambda v: max(0, min(255, int(round(v * 255))))
    return "#{:02x}{:02x}{:02x}".format(cl(r + (1 - r) * mix_w), cl(g + (1 - g) * mix_w), cl(b + (1 - b) * mix_w))


def get_mat_emission_rgba(mat):
    """Read linear RGBA directly from ShaderNodeEmission on head/torso outline material."""
    if mat and mat.use_nodes and mat.node_tree:
        for nd in mat.node_tree.nodes:
            if nd.type == "EMISSION" and "Color" in nd.inputs:
                return tuple(float(c) for c in nd.inputs["Color"].default_value)
    return (*hex_to_linear(PALETTE["INK_ESPRESSO"]), 1.0)


def linear_rgba_to_hex(rgba):
    def _to_srgb(u):
        u = max(0.0, min(1.0, float(u)))
        return 12.92 * u if u <= 0.0031308 else 1.055 * (u ** (1.0 / 2.4)) - 0.055
    r, g, b = (int(round(_to_srgb(c) * 255.0)) for c in rgba[:3])
    return "#{:02x}{:02x}{:02x}".format(max(0, min(255, r)), max(0, min(255, g)), max(0, min(255, b)))


def make_flat_mat_rgba(name, rgba, backface_cull=False):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    mat.roughness = 1.0
    mat.specular_intensity = 0.0
    n, l = mat.node_tree.nodes, mat.node_tree.links
    n.clear()
    out = n.new("ShaderNodeOutputMaterial")
    emit = n.new("ShaderNodeEmission")
    lin = tuple(float(c) for c in rgba[:4])
    if len(lin) == 3:
        lin = (*lin, 1.0)
    emit.inputs["Color"].default_value = lin
    emit.inputs["Strength"].default_value = 1.0
    mat.use_backface_culling = backface_cull
    if backface_cull:
        if hasattr(mat, "use_backface_culling_shadow"):
            mat.use_backface_culling_shadow = True
        l.new(emit.outputs["Emission"], out.inputs["Surface"])
    else:
        lp = n.new("ShaderNodeLightPath")
        pbsdf = n.new("ShaderNodeBsdfPrincipled")
        pbsdf.inputs["Base Color"].default_value = lin
        pbsdf.inputs["Roughness"].default_value = 1.0
        if "Specular IOR Level" in pbsdf.inputs:
            pbsdf.inputs["Specular IOR Level"].default_value = 0.0
        if "Metallic" in pbsdf.inputs:
            pbsdf.inputs["Metallic"].default_value = 0.0
        mix_sh = n.new("ShaderNodeMixShader")
        l.new(lp.outputs["Is Camera Ray"], mix_sh.inputs["Fac"])
        l.new(pbsdf.outputs["BSDF"], mix_sh.inputs[1])
        l.new(emit.outputs["Emission"], mix_sh.inputs[2])
        l.new(mix_sh.outputs["Shader"], out.inputs["Surface"])
    return mat


def make_flat_mat(name, hex_color, backface_cull=False):
    return make_flat_mat_rgba(name, (*hex_to_linear(hex_color), 1.0), backface_cull=backface_cull)


def make_masking_head_mat(name, hex_color="#FFFFFF"):
    """Pure flat white (#FFFFFF) Masking Effect head on camera ray; Principled BSDF on bounce/shadow rays."""
    mat = make_flat_mat(name, hex_color, backface_cull=False)
    mat["char_cel_25d"] = True
    return mat


def make_glow_lantern_mat(name, core_hex="#FFA400", edge_hex="#FFE082", strength=2.6):
    """Warm Kitsunebi glowing paper/spirit lantern material (Yamabuki-iro core + bright washi)."""
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    mat["char_cel_25d"] = True
    n, l = mat.node_tree.nodes, mat.node_tree.links
    n.clear()
    out = n.new("ShaderNodeOutputMaterial")
    geo = n.new("ShaderNodeNewGeometry")
    dot = n.new("ShaderNodeVectorMath")
    dot.operation = "DOT_PRODUCT"
    mr = n.new("ShaderNodeMapRange")
    mr.clamp = True
    mr.inputs["From Min"].default_value = 0.10
    mr.inputs["From Max"].default_value = 0.90
    mix = n.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.clamp_factor = True
    rgba_in = [s for s in mix.inputs if s.type == "RGBA"]
    rgba_in[0].default_value = (*hex_to_linear(core_hex), 1.0)
    rgba_in[1].default_value = (*hex_to_linear(edge_hex), 1.0)
    rgba_out = [s for s in mix.outputs if s.type == "RGBA"][0]

    emit = n.new("ShaderNodeEmission")
    emit.inputs["Strength"].default_value = strength
    l.new(geo.outputs["Normal"], dot.inputs[0])
    l.new(geo.outputs["Incoming"], dot.inputs[1])
    l.new(dot.outputs["Value"], mr.inputs["Value"])
    l.new(mr.outputs["Result"], mix.inputs[0])
    l.new(rgba_out, emit.inputs["Color"])

    lp = n.new("ShaderNodeLightPath")
    pbsdf = n.new("ShaderNodeBsdfPrincipled")
    pbsdf.inputs["Base Color"].default_value = (*hex_to_linear(core_hex), 1.0)
    if "Emission Color" in pbsdf.inputs:
        pbsdf.inputs["Emission Color"].default_value = (*hex_to_linear(core_hex), 1.0)
        pbsdf.inputs["Emission Strength"].default_value = strength * 0.8
    mix_sh = n.new("ShaderNodeMixShader")
    l.new(lp.outputs["Is Camera Ray"], mix_sh.inputs["Fac"])
    l.new(pbsdf.outputs["BSDF"], mix_sh.inputs[1])
    l.new(emit.outputs["Emission"], mix_sh.inputs[2])
    l.new(mix_sh.outputs["Shader"], out.inputs["Surface"])
    return mat


def make_chochin_paper_mat(name, is_lit=False):
    """Dedicated glowing washi lantern paper shader (camera + bounce rays always warm bright white)."""
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    mat["char_cel_25d"] = True
    n, l = mat.node_tree.nodes, mat.node_tree.links
    n.clear()
    out = n.new("ShaderNodeOutputMaterial")

    cam_col = (*hex_to_linear("#FFFDF4" if not is_lit else "#FFF4BE"), 1.0)
    em_col = (*hex_to_linear("#FFFDF4" if not is_lit else "#FFE082"), 1.0)
    cam_str = 1.25 if not is_lit else 2.2
    bnc_str = 1.05 if not is_lit else 1.8

    emit = n.new("ShaderNodeEmission")
    emit.inputs["Color"].default_value = cam_col
    emit.inputs["Strength"].default_value = cam_str

    pbsdf = n.new("ShaderNodeBsdfPrincipled")
    pbsdf.inputs["Base Color"].default_value = cam_col
    pbsdf.inputs["Roughness"].default_value = 0.85
    if "Specular IOR Level" in pbsdf.inputs:
        pbsdf.inputs["Specular IOR Level"].default_value = 0.1
    if "Emission Color" in pbsdf.inputs:
        pbsdf.inputs["Emission Color"].default_value = em_col
        pbsdf.inputs["Emission Strength"].default_value = bnc_str

    lp = n.new("ShaderNodeLightPath")
    mix_sh = n.new("ShaderNodeMixShader")
    l.new(lp.outputs["Is Camera Ray"], mix_sh.inputs["Fac"])
    l.new(pbsdf.outputs["BSDF"], mix_sh.inputs[1])
    l.new(emit.outputs["Emission"], mix_sh.inputs[2])
    l.new(mix_sh.outputs["Shader"], out.inputs["Surface"])
    return mat


def make_holdout_mat(name, backface_cull=False):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    n, l = mat.node_tree.nodes, mat.node_tree.links
    n.clear()
    l.new(n.new("ShaderNodeHoldout").outputs["Holdout"], n.new("ShaderNodeOutputMaterial").inputs["Surface"])
    mat.use_backface_culling = backface_cull
    if backface_cull and hasattr(mat, "use_backface_culling_shadow"):
        mat.use_backface_culling_shadow = True
    return mat


def make_crisp_cel_mat(
    name,
    hex_mid,
    hex_shadow=None,
    hex_highlight=None,
    shadow_cut=0.36,
    hi_cut=0.845,
    no_hi=True,
    light_angle=-32.0,
    isolated_2d=True,
):
    """Hard 2-tone CONSTANT cel-shader (camera-space normal dot product + optional highlight)."""
    if hex_shadow is None:
        hex_shadow = shift_hex(hex_mid, 0.68, 0.28)

    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    mat.roughness = 1.0
    mat.specular_intensity = 0.0
    mat["char_cel_25d"] = bool(isolated_2d)

    n, l = mat.node_tree.nodes, mat.node_tree.links
    n.clear()
    out = n.new("ShaderNodeOutputMaterial")

    ang_rad = math.radians(light_angle)
    lx, ly = -math.sin(ang_rad), 0.28
    ln = max(1e-6, math.hypot(lx, ly))
    lx, ly = lx / ln, ly / ln

    geo = n.new("ShaderNodeNewGeometry")
    vtrans = n.new("ShaderNodeVectorTransform")
    vtrans.vector_type = "NORMAL"
    vtrans.convert_from = "WORLD"
    vtrans.convert_to = "CAMERA"
    vnorm = n.new("ShaderNodeVectorMath")
    vnorm.operation = "NORMALIZE"
    dot_n = n.new("ShaderNodeVectorMath")
    dot_n.operation = "DOT_PRODUCT"
    dot_n.inputs[1].default_value = (lx, ly, 0.0)
    mr = n.new("ShaderNodeMapRange")
    mr.clamp = True
    mr.inputs["From Min"].default_value = -1.0
    mr.inputs["From Max"].default_value = 1.0

    ramp = n.new("ShaderNodeValToRGB")
    cr = ramp.color_ramp
    cr.interpolation = "CONSTANT"
    cut_pos = max(0.02, min(0.95, float(shadow_cut)))
    cr.elements[0].position = 0.0
    cr.elements[0].color = (*hex_to_linear(hex_shadow), 1.0)
    cr.elements[1].position = cut_pos
    cr.elements[1].color = (*hex_to_linear(hex_mid), 1.0)
    if not no_hi:
        hi_col = hex_highlight if hex_highlight else lift_hex(hex_mid, 0.14)
        e1 = cr.elements.new(max(cut_pos + 0.04, hi_cut))
        e1.color = (*hex_to_linear(hi_col), 1.0)

    l.new(geo.outputs["Normal"], vtrans.inputs["Vector"])
    l.new(vtrans.outputs["Vector"], vnorm.inputs[0])
    l.new(vnorm.outputs["Vector"], dot_n.inputs[0])
    l.new(dot_n.outputs["Value"], mr.inputs["Value"])
    l.new(mr.outputs["Result"], ramp.inputs["Fac"])

    emit = n.new("ShaderNodeEmission")
    emit.inputs["Strength"].default_value = 1.0
    l.new(ramp.outputs["Color"], emit.inputs["Color"])

    pbsdf = n.new("ShaderNodeBsdfPrincipled")
    pbsdf.inputs["Base Color"].default_value = (*hex_to_linear(hex_mid), 1.0)
    pbsdf.inputs["Roughness"].default_value = 1.0
    if "Specular IOR Level" in pbsdf.inputs:
        pbsdf.inputs["Specular IOR Level"].default_value = 0.0
    if "Metallic" in pbsdf.inputs:
        pbsdf.inputs["Metallic"].default_value = 0.0

    lp = n.new("ShaderNodeLightPath")
    mix_sh = n.new("ShaderNodeMixShader")
    l.new(lp.outputs["Is Camera Ray"], mix_sh.inputs["Fac"])
    l.new(pbsdf.outputs["BSDF"], mix_sh.inputs[1])
    l.new(emit.outputs["Emission"], mix_sh.inputs[2])
    l.new(mix_sh.outputs["Shader"], out.inputs["Surface"])
    return mat


def make_chochin_paper_mat(name, is_lit=False):
    """Dedicated glowing washi lantern paper shader (camera + bounce rays always warm bright white)."""
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    mat["char_cel_25d"] = True
    n, l = mat.node_tree.nodes, mat.node_tree.links
    n.clear()
    out = n.new("ShaderNodeOutputMaterial")

    cam_col = (*hex_to_linear("#FFFDF4" if not is_lit else "#FFF4BE"), 1.0)
    em_col = (*hex_to_linear("#FFFDF4" if not is_lit else "#FFE082"), 1.0)
    cam_str = 1.25 if not is_lit else 2.2
    bnc_str = 1.05 if not is_lit else 1.8

    emit = n.new("ShaderNodeEmission")
    emit.inputs["Color"].default_value = cam_col
    emit.inputs["Strength"].default_value = cam_str

    pbsdf = n.new("ShaderNodeBsdfPrincipled")
    pbsdf.inputs["Base Color"].default_value = cam_col
    pbsdf.inputs["Roughness"].default_value = 0.85
    if "Specular IOR Level" in pbsdf.inputs:
        pbsdf.inputs["Specular IOR Level"].default_value = 0.1
    if "Emission Color" in pbsdf.inputs:
        pbsdf.inputs["Emission Color"].default_value = em_col
        pbsdf.inputs["Emission Strength"].default_value = bnc_str

    lp = n.new("ShaderNodeLightPath")
    mix_sh = n.new("ShaderNodeMixShader")
    l.new(lp.outputs["Is Camera Ray"], mix_sh.inputs["Fac"])
    l.new(pbsdf.outputs["BSDF"], mix_sh.inputs[1])
    l.new(emit.outputs["Emission"], mix_sh.inputs[2])
    l.new(mix_sh.outputs["Shader"], out.inputs["Surface"])
    return mat


def make_detailed_hair_mat(name, base_hex, light_angle=-32.0):
    """Flat 2D hair shader with crisp base + cool shadow + contour rim highlight."""
    r, g, b = hex_to_rgb01(base_hex)
    lum = 0.2126 * r + 0.7152 * g + 0.0722 * b
    mid_hex = lift_hex(base_hex, 0.05) if lum < 0.04 else base_hex
    sh_hex = "#10141F" if lum < 0.04 else shift_hex(base_hex, 0.70, 0.20)
    rim_hex = lift_hex(mid_hex, 0.45 if lum < 0.12 else 0.35)

    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    mat.roughness = 1.0
    mat.specular_intensity = 0.0
    mat["char_cel_25d"] = True

    n, l = mat.node_tree.nodes, mat.node_tree.links
    n.clear()
    out = n.new("ShaderNodeOutputMaterial")
    emit = n.new("ShaderNodeEmission")
    emit.inputs["Strength"].default_value = 1.0

    ang_rad = math.radians(light_angle)
    lx, ly = -math.sin(ang_rad), 0.28
    ln = max(1e-6, math.hypot(lx, ly))
    lx, ly = lx / ln, ly / ln

    geo = n.new("ShaderNodeNewGeometry")
    vt = n.new("ShaderNodeVectorTransform")
    vt.vector_type, vt.convert_from, vt.convert_to = "NORMAL", "WORLD", "CAMERA"
    vnorm = n.new("ShaderNodeVectorMath"); vnorm.operation = "NORMALIZE"
    sep = n.new("ShaderNodeSeparateXYZ")
    dot = n.new("ShaderNodeVectorMath"); dot.operation = "DOT_PRODUCT"
    dot.inputs[1].default_value = (lx, ly, 0.0)
    face_dot = n.new("ShaderNodeVectorMath"); face_dot.operation = "DOT_PRODUCT"

    mr = n.new("ShaderNodeMapRange"); mr.clamp = True
    mr.inputs["From Min"].default_value = -1.0; mr.inputs["From Max"].default_value = 1.0

    base_ramp = n.new("ShaderNodeValToRGB"); cr = base_ramp.color_ramp; cr.interpolation = "CONSTANT"
    cr.elements[0].position, cr.elements[0].color = 0.0, (*hex_to_linear(sh_hex), 1.0)
    cr.elements[1].position, cr.elements[1].color = 0.22, (*hex_to_linear(mid_hex), 1.0)

    nz_ramp = n.new("ShaderNodeValToRGB"); rcr = nz_ramp.color_ramp; rcr.interpolation = "CONSTANT"
    rcr.elements[0].position, rcr.elements[0].color = 0.0, (0.0, 0.0, 0.0, 1.0)
    rcr.elements[1].position, rcr.elements[1].color = 0.14, (1.0, 1.0, 1.0, 1.0)
    rcr_end = rcr.elements.new(0.36); rcr_end.color = (0.0, 0.0, 0.0, 1.0)

    side_ok = n.new("ShaderNodeMath"); side_ok.operation = "GREATER_THAN"; side_ok.inputs[1].default_value = 0.72
    ny_ok = n.new("ShaderNodeMath"); ny_ok.operation = "GREATER_THAN"; ny_ok.inputs[1].default_value = 0.12
    m1 = n.new("ShaderNodeMath"); m1.operation = "MULTIPLY"
    m2 = n.new("ShaderNodeMath"); m2.operation = "MULTIPLY"

    mix = n.new("ShaderNodeMix"); mix.data_type = "RGBA"; mix.clamp_factor = True
    rgba_in = [s for s in mix.inputs if s.type == "RGBA"]
    rgba_in[1].default_value = (*hex_to_linear(rim_hex), 1.0)
    rgba_out = [s for s in mix.outputs if s.type == "RGBA"][0]

    l.new(geo.outputs["Normal"], vt.inputs["Vector"])
    l.new(vt.outputs["Vector"], vnorm.inputs[0])
    l.new(vnorm.outputs["Vector"], sep.inputs["Vector"])
    l.new(vnorm.outputs["Vector"], dot.inputs[0])
    l.new(geo.outputs["Normal"], face_dot.inputs[0])
    l.new(geo.outputs["Incoming"], face_dot.inputs[1])
    l.new(dot.outputs["Value"], mr.inputs["Value"])
    l.new(mr.outputs["Result"], base_ramp.inputs["Fac"])
    l.new(dot.outputs["Value"], side_ok.inputs[0])
    l.new(face_dot.outputs["Value"], nz_ramp.inputs["Fac"])
    l.new(sep.outputs["Y"], ny_ok.inputs[0])
    l.new(nz_ramp.outputs["Color"], m1.inputs[0])
    l.new(side_ok.outputs["Value"], m1.inputs[1])
    l.new(m1.outputs["Value"], m2.inputs[0])
    l.new(ny_ok.outputs["Value"], m2.inputs[1])
    l.new(m2.outputs["Value"], mix.inputs[0])
    l.new(base_ramp.outputs["Color"], rgba_in[0])
    l.new(rgba_out, emit.inputs["Color"])

    pbsdf = n.new("ShaderNodeBsdfPrincipled")
    pbsdf.inputs["Base Color"].default_value = (*hex_to_linear(mid_hex), 1.0)
    pbsdf.inputs["Roughness"].default_value = 1.0
    if "Specular IOR Level" in pbsdf.inputs:
        pbsdf.inputs["Specular IOR Level"].default_value = 0.0

    lp = n.new("ShaderNodeLightPath")
    mix_sh = n.new("ShaderNodeMixShader")
    l.new(lp.outputs["Is Camera Ray"], mix_sh.inputs["Fac"])
    l.new(pbsdf.outputs["BSDF"], mix_sh.inputs[1])
    l.new(emit.outputs["Emission"], mix_sh.inputs[2])
    l.new(mix_sh.outputs["Shader"], out.inputs["Surface"])
    return mat


def make_chochin_paper_mat(name, is_lit=False):
    """Dedicated glowing washi lantern paper shader (camera + bounce rays always warm bright white)."""
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    mat["char_cel_25d"] = True
    n, l = mat.node_tree.nodes, mat.node_tree.links
    n.clear()
    out = n.new("ShaderNodeOutputMaterial")

    cam_col = (*hex_to_linear("#FFFDF4" if not is_lit else "#FFF4BE"), 1.0)
    em_col = (*hex_to_linear("#FFFDF4" if not is_lit else "#FFE082"), 1.0)
    cam_str = 1.25 if not is_lit else 2.2
    bnc_str = 1.05 if not is_lit else 1.8

    emit = n.new("ShaderNodeEmission")
    emit.inputs["Color"].default_value = cam_col
    emit.inputs["Strength"].default_value = cam_str

    pbsdf = n.new("ShaderNodeBsdfPrincipled")
    pbsdf.inputs["Base Color"].default_value = cam_col
    pbsdf.inputs["Roughness"].default_value = 0.85
    if "Specular IOR Level" in pbsdf.inputs:
        pbsdf.inputs["Specular IOR Level"].default_value = 0.1
    if "Emission Color" in pbsdf.inputs:
        pbsdf.inputs["Emission Color"].default_value = em_col
        pbsdf.inputs["Emission Strength"].default_value = bnc_str

    lp = n.new("ShaderNodeLightPath")
    mix_sh = n.new("ShaderNodeMixShader")
    l.new(lp.outputs["Is Camera Ray"], mix_sh.inputs["Fac"])
    l.new(pbsdf.outputs["BSDF"], mix_sh.inputs[1])
    l.new(emit.outputs["Emission"], mix_sh.inputs[2])
    l.new(mix_sh.outputs["Shader"], out.inputs["Surface"])
    return mat


# ====================================================================
# 3. COLLECTIONS & MESH HELPERS
# ====================================================================
COL_NAMES = [
    "Col_Rig_And_Lights",
    "Col_Body_And_Floor",
    "Col_Torso_Outline",
    "Col_Torso_Holdout",
    "Col_Torso_Outline_Holdout",
    "Col_Back_Props",
    "Col_Limbs_And_Props",
    "Col_Head",
    "GP_Outline_Targets",
]


def ensure_collections(scene=None):
    scene = scene or bpy.context.scene
    cols = {}
    for name in COL_NAMES:
        col = bpy.data.collections.get(name)
        if not col:
            col = bpy.data.collections.new(name)
            scene.collection.children.link(col)
        elif col.name not in scene.collection.children:
            scene.collection.children.link(col)
        cols[name] = col
    return cols


def move_to_col(obj, target_col):
    for c in list(obj.users_collection):
        c.objects.unlink(obj)
    target_col.objects.link(obj)
    return obj


def set_smooth(obj):
    if obj.type == "MESH":
        obj.data.polygons.foreach_set("use_smooth", [True] * len(obj.data.polygons))


def convert_curve_to_mesh(curve_obj):
    bpy.context.view_layer.objects.active = curve_obj
    bpy.ops.object.select_all(action="DESELECT")
    curve_obj.select_set(True)
    bpy.ops.object.convert(target="MESH")
    mesh_obj = bpy.context.active_object
    set_smooth(mesh_obj)
    return mesh_obj


def apply_modifier_safe(obj, mod_name):
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.ops.object.modifier_apply(modifier=mod_name)


# ====================================================================
# 4. ANATOMY MATH (PEAR TORSO + BEAN HEAD) & POSE DEFINITIONS
# ====================================================================
def deform_head_point(ux, uy, uz, sp, extra_r=0.0):
    r_xy = math.hypot(ux, uy)
    a = math.atan2(ux, -uy)
    uz_pos, uz_neg = max(0.0, uz), max(0.0, -uz)
    cf = sp["cheek"] * math.exp(-(((uz - sp["cz"]) / sp["cw"]) ** 2))
    ft = sp["top"] * (uz_pos ** 1.25)
    jm = sp["jaw"] * math.exp(-(((uz + 0.46) / 0.34) ** 2)) + sp["chin"] * (uz_neg ** 1.35)
    sq = sp["sq"] * (min(1.0, abs(ux) * abs(uz) * 2.2) ** 1.4) * math.exp(-(((uz + 0.34) / 0.55) ** 2))
    hm = max(0.55, 1.0 + cf + ft + jm + sq)
    cp = math.exp(-((r_xy / 0.60) ** 2))
    vm = 1.0 + sp["cflat"] * (uz_neg ** 2.2) + sp["cpt"] * (uz_neg ** 1.8) * cp
    wb = sp["wb"] * (0.018 * math.sin(2 * a + 0.65) + 0.012 * math.cos(3 * a - 0.45)) * (r_xy ** 1.4)
    rx_eff = HEAD_RX * sp["rx"]
    ry_eff = HEAD_RY * sp["ry"]
    rz_eff = HEAD_RZ * sp["rz"]
    return (
        ux * (rx_eff * hm * (1 + wb) + extra_r),
        uy * (ry_eff * hm * (1 + wb) + extra_r),
        Z_HEAD + uz * (rz_eff * vm + extra_r),
    )


def head_front_y(x, z, sp, offset=0.004):
    rx_eff = HEAD_RX * sp["rx"]
    rz_eff = HEAD_RZ * sp["rz"]
    ux = max(-0.92, min(0.92, x / rx_eff))
    uz = max(-0.92, min(0.92, (z - Z_HEAD) / rz_eff))
    for _ in range(14):
        sq = ux * ux + uz * uz
        if sq > 0.96:
            s = math.sqrt(0.96 / sq)
            ux *= s
            uz *= s
        uy = -math.sqrt(max(0.01, 1.0 - ux * ux - uz * uz))
        px, _, pz = deform_head_point(ux, uy, uz, sp, 0.0)
        ux += (x - px) / rx_eff * 0.55
        uz += (z - pz) / rz_eff * 0.55
    uy = -math.sqrt(max(0.01, 1.0 - min(0.96, ux * ux + uz * uz)))
    return deform_head_point(ux, uy, uz, sp, offset)[1]


def torso_radii_at_z(z, body_w=0.82):
    """Pear-shaped torso (roundBottom: true, bodyW: 0.82): narrower shoulders, fuller rounded lower."""
    sz = max(-0.996, min(0.996, (z - Z_TORSO) / TORSO_HZ))
    p = 3.1 if sz > 0.0 else 2.85
    rp = (max(0.0, 1.0 - abs(sz) ** p)) ** (1.0 / p)
    t = 1.0 - 0.16 * sz + 0.08 * (max(0.0, -sz) ** 1.4)
    return TORSO_RX * body_w * rp * t, TORSO_RY * body_w * rp * t


def torso_front_y(x, z, offset=0.004, body_w=0.82):
    rx, ry = torso_radii_at_z(z, body_w)
    nx = max(-0.985, min(0.985, x / max(0.01, rx)))
    return -ry * math.sqrt(max(0.01, 1.0 - nx * nx)) - offset


def build_capsule_bmesh(r_delta=0.0, z_delta=0.0, n_u=68, n_v=44, max_z=None, body_w=0.82):
    bm = bmesh.new()
    rings, hz = [], TORSO_HZ + z_delta
    for j in range(1, n_v):
        sz = math.sin(-math.pi * 0.5 + (j / n_v) * math.pi)
        z = Z_TORSO + hz * sz
        if max_z is not None and z >= max_z:
            break
        rx, ry = torso_radii_at_z(Z_TORSO + TORSO_HZ * sz, body_w)
        rings.append([
            bm.verts.new((
                max(0.004, rx + r_delta) * math.cos(i / n_u * 2 * math.pi),
                max(0.004, ry + r_delta) * math.sin(i / n_u * 2 * math.pi),
                z,
            ))
            for i in range(n_u)
        ])
    if max_z is not None:
        rx, ry = torso_radii_at_z(max_z, body_w)
        rings.append([
            bm.verts.new((
                max(0.004, rx + r_delta) * math.cos(i / n_u * 2 * math.pi),
                max(0.004, ry + r_delta) * math.sin(i / n_u * 2 * math.pi),
                max_z,
            ))
            for i in range(n_u)
        ])
    top_z = min(Z_TORSO + hz, max_z) if max_z is not None else Z_TORSO + hz
    bot_v, top_v = bm.verts.new((0, 0, Z_TORSO - hz)), bm.verts.new((0, 0, top_z))
    for i in range(n_u):
        inext = (i + 1) % n_u
        bm.faces.new((bot_v, rings[0][inext], rings[0][i]))
        bm.faces.new((rings[-1][i], rings[-1][inext], top_v))
    for j in range(len(rings) - 1):
        for i in range(n_u):
            inext = (i + 1) % n_u
            bm.faces.new((rings[j][i], rings[j][inext], rings[j + 1][inext], rings[j + 1][i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return bm


def get_pose_data(pose, handprop="none", body_w=0.82):
    sx = 0.165 * (body_w / 0.82)
    shL = (-sx, 0.004, 1.020)
    shR = (sx, 0.004, 1.020)

    if pose == "lantern_cradle":
        # Two-handed cradle well forward of maekake apron (y=-0.325)
        return dict(
            shoulderL=shL, elbowL=(-0.255, -0.105, 0.820), handL=(-0.118, -0.325, 0.835), closedL=True,
            shoulderR=shR, elbowR=( 0.255, -0.105, 0.825), handR=( 0.118, -0.325, 0.845), closedR=True,
            dirR=(0.0, -0.92, 0.38),
        )
    if pose == "lantern_offer":
        # Climax SH11 raised glowing lantern forward of chest
        return dict(
            shoulderL=shL, elbowL=(-0.265, -0.120, 0.855), handL=(-0.118, -0.345, 0.885), closedL=True,
            shoulderR=shR, elbowR=( 0.265, -0.120, 0.860), handR=( 0.118, -0.345, 0.895), closedR=True,
            dirR=(0.0, -0.92, 0.38),
        )
    if pose == "spirit_bow":
        # Spirit leader holding bamboo kitsunebi lantern pole forward-right, left hand tucked
        return dict(
            shoulderL=shL, elbowL=(-0.245, -0.025, 0.820), handL=(-0.120, -0.165, 0.790), closedL=True,
            shoulderR=shR, elbowR=( 0.275, -0.065, 0.845), handR=( 0.225, -0.235, 0.885), closedR=False,
            dirR=(0.0, -0.55, 0.83),
        )
    if pose == "spirit_glide":
        # Spirit attendant gliding smoothly with floating kitsunebi orb
        return dict(
            shoulderL=shL, elbowL=(-0.275, 0.025, 0.815), handL=(-0.285, -0.065, 0.720), closedL=False,
            shoulderR=shR, elbowR=( 0.275, -0.085, 0.855), handR=( 0.230, -0.230, 0.905), closedR=False,
            dirR=(0.0, -0.75, 0.66),
        )
    if pose == "umbrella_hold":
        # Commuter holding vinyl umbrella upright in right hand, briefcase in left
        return dict(
            shoulderL=shL, elbowL=(-0.245, 0.005, 0.785), handL=(-0.235, -0.025, 0.605), closedL=False,
            shoulderR=shR, elbowR=( 0.265, -0.085, 0.845), handR=( 0.235, -0.225, 0.915), closedR=False,
            dirR=(0.02, -0.20, 0.98),
        )
    if pose == "hold_item":
        return dict(
            shoulderL=shL, elbowL=(-0.245, 0.002, 0.785), handL=(-0.230, -0.035, 0.615), closedL=False,
            shoulderR=shR, elbowR=( 0.265, -0.075, 0.815), handR=( 0.230, -0.205, 0.845), closedR=False,
            dirR=(0.05, -0.70, 0.71),
        )
    if pose == "sprint_dash":
        return dict(
            shoulderL=shL, elbowL=(-0.285, 0.055, 0.865), handL=(-0.235, -0.105, 0.835), closedL=False,
            shoulderR=shR, elbowR=( 0.285, 0.055, 0.865), handR=( 0.235, -0.105, 0.835), closedR=False,
            dirR=(0.08, -0.82, 0.56),
        )
    # Default relaxed
    return dict(
        shoulderL=shL, elbowL=(-0.255, 0.010, 0.790), handL=(-0.235, -0.025, 0.610), closedL=False,
        shoulderR=shR, elbowR=( 0.255, 0.010, 0.790), handR=( 0.235, -0.025, 0.610), closedR=False,
        dirR=(0.15, -0.80, 0.58),
    )


def _lerp3(a, b, t):
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t)


# ====================================================================
# 5. BUILDER KARAKTER REUSABLE (`build_character`)
# ====================================================================
def build_character(preset_key, override=None, location=(0.0, 0.0, 0.0), rot_z=0.0, name_prefix=None, collections=None, single_layer_3d=False):
    """
    Membangun 1 karakter 2.5D Omagatoki lengkap di scene Blender aktif pada posisi asal,
    lalu menerapkan scale, rotation_euler, dan location pada `Character_25D_Root`.
    """
    if preset_key not in CHARACTER_PRESETS:
        raise ValueError(f"Unknown preset_key '{preset_key}'. Valid: {list(CHARACTER_PRESETS)}")

    cfg = dict(CHARACTER_PRESETS[preset_key])
    if override:
        cfg.update(override)

    pfx = name_prefix if name_prefix is not None else f"{preset_key}_"
    if isinstance(collections, bpy.types.Collection):
        cols = {k: collections for k in COL_NAMES}
    else:
        cols = collections or ensure_collections()

    col_rig = cols["Col_Rig_And_Lights"]
    col_body = cols["Col_Body_And_Floor"]
    col_torso_outline = cols["Col_Torso_Outline"]
    col_torso_holdout = cols["Col_Torso_Holdout"]
    col_torso_outline_hold = cols["Col_Torso_Outline_Holdout"]
    col_back = cols["Col_Back_Props"]
    col_limbs = cols["Col_Limbs_And_Props"]
    col_head = cols["Col_Head"]

    body_w = float(cfg.get("bodyWidth", 0.82))
    h_scale = float(cfg.get("heightCm", 174.0)) / 170.0
    outline_scale = float(cfg.get("outlineScale", 1.0))
    light_angle = float(cfg.get("lightAngle", -32.0))
    sp = HEAD_SHAPES.get(cfg.get("headShape", "bean"), HEAD_SHAPES["bean"])
    rx_eff = HEAD_RX * sp["rx"]
    ry_eff = HEAD_RY * sp["ry"]
    rz_eff = HEAD_RZ * sp["rz"]

    root = bpy.data.objects.new(f"Char_{pfx}Root", None)
    root["Character_25D_Root"] = True
    root["preset_key"] = preset_key
    root["height_cm"] = float(cfg.get("heightCm", 174.0))
    root["body_width"] = body_w
    col_rig.objects.link(root)

    created_objs = []

    def _reg_obj(obj):
        if obj not in created_objs:
            created_objs.append(obj)
        return obj

    def make_pivot(name, loc, parent_obj=None):
        p = bpy.data.objects.new(pfx + name, None)
        p.location = loc
        if parent_obj is not None:
            p.parent = parent_obj
            bpy.context.view_layer.update()
            if parent_obj is not root:
                p.matrix_parent_inverse = parent_obj.matrix_world.inverted()
        col_rig.objects.link(p)
        _reg_obj(p)
        return p

    # Build Armature early at unit scale (h_scale is baked cleanly at the end so arm_obj.scale == (1,1,1))
    arm_data = bpy.data.armatures.new(f"Arm_{pfx}Rig_D")
    arm_data.display_type = "BBONE"
    arm_obj = bpy.data.objects.new(f"Arm_{pfx}Rig", arm_data)
    arm_obj["Armature_25D_Rig"] = True
    arm_obj.parent = root
    col_rig.objects.link(arm_obj)

    piv_torso = make_pivot("Torso_Pivot", (0.0, 0.0, 0.58), root)
    piv_head = make_pivot("Head_Pivot", (0.0, 0.0, 1.12), None)

    # Shared & per-character materials (read outline RGBA directly from Mat_Ink_Espresso so limbs match 100%)
    mat_outline = bpy.data.materials.get("Mat_Ink_Espresso") or make_flat_mat("Mat_Ink_Espresso", PALETTE["INK_ESPRESSO"], backface_cull=True)
    outline_rgba = get_mat_emission_rgba(mat_outline)
    mat_ink = bpy.data.materials.get("Mat_Ink_Features") or make_flat_mat_rgba("Mat_Ink_Features", outline_rgba)
    mat_seam_dark = bpy.data.materials.get("Mat_Seam_Espresso") or make_flat_mat("Mat_Seam_Espresso", "#38211C")
    mat_holdout = bpy.data.materials.get("Mat_Torso_Holdout") or make_holdout_mat("Mat_Torso_Holdout")
    mat_holdout_cull = bpy.data.materials.get("Mat_Torso_Outline_Holdout") or make_holdout_mat("Mat_Torso_Outline_Holdout", backface_cull=True)
    mat_white_flat = bpy.data.materials.get("Mat_White_Pure") or make_flat_mat("Mat_White_Pure", PALETTE["WHITE_FLAT"])
    mat_stick_synced = bpy.data.materials.get("Mat_StickLimb_Synced") or make_flat_mat_rgba("Mat_StickLimb_Synced", outline_rgba)
    mat_arm_noodle = mat_stick_synced
    mat_leg_noodle = mat_stick_synced

    # Pure flat white #FFFFFF Masking Effect head (no gray chin dirt, no nose, no blush)
    mat_head = make_masking_head_mat(pfx + "Mat_Head", cfg.get("skinColor", "#FFFFFF"))
    mat_mitten = make_masking_head_mat(pfx + "Mat_Mitten", "#FFFFFF")
    mat_hair = make_detailed_hair_mat(pfx + "Mat_Hair", cfg["hairColor"], light_angle=light_angle)
    mat_hair_ink = make_flat_mat(pfx + "Mat_Hair_Ink", PALETTE["INK_ESPRESSO"])

    mat_primary = make_crisp_cel_mat(pfx + "Mat_Primary", cfg["primaryColor"], hex_shadow=shift_hex(cfg["primaryColor"], 0.68, 0.25), light_angle=light_angle)
    mat_primary_matte = make_crisp_cel_mat(pfx + "Mat_Primary_Matte", cfg["primaryColor"], hex_shadow=shift_hex(cfg["primaryColor"], 0.72, 0.22), light_angle=light_angle)
    mat_boro = make_crisp_cel_mat(pfx + "Mat_Boro", PALETTE["AI_IRO_BORO"], hex_shadow=shift_hex(PALETTE["AI_IRO_BORO"], 0.70, 0.20), light_angle=light_angle)
    mat_secondary = make_crisp_cel_mat(pfx + "Mat_Secondary", cfg["secondaryColor"], hex_shadow=shift_hex(cfg["secondaryColor"], 0.64, 0.28), light_angle=light_angle)
    mat_accent = make_crisp_cel_mat(pfx + "Mat_Accent", cfg["accentColor"], hex_shadow=shift_hex(cfg["accentColor"], 0.68, 0.20), hex_highlight=lift_hex(cfg["accentColor"], 0.25), no_hi=False, light_angle=light_angle)
    mat_shu = make_crisp_cel_mat(pfx + "Mat_ShuIro", PALETTE["SHU_IRO"], hex_shadow="#A82008", hex_highlight="#FF6A3D", no_hi=False, light_angle=light_angle)
    mat_shironeri = make_crisp_cel_mat(pfx + "Mat_Shironeri", PALETTE["SHIRONERI"], hex_shadow="#D6D3C9", light_angle=light_angle)
    mat_sumi = make_crisp_cel_mat(pfx + "Mat_Sumi", PALETTE["SUMI_IRO"], hex_shadow="#161311", light_angle=light_angle)
    mat_kachi = make_crisp_cel_mat(pfx + "Mat_Kachi", PALETTE["KACHI_IRO"], hex_shadow="#0E1018", light_angle=light_angle)
    mat_bamboo = make_crisp_cel_mat(pfx + "Mat_Bamboo", PALETTE["KITSUNE_IRO"], hex_shadow="#613618", hex_highlight="#C4834D", no_hi=False, light_angle=light_angle)
    mat_brass = make_crisp_cel_mat(pfx + "Mat_Brass", "#C9A227", hex_shadow="#8C6B14", hex_highlight="#F8DF7A", no_hi=False, light_angle=light_angle)
    mat_gold_spirit = make_crisp_cel_mat(pfx + "Mat_Yamabuki", PALETTE["YAMABUKI_IRO"], hex_shadow="#B86E00", hex_highlight="#FFD266", no_hi=False, light_angle=light_angle)
    mat_kitsunebi = make_glow_lantern_mat(pfx + "Mat_Kitsunebi", PALETTE["YAMABUKI_IRO"], PALETTE["WASHI_LIT"], strength=2.4)
    mat_washi_lit = make_glow_lantern_mat(pfx + "Mat_WashiLit", "#FFB830", "#FFF2B2", strength=2.0)
    mat_vinyl_kasa = make_crisp_cel_mat(pfx + "Mat_VinylKasa", "#CBD8E6", hex_shadow="#8FA3BA", hex_highlight="#F0F7FF", no_hi=False, light_angle=light_angle)
    mat_mustache = make_crisp_cel_mat(pfx + "Mat_Mustache", "#B8B5AE", hex_shadow="#88857E", light_angle=light_angle)

    torso_skin_objs = []

    def link_part(obj, target_col, parent_obj=None, local_to_parent=False):
        _reg_obj(obj)
        if parent_obj is not None:
            par = parent_obj
        elif target_col in (col_body, col_back, col_torso_outline, col_torso_holdout, col_torso_outline_hold):
            par = piv_torso
        else:
            par = root
        obj.parent = par
        if par is not root and not local_to_parent:
            bpy.context.view_layer.update()
            obj.matrix_parent_inverse = par.matrix_world.inverted()
        if par is piv_torso:
            torso_skin_objs.append(obj)
        return move_to_col(obj, target_col)

    def add_dynamic_outline(obj, max_thickness=0.025, min_factor=0.72, weight_fn=None, locked=False):
        scale = 1.0 if locked else outline_scale
        if scale <= 0.05:
            return None
        if len(obj.data.materials) == 0:
            obj.data.materials.append(mat_white_flat)
        obj.data.materials.append(mat_outline)
        vg = obj.vertex_groups.get("InkWeight") or obj.vertex_groups.new(name="InkWeight")
        for v in obj.data.vertices:
            w = max(0.0, min(1.0, float(weight_fn(v.co) if weight_fn else 1.0)))
            vg.add([v.index], w, "REPLACE")
        mod = obj.modifiers.new("Dynamic_Ink_Outline", "SOLIDIFY")
        mod.thickness = max_thickness * scale
        mod.offset = 1.0
        mod.use_flip_normals = True
        mod.use_even_offset = False
        mod.use_quality_normals = True
        mod.use_rim = False
        mod.material_offset = 1
        mod.vertex_group = "InkWeight"
        mod.thickness_vertex_group = min_factor
        return mod

    def make_curve_obj(name, pts_r, base_radius, mat, target_col, closed=False, outline=None, post_scale=None, parent_obj=None, sharp=False, local_to_parent=False, force_mesh=False):
        c = bpy.data.curves.new(pfx + name + "_C", type="CURVE")
        c.dimensions = "3D"
        c.bevel_depth = base_radius
        c.bevel_resolution = 6
        c.use_fill_caps = not closed
        s = c.splines.new("NURBS")
        s.points.add(len(pts_r) - 1)
        for i, (x, y, z, rm) in enumerate(pts_r):
            s.points[i].co = (x, y, z, 1.0)
            s.points[i].radius = rm
        s.use_cyclic_u = closed
        s.use_endpoint_u = not closed
        s.order_u = 2 if sharp else min(3 if len(pts_r) < 4 else 4, len(pts_r))
        obj = bpy.data.objects.new(pfx + name, c)
        bpy.context.collection.objects.link(obj)
        obj.data.materials.append(mat)
        if outline or post_scale or force_mesh or (parent_obj is piv_torso):
            obj = convert_curve_to_mesh(obj)
            if post_scale:
                obj.data.transform(Matrix.Diagonal((*post_scale, 1.0)))
            if outline:
                add_dynamic_outline(obj, max_thickness=outline[0], min_factor=outline[1])
        return link_part(obj, target_col, parent_obj, local_to_parent=local_to_parent)

    def add_prim(kind, name, mat, target_col, loc=(0, 0, 0), rot=(0, 0, 0), scale=(1, 1, 1), outline=None, parent_obj=None, local_to_parent=False, **kw):
        if kind == "sphere":
            bpy.ops.mesh.primitive_uv_sphere_add(segments=kw.get("seg", 20), ring_count=kw.get("rings", 14), radius=kw.get("r", 1.0), location=loc, rotation=rot)
        elif kind == "cyl":
            bpy.ops.mesh.primitive_cylinder_add(vertices=kw.get("seg", 20), radius=kw.get("r", 1.0), depth=kw.get("d", 1.0), location=loc, rotation=rot)
        elif kind == "cone":
            bpy.ops.mesh.primitive_cone_add(vertices=kw.get("seg", 20), radius1=kw.get("r1", 1.0), radius2=kw.get("r2", 0.0), depth=kw.get("d", 1.0), location=loc, rotation=rot)
        elif kind == "torus":
            bpy.ops.mesh.primitive_torus_add(major_radius=kw.get("maj", 1.0), minor_radius=kw.get("min", 0.1), location=loc, rotation=rot)
        elif kind == "box":
            bpy.ops.mesh.primitive_cube_add(size=1.0, location=loc, rotation=rot)
        obj = bpy.context.active_object
        obj.name = pfx + name
        obj.scale = scale
        bpy.ops.object.transform_apply(scale=True)
        obj.data.materials.append(mat)
        if kind != "box":
            set_smooth(obj)
        if outline:
            add_dynamic_outline(obj, max_thickness=outline[0], min_factor=outline[1])
        return link_part(obj, target_col, parent_obj, local_to_parent=local_to_parent)

    # ----------------------------------------------------------------
    # 5A. KEPALA MASKING EFFECT (#FFFFFF DATAR + OUTLINE #2A1612)
    # ----------------------------------------------------------------
    bm = bmesh.new()
    NU, NV, rings = 72, 46, []
    for j in range(1, NV):
        phi = -math.pi * 0.5 + (j / NV) * math.pi
        cp, uz = math.cos(phi), math.sin(phi)
        rings.append([bm.verts.new(deform_head_point(cp * math.sin(i / NU * 2 * math.pi - math.pi), -cp * math.cos(i / NU * 2 * math.pi - math.pi), uz, sp)) for i in range(NU)])
    bv, tv = bm.verts.new(deform_head_point(0, 0, -1, sp)), bm.verts.new(deform_head_point(0, 0, 1, sp))
    for i in range(NU):
        inext = (i + 1) % NU
        bm.faces.new((bv, rings[0][inext], rings[0][i]))
        bm.faces.new((rings[-1][i], rings[-1][inext], tv))
    for j in range(len(rings) - 1):
        for i in range(NU):
            inext = (i + 1) % NU
            bm.faces.new((rings[j][i], rings[j][inext], rings[j + 1][inext], rings[j + 1][i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    m_head = bpy.data.meshes.new(pfx + "Head_M")
    bm.to_mesh(m_head); bm.free()
    o_head = bpy.data.objects.new(pfx + "NG_Head", m_head)
    bpy.context.collection.objects.link(o_head)
    o_head.data.materials.append(mat_head)
    set_smooth(o_head)
    add_dynamic_outline(o_head, HEAD_OUTLINE_THICKNESS, HEAD_OUTLINE_MIN_FACTOR, lambda co: compute_head_ink_weight(co, sp, cfg["hair"]), locked=True)
    link_part(o_head, col_head, piv_head)

    # ----------------------------------------------------------------
    # 5B. RAMBUT BERVOLUME (WOLF-CUT DAMP, SPIRIT SWEPT, ELDER, NPC)
    # ----------------------------------------------------------------
    def base_hairline(a):
        fm = math.exp(-((a / 1.08) ** 4))
        bg = 0.055 * math.cos(7.6 * a + 0.35) - 0.020 * math.sin(4.2 * a - 0.30)
        s2b = 0.5 * (1 - math.cos(a))
        return 0.04 - 0.38 * (s2b ** 1.05) - 0.04 * (s2b ** 3) - 0.09 * math.exp(-(((abs(a) - 1.26) / 0.24) ** 2)) + fm * (0.46 + bg)

    def build_hair_dome(hl_fn, extra_fn=None, mat_override=None, add_line=True, extra_base=0.012):
        bm_h, H_NU, H_NV, h_rings = bmesh.new(), 112, 26, []
        for off_phi, ex_r in [(0.020, -0.012), (-0.006, 0.003)]:
            h_rings.append([
                bm_h.verts.new(
                    deform_head_point(
                        math.cos(hl_fn(i / H_NU * 2 * math.pi - math.pi) + off_phi) * math.sin(i / H_NU * 2 * math.pi - math.pi),
                        -math.cos(hl_fn(i / H_NU * 2 * math.pi - math.pi) + off_phi) * math.cos(i / H_NU * 2 * math.pi - math.pi),
                        math.sin(hl_fn(i / H_NU * 2 * math.pi - math.pi) + off_phi),
                        sp,
                        ex_r,
                    )
                )
                for i in range(H_NU)
            ])
        for j in range(H_NV):
            v = j / (H_NV - 1)
            ring = []
            for i in range(H_NU):
                a = i / H_NU * 2 * math.pi - math.pi
                pb = hl_fn(a)
                phi = pb + v * (math.pi * 0.494 - pb)
                ux, uy, uz = math.cos(phi) * math.sin(a), -math.cos(phi) * math.cos(a), math.sin(phi)
                lk = (0.0024 * math.sin(8 * a + 0.6) + 0.0012 * math.cos(13 * a - 0.4)) * (math.sin(v * math.pi) ** 2.2)
                x, y, z = deform_head_point(ux, uy, uz, sp, extra_base + 0.010 * (v ** 1.1) + lk)
                if extra_fn:
                    dx, dy, dz = extra_fn(ux, uy, uz, a, v)
                    x += dx; y += dy; z += dz
                ring.append(bm_h.verts.new((x, y, z)))
            h_rings.append(ring)
        if extra_fn:
            pts_top = [extra_fn(0.0, 0.0, 1.0, a_t, 1.0) for a_t in (0.0, math.pi * 0.5, math.pi, math.pi * 1.5)]
            ex_top = tuple(sum(p[k] for p in pts_top) / 4.0 for k in range(3))
        else:
            ex_top = (0.0, 0.0, 0.0)
        htv_base = deform_head_point(0.0, 0.0, 1.0, sp, extra_base + 0.010)
        htv = bm_h.verts.new((htv_base[0] + ex_top[0], htv_base[1] + ex_top[1], htv_base[2] + ex_top[2]))
        tr = H_NV + 2
        for j in range(tr - 1):
            for i in range(H_NU):
                inext = (i + 1) % H_NU
                bm_h.faces.new((h_rings[j][i], h_rings[j][inext], h_rings[j + 1][inext], h_rings[j + 1][i]))
        for i in range(H_NU):
            bm_h.faces.new((h_rings[-1][i], h_rings[-1][(i + 1) % H_NU], htv))
        bmesh.ops.recalc_face_normals(bm_h, faces=bm_h.faces)
        mh = bpy.data.meshes.new(pfx + "Hair_M")
        bm_h.to_mesh(mh); bm_h.free()
        oh = bpy.data.objects.new(pfx + "NG_Hair", mh)
        bpy.context.collection.objects.link(oh)
        oh.data.materials.append(mat_override or mat_hair)
        set_smooth(oh)
        oh.data.materials.append(mat_outline)
        vg = oh.vertex_groups.new(name="InkWeight")
        apex_idx = H_NU * (2 + H_NV)
        for v in oh.data.vertices:
            if v.index < H_NU * 2:
                w = 0.0
            elif v.index == apex_idx:
                w = 0.44
            else:
                ring_idx = v.index // H_NU
                w = compute_hair_ink_weight(v.co, ring_idx, rz_eff)
            vg.add([v.index], w, "REPLACE")
        md = oh.modifiers.new("Dynamic_Ink_Outline", "SOLIDIFY")
        md.thickness, md.offset, md.use_flip_normals, md.material_offset = HAIR_OUTLINE_THICKNESS, 1.0, True, 1
        md.use_even_offset, md.use_quality_normals, md.use_rim = False, True, False
        md.vertex_group, md.thickness_vertex_group = "InkWeight", HAIR_OUTLINE_MIN_FACTOR
        link_part(oh, col_head, piv_head)
        if add_line:
            hl_pts = []
            for i in range(96):
                a = i / 96 * 2 * math.pi - math.pi
                phi = hl_fn(a)
                px, py, pz = deform_head_point(math.cos(phi) * math.sin(a), -math.cos(phi) * math.cos(a), math.sin(phi), sp, 0.007)
                hl_pts.append((px, py, pz, 0.85))
            make_curve_obj("NG_Hairline_Ink", hl_pts, 0.0044, mat_hair_ink, col_head, closed=True, parent_obj=piv_head)

    hs = cfg["hair"]
    if hs == "wolf_cut_damp":
        # Renji: damp short wolf-cut with swept crown, nape wisps & high brow strands clear of eyes
        def wolf_ext(ux, uy, uz, a, v):
            cw = max(0.0, uz) ** 1.35
            nape = max(0.0, uy - 0.35) * max(0.0, 0.45 - uz)
            crest = math.exp(-(((ux + 0.08) ** 2) / 0.16 + ((uy + 0.12) ** 2) / 0.18))
            return (0.010 * cw * crest, 0.032 * nape, 0.022 * cw * crest)
        build_hair_dome(lambda a: base_hairline(a) - 0.05 * math.exp(-((a / 0.90) ** 2)) + 0.03 * math.sin(5 * a), wolf_ext, extra_base=0.013)
        # Damp forehead wisps hugging the hair dome cleanly (never protruding as stubs in profile)
        for idx, (a0, a1, z0, z1) in enumerate([(-0.44, -0.52, 0.56, 0.42), (-0.10, -0.18, 0.60, 0.45), (0.32, 0.40, 0.56, 0.43)]):
            pts = [(*deform_head_point(math.sin(a0), -math.cos(a0), z0, sp, 0.005), 0.90), (*deform_head_point(math.sin(a1), -math.cos(a1), z1, sp, 0.004), 0.30)]
            make_curve_obj(f"WolfBang_{idx}", pts, 0.010, mat_hair, col_head, parent_obj=piv_head)
        # Layered wolf-cut nape & temple tails hugging close to head
        for s, sx in [("L", -1), ("R", 1)]:
            pts_side = [(*deform_head_point(sx * math.sin(1.22), -math.cos(1.22), dz, sp, 0.009), rm) for dz, rm in [(0.16, 0.95), (-0.02, 1.00), (-0.18, 0.42)]]
            make_curve_obj(f"WolfSide_{s}", pts_side, 0.016, mat_hair, col_head, outline=(0.007, 0.72), parent_obj=piv_head)
            pts_nape = [(*deform_head_point(sx * math.sin(2.55), -math.cos(2.55), dz, sp, 0.010), rm) for dz, rm in [(-0.08, 1.00), (-0.22, 0.92), (-0.36, 0.35)]]
            make_curve_obj(f"WolfNape_{s}", pts_nape, 0.018, mat_hair, col_head, outline=(0.007, 0.72), parent_obj=piv_head)
    elif hs == "spirit_long_swept":
        # Smooth swept spirit hair + unified tapered rear lock (no comb-like bars)
        def spirit_swept_ext(ux, uy, uz, a, v):
            back = max(0.0, uy - 0.25) * max(0.0, 0.35 - uz)
            return (0.0, 0.036 * back, -0.025 * back)
        build_hair_dome(lambda a: base_hairline(a) - 0.04, spirit_swept_ext, extra_base=0.011)
        tail_pts = [(*deform_head_point(0.0, 0.98, dz, sp, 0.018), rm) for dz, rm in [(-0.04, 1.25), (-0.28, 1.05), (-0.54, 0.45)]]
        make_curve_obj("Spirit_RearTail", tail_pts, 0.052, mat_hair, col_head, outline=(0.010, 0.72), post_scale=(1.45, 0.55, 1.0), parent_obj=piv_head)
    elif hs == "spirit_bob":
        build_hair_dome(lambda a: base_hairline(a) - 0.03, extra_base=0.011)
        for s, sx in [("L", -1), ("R", 1)]:
            pts = [(*deform_head_point(sx * math.sin(1.38), -math.cos(1.38), dz, sp, 0.018), rm) for dz, rm in [(0.12, 0.95), (-0.12, 1.15), (-0.36, 0.45)]]
            make_curve_obj(f"SpiritBob_{s}", pts, 0.022, mat_hair, col_head, outline=(0.009, 0.72), parent_obj=piv_head)
    elif hs == "elder_tidy_white":
        build_hair_dome(lambda a: 0.02 - 0.34 * (0.5 * (1 - math.cos(a))) + math.exp(-((a / 1.08) ** 4)) * 0.56, extra_base=0.009)
    elif hs == "cropped_yokocho":
        build_hair_dome(lambda a: 0.02 - 0.34 * (0.5 * (1 - math.cos(a))) + math.exp(-((a / 1.08) ** 4)) * 0.54, extra_base=0.008)
    else:  # salaryman_neat
        build_hair_dome(lambda a: base_hairline(a) + 0.02, extra_base=0.009)

    # ----------------------------------------------------------------
    # 5C. WAJAH MASKING EFFECT (MATA TINGGI & DEKAT, KELOPAK DATAR, NO NOSE, NO BLUSH)
    # ----------------------------------------------------------------
    ecx = 0.068 * min(1.04, sp["rx"])
    ez = Z_HEAD + 0.032 * sp["rz"]
    mzt = Z_HEAD - 0.088 * sp["rz"]

    piv_browL  = make_pivot("BrowL_Pivot",  (-ecx, head_front_y(-ecx, ez + 0.056, sp, 0.006), ez + 0.056), piv_head)
    piv_browR  = make_pivot("BrowR_Pivot",  ( ecx, head_front_y( ecx, ez + 0.056, sp, 0.006), ez + 0.056), piv_head)
    piv_eyeL   = make_pivot("EyeL_Pivot",   (-ecx, head_front_y(-ecx, ez, sp, 0.007), ez), piv_head)
    piv_eyeR   = make_pivot("EyeR_Pivot",   ( ecx, head_front_y( ecx, ez, sp, 0.007), ez), piv_head)
    piv_gaze   = make_pivot("Gaze_Pivot",   (0.0, 0.0, ez), piv_head)
    piv_pupilL = make_pivot("PupilL_Pivot", (-ecx, head_front_y(-ecx, ez, sp, 0.007), ez), piv_gaze)
    piv_pupilR = make_pivot("PupilR_Pivot", ( ecx, head_front_y( ecx, ez, sp, 0.007), ez), piv_gaze)
    piv_mouth  = make_pivot("Mouth_Pivot",  (0.0, head_front_y(0.0, mzt, sp, 0.007), mzt), piv_head)

    eye_open_objs, eye_blink_objs, viseme_groups = [], [], {"rest": []}

    def _reg_eye(obj, is_blink=False):
        (eye_blink_objs if is_blink else eye_open_objs).append(obj)
        return obj

    def _reg_vis(vis_id, obj):
        viseme_groups.setdefault(vis_id, []).append(obj)
        return obj

    def head_stroke(name, xzr, r, off=0.0065, mat=mat_ink, parent_obj=piv_head, vis_hidden=False):
        pts = [(x, head_front_y(x, z, sp, off), z, rm) for x, z, rm in xzr]
        o = make_curve_obj(name, pts, r, mat, col_head, parent_obj=parent_obj)
        if vis_hidden:
            o.hide_viewport = True
            o.hide_render = True
        return o

    def head_disc(name, cx, cz, rx, rz, mat=mat_ink, off=0.0065, half=False, parent_obj=piv_head, vis_hidden=False):
        bm_d = bmesh.new()
        n = 18
        verts = [
            bm_d.verts.new((
                cx + rx * math.cos(-math.pi * (i / n) if half else 2 * math.pi * (i / n)),
                head_front_y(cx + rx * math.cos(-math.pi * (i / n) if half else 2 * math.pi * (i / n)), cz + rz * math.sin(-math.pi * (i / n) if half else 2 * math.pi * (i / n)), sp, off),
                cz + rz * math.sin(-math.pi * (i / n) if half else 2 * math.pi * (i / n)),
            ))
            for i in range(n + (1 if half else 0))
        ]
        bm_d.faces.new(verts)
        bmesh.ops.recalc_face_normals(bm_d, faces=bm_d.faces)
        md = bpy.data.meshes.new(pfx + name + "_M")
        bm_d.to_mesh(md); bm_d.free()
        od = bpy.data.objects.new(pfx + name, md)
        bpy.context.collection.objects.link(od)
        od.data.materials.append(mat)
        s = od.modifiers.new("Solid", "SOLIDIFY"); s.thickness = 0.005; s.offset = 0.0
        link_part(od, col_head, parent_obj)
        if vis_hidden:
            od.hide_viewport = True
            od.hide_render = True
        return od

    def build_talking_visemes(ex):
        mz = mzt
        warm = ex in ("gentle_smile",)
        cc = -0.006 if warm else 0.004
        _reg_vis("closed", head_stroke("Mouth_Vis_closed", [(-0.042, mz, 0.35), (0.0, mz + cc, 1.05), (0.042, mz, 0.35)], 0.0076, 0.0072, mat_ink, piv_mouth, True))
        _reg_vis("ah", head_disc("Mouth_Vis_ah", 0.0, mz, 0.026, 0.022, mat_ink, 0.0068, False, piv_mouth, True))
        _reg_vis("ee", head_disc("Mouth_Vis_ee", 0.0, mz, 0.036, 0.014, mat_ink, 0.0068, False, piv_mouth, True))
        _reg_vis("oh", head_disc("Mouth_Vis_oh", 0.0, mz, 0.019, 0.024, mat_ink, 0.0068, False, piv_mouth, True))
        _reg_vis("fv", head_disc("Mouth_Vis_fv", 0.0, mz, 0.030, 0.010, mat_ink, 0.0068, False, piv_mouth, True))

    ex = cfg["expr"]
    eye_p = lambda sg: piv_eyeL if sg < 0 else piv_eyeR
    pup_p = lambda sg: piv_pupilL if sg < 0 else piv_pupilR

    # Small dark (#2A1612) oval eyes under flat upper eyelids, placed high & close together, NO catchlights!
    for s, sg in [("L", -1), ("R", 1)]:
        cx = sg * ecx
        if ex == "sprint_grit":
            head_stroke(f"Lid_{s}", [(cx - 0.032, ez + 0.010, 0.35), (cx, ez + 0.010, 1.15), (cx + 0.032, ez + 0.006, 0.35)], 0.0085, 0.0072, parent_obj=eye_p(sg))
            _reg_eye(head_disc(f"Eye_{s}", cx, ez - 0.005, 0.020, 0.024, mat_ink, 0.0068, half=True, parent_obj=pup_p(sg)))
        elif ex in ("deadpan_tired", "weathered_calm"):
            _reg_eye(head_stroke(f"Lid_{s}", [(cx - 0.030, ez + 0.006, 0.35), (cx, ez + 0.007, 1.10), (cx + 0.030, ez + 0.006, 0.35)], 0.0082, 0.0072, parent_obj=eye_p(sg)))
            _reg_eye(head_disc(f"Eye_{s}", cx, ez - 0.004, 0.018, 0.020, mat_ink, 0.0068, half=True, parent_obj=pup_p(sg)))
        elif ex == "shock_catch":
            _reg_eye(head_stroke(f"Lid_{s}", [(cx - 0.030, ez + 0.022, 0.35), (cx, ez + 0.024, 1.05), (cx + 0.030, ez + 0.022, 0.35)], 0.0070, 0.0072, parent_obj=eye_p(sg)))
            _reg_eye(head_disc(f"Eye_{s}", cx, ez - 0.002, 0.020, 0.028, mat_ink, 0.0068, half=False, parent_obj=pup_p(sg)))
        else:  # deadpan_resolve, gentle_smile, reverent_calm, spirit_serene
            _reg_eye(head_stroke(f"Lid_{s}", [(cx - 0.030, ez + 0.010, 0.35), (cx, ez + 0.011, 1.15), (cx + 0.030, ez + 0.010, 0.35)], 0.0080, 0.0072, parent_obj=eye_p(sg)))
            _reg_eye(head_disc(f"Eye_{s}", cx, ez - 0.004, 0.018, 0.024, mat_ink, 0.0068, half=True, parent_obj=pup_p(sg)))

    # Minimalist brows (only subtle expressive lines for resolve / tired / gentle)
    if ex == "sprint_grit":
        head_stroke("Brow_L", [(-ecx - 0.032, ez + 0.056, 0.30), (-ecx + 0.028, ez + 0.042, 1.05)], 0.0072, parent_obj=piv_browL)
        head_stroke("Brow_R", [( ecx - 0.028, ez + 0.042, 1.05), ( ecx + 0.032, ez + 0.056, 0.30)], 0.0072, parent_obj=piv_browR)
    elif ex == "gentle_smile":
        head_stroke("Brow_L", [(-ecx - 0.028, ez + 0.056, 0.30), (-ecx, ez + 0.064, 1.00), (-ecx + 0.028, ez + 0.058, 0.30)], 0.0064, parent_obj=piv_browL)
        head_stroke("Brow_R", [( ecx - 0.028, ez + 0.058, 0.30), ( ecx, ez + 0.064, 1.00), ( ecx + 0.028, ez + 0.056, 0.30)], 0.0064, parent_obj=piv_browR)
    elif ex == "deadpan_tired":
        head_stroke("Brow_L", [(-ecx - 0.028, ez + 0.048, 0.30), (-ecx + 0.028, ez + 0.056, 0.95)], 0.0066, parent_obj=piv_browL)
        head_stroke("Brow_R", [( ecx - 0.028, ez + 0.056, 0.95), ( ecx + 0.028, ez + 0.048, 0.30)], 0.0066, parent_obj=piv_browR)
    else:
        head_stroke("Brow_L", [(-ecx - 0.026, ez + 0.052, 0.30), (-ecx + 0.026, ez + 0.050, 0.95)], 0.0064, parent_obj=piv_browL)
        head_stroke("Brow_R", [( ecx - 0.026, ez + 0.050, 0.95), ( ecx + 0.026, ez + 0.052, 0.30)], 0.0064, parent_obj=piv_browR)

    # Minimalist deadpan mouth (or gentle smile / shock 'o' / weathered mustache) — STRICTLY NO NOSE, NO BLUSH!
    if ex == "gentle_smile":
        _reg_vis("rest", head_stroke("Mouth_Gentle", [(-0.036, mzt + 0.004, 0.35), (0.0, mzt - 0.008, 1.05), (0.036, mzt + 0.004, 0.35)], 0.0074, 0.0072, parent_obj=piv_mouth))
    elif ex == "shock_catch":
        _reg_vis("rest", head_disc("Mouth_Shock", 0.0, mzt - 0.002, 0.017, 0.022, mat_ink, 0.0068, False, piv_mouth))
    elif ex == "sprint_grit":
        _reg_vis("rest", head_stroke("Mouth_Grit", [(-0.042, mzt - 0.005, 0.35), (0.0, mzt + 0.009, 1.08), (0.042, mzt - 0.005, 0.35)], 0.0076, 0.0072, parent_obj=piv_mouth))
    else:  # deadpan_resolve, weathered_calm, deadpan_tired, spirit_serene -> deadpan frown
        _reg_vis("rest", head_stroke("Mouth_Deadpan", [(-0.038, mzt - 0.004, 0.35), (0.0, mzt + 0.006, 1.05), (0.038, mzt - 0.004, 0.35)], 0.0074, 0.0072, parent_obj=piv_mouth))

    if preset_key == "grandfather":
        # Subtle elder white/grey minimalist mustache above deadpan mouth (still NO nose, NO blush)
        for s, sg in [("L", -1), ("R", 1)]:
            pts = [
                (0.0, head_front_y(0.0, mzt + 0.026, sp, 0.009), mzt + 0.026, 0.90),
                (sg * 0.032, head_front_y(sg * 0.032, mzt + 0.022, sp, 0.010), mzt + 0.022, 1.05),
                (sg * 0.062, head_front_y(sg * 0.062, mzt + 0.010, sp, 0.008), mzt + 0.010, 0.42),
            ]
            make_curve_obj(f"Elder_Mustache_{s}", pts, 0.010, mat_mustache, col_head, outline=(0.0035, 0.78), parent_obj=piv_head)

    for s, sg in [("L", -1), ("R", 1)]:
        cx = sg * ecx
        _reg_eye(head_stroke(f"Blink_Lid_{s}", [(cx - 0.032, ez, 0.35), (cx, ez - 0.006, 1.15), (cx + 0.032, ez, 0.35)], 0.0080, 0.0074, mat_ink, eye_p(sg), True), is_blink=True)
    build_talking_visemes(ex)

    # ----------------------------------------------------------------
    # 5D. HEADGEAR (KITSUNE-MEN FOX MASKS & HACHIMAKI)
    # ----------------------------------------------------------------
    hg = cfg["headgear"]
    crown_z = deform_head_point(0, 0, 1, sp, 0.025)[2]

    if hg in ("kitsune_mask_leader", "kitsune_mask_attendant"):
        # Sculpted 2.5D lacquer-ivory Kitsune-men fox mask seated over head front
        is_ldr = (hg == "kitsune_mask_leader")
        mz_center = Z_HEAD + 0.012
        my_front = head_front_y(0.0, mz_center, sp, 0.014)
        mask_p = make_pivot("KitsuneMask_Pivot", (0.0, my_front, mz_center), piv_head)
        mat_mask = make_crisp_cel_mat(pfx + "Mat_KitsuneMask", "#F7F2E6", hex_shadow="#D5CCBA", light_angle=light_angle)

        # Curved ivory fox face plate (wider cheeks covering front cleanly)
        add_prim("sphere", "KMask_Plate", mat_mask, col_head, (0.0, 0.018, 0.008), scale=(0.275, 0.095, 0.252), outline=(0.016, 0.72), parent_obj=mask_p, local_to_parent=True)
        # Sculpted fox snout projecting cleanly forward (-Y)
        add_prim("cone", "KMask_Muzzle", mat_mask, col_head, (0.0, -0.072, -0.055), (math.radians(96), 0.0, 0.0), scale=(0.95, 0.65, 1.0), outline=(0.012, 0.72), parent_obj=mask_p, local_to_parent=True, r1=0.092, r2=0.024, d=0.145, seg=18)
        # Sumi ink fox nose tip
        add_prim("sphere", "KMask_Nose", mat_ink, col_head, (0.0, -0.140, -0.062), scale=(0.020, 0.016, 0.014), parent_obj=mask_p, local_to_parent=True)
        # Tall pointed fox ears rising cleanly above head crown
        ear_h = 0.215 if is_ldr else 0.185
        for s, sg in [("L", -1), ("R", 1)]:
            ex_p = sg * 0.152
            add_prim("cone", f"KMask_Ear_{s}", mat_mask, col_head, (ex_p, 0.012, 0.255), (math.radians(-6), sg * math.radians(-16), 0.0), scale=(0.85, 0.45, 1.0), outline=(0.014, 0.72), parent_obj=mask_p, local_to_parent=True, r1=0.072, r2=0.008, d=ear_h, seg=16)
            add_prim("cone", f"KMask_EarInner_{s}", mat_shu, col_head, (ex_p * 0.96, -0.018, 0.248), (math.radians(-6), sg * math.radians(-16), 0.0), scale=(0.55, 0.22, 0.78), parent_obj=mask_p, local_to_parent=True, r1=0.056, r2=0.006, d=ear_h, seg=14)
            # Slanted dark slit eyes on mask
            make_curve_obj(f"KMask_Eye_{s}", [(sg * 0.060, -0.076, 0.032, 0.8), (sg * 0.108, -0.066, 0.046, 1.1), (sg * 0.152, -0.042, 0.068, 0.4)], 0.010, mat_ink, col_head, parent_obj=mask_p, local_to_parent=True)
            # Shu-iro vermilion & Yamabuki gold cheek/brow calligraphy strokes
            make_curve_obj(f"KMask_Shu_{s}", [(sg * 0.068, -0.074, 0.082, 0.6), (sg * 0.118, -0.062, 0.098, 1.15), (sg * 0.162, -0.038, 0.118, 0.45)], 0.011, mat_shu, col_head, parent_obj=mask_p, local_to_parent=True)
            make_curve_obj(f"KMask_Whisker_{s}", [(sg * 0.098, -0.068, -0.042, 0.6), (sg * 0.160, -0.042, -0.025, 1.0), (sg * 0.200, -0.008, -0.010, 0.4)], 0.008, mat_shu if is_ldr else mat_gold_spirit, col_head, parent_obj=mask_p, local_to_parent=True)
        # Forehead gold/vermilion flame crest on mask
        add_prim("sphere", "KMask_Crest", mat_gold_spirit if is_ldr else mat_shu, col_head, (0.0, -0.075, 0.118), scale=(0.026, 0.014, 0.042), parent_obj=mask_p, local_to_parent=True)
        # Red cord tying mask around head
        cord_pts = [(*deform_head_point(math.sin(a), -math.cos(a), 0.08, sp, 0.016), 1.0) for a in [i / 24.0 * 2 * math.pi - math.pi for i in range(25)]]
        make_curve_obj("KMask_Cord", cord_pts, 0.008, mat_shu, col_head, closed=True, parent_obj=piv_head)
    elif hg == "hachimaki":
        # Izakaya master twisted white & vermilion hachimaki headband
        band_pts = [(*deform_head_point(math.sin(a), -math.cos(a), 0.44, sp, 0.015), 1.0) for a in [i / 24.0 * 2 * math.pi - math.pi for i in range(25)]]
        make_curve_obj("Hachimaki_Band", band_pts, 0.018, mat_shironeri, col_head, closed=True, outline=(0.006, 0.75), parent_obj=piv_head)
        red_pts = [(*deform_head_point(math.sin(a), -math.cos(a), 0.45, sp, 0.028), 0.95) for a in [-0.75 + 1.5 * (i / 10.0) for i in range(11)]]
        make_curve_obj("Hachimaki_Stripe", red_pts, 0.009, mat_shu, col_head, parent_obj=piv_head)
        kn_p = deform_head_point(math.sin(2.5), -math.cos(2.5), 0.44, sp, 0.026)
        add_prim("sphere", "Hachimaki_Knot", mat_shironeri, col_head, kn_p, scale=(0.028, 0.024, 0.026), outline=(0.006, 0.75), parent_obj=piv_head)

    # ----------------------------------------------------------------
    # 5E. TORSO PEAR + MASTER OUTLINE (#2A1612) + HOLDOUT + 6-LAYER OUTFITS
    # ----------------------------------------------------------------
    ot = cfg["outfit"]
    if ot == "renji_noragi":
        base_mat = mat_sumi  # Inner thermal mock-neck underneath open noragi & maekake
    elif ot in ("spirit_sumi_robe", "spirit_futaai_robe", "samue_craft", "happi_izakaya", "commuter_trench"):
        base_mat = mat_primary_matte
    else:
        base_mat = mat_secondary

    base_specs = [("Torso_Base", 0, 0, base_mat, col_body)]
    if not single_layer_3d:
        base_specs.append(("Torso_Holdout", -0.002, -0.002, mat_holdout, col_torso_holdout))
    for name, rd, zd, mat, col in base_specs:
        bm_c = build_capsule_bmesh(rd, zd, body_w=body_w)
        mc = bpy.data.meshes.new(pfx + name + "_M"); bm_c.to_mesh(mc); bm_c.free()
        oc = bpy.data.objects.new(pfx + name, mc)
        bpy.context.collection.objects.link(oc)
        oc.data.materials.append(mat); set_smooth(oc); link_part(oc, col, piv_torso)

    out_specs = [("Torso_Master_Outline", mat_outline, col_torso_outline)]
    if not single_layer_3d:
        out_specs.append(("Torso_Outline_Holdout", mat_holdout_cull, col_torso_outline_hold))
    for nm, mt, cl in out_specs:
        bm_o = build_capsule_bmesh(0.0, 0.0, body_w=body_w)
        bm_o.verts.ensure_lookup_table(); bm_o.normal_update()
        for v in bm_o.verts:
            v.co = compute_torso_outline_offset(v.co, v.normal, body_w=body_w)
        bmesh.ops.reverse_faces(bm_o, faces=bm_o.faces)
        mo = bpy.data.meshes.new(pfx + nm + "_M"); bm_o.to_mesh(mo); bm_o.free()
        oo = bpy.data.objects.new(pfx + nm, mo)
        bpy.context.collection.objects.link(oo)
        oo.data.materials.append(mt); set_smooth(oo); oo.visible_shadow = False
        link_part(oo, cl, piv_torso)

    def _add_torso_garment_outline(src_obj, name, thickness=0.024):
        ob_out = bpy.data.objects.new(pfx + name + "_Outline", src_obj.data.copy())
        bpy.context.collection.objects.link(ob_out)
        bm_o = bmesh.new()
        bm_o.from_mesh(ob_out.data)
        bmesh.ops.recalc_face_normals(bm_o, faces=bm_o.faces)
        bm_o.to_mesh(ob_out.data)
        bm_o.free()
        ob_out.data.update()
        ob_out.data.materials.clear()
        ob_out.data.materials.append(mat_holdout)
        set_smooth(ob_out)
        ob_out.visible_shadow = False
        ob_out.lineart.usage = "INCLUDE"
        add_dynamic_outline(ob_out, max_thickness=thickness, min_factor=HEAD_OUTLINE_MIN_FACTOR, weight_fn=compute_torso_ink_weight, locked=True)
        link_part(ob_out, col_torso_outline, piv_torso)
        return ob_out

    def make_armor_band(name, zb, zt, a0, a1, rb, rt, thick, mat, nu=44, nv=2, closed=False, seam=True):
        bm_b, b_rings = bmesh.new(), []
        uc = nu if closed else nu + 1
        for j in range(nv + 1):
            v = j / nv; z = zb + v * (zt - zb); rx, ry = torso_radii_at_z(z, body_w); ro = rb + v * (rt - rb)
            b_rings.append([bm_b.verts.new(((rx + ro) * math.sin(a0 + i / nu * (a1 - a0)), -(ry + ro) * math.cos(a0 + i / nu * (a1 - a0)), z)) for i in range(uc)])
        for j in range(nv):
            for i in range(nu):
                inext = (i + 1) % nu if closed else i + 1
                bm_b.faces.new((b_rings[j][i], b_rings[j][inext], b_rings[j + 1][inext], b_rings[j + 1][i]))
        bmesh.ops.recalc_face_normals(bm_b, faces=bm_b.faces)
        mb = bpy.data.meshes.new(pfx + name + "_M"); bm_b.to_mesh(mb); bm_b.free()
        ob = bpy.data.objects.new(pfx + name, mb)
        bpy.context.collection.objects.link(ob)
        ob.data.materials.append(mat); set_smooth(ob)
        s = ob.modifiers.new("Thick", "SOLIDIFY"); s.thickness = thick; s.offset = -1.0
        apply_modifier_safe(ob, "Thick")
        bm_fix = bmesh.new()
        bm_fix.from_mesh(ob.data)
        bmesh.ops.recalc_face_normals(bm_fix, faces=bm_fix.faces)
        bm_fix.to_mesh(ob.data)
        bm_fix.free()
        ob.data.update()
        ob.lineart.usage = "INCLUDE"
        link_part(ob, col_body, piv_torso)
        _add_torso_garment_outline(ob, name, thickness=0.024)
        if seam:
            rxb, ryb = torso_radii_at_z(zb, body_w)
            pts = [((rxb + rb + 0.0006) * math.sin(a0 + i / nu * (a1 - a0)), -(ryb + rb + 0.0006) * math.cos(a0 + i / nu * (a1 - a0)), zb, 1.0) for i in range(uc)]
            make_curve_obj(name + "_Seam", pts, 0.0036, mat_ink, col_body, closed=closed, parent_obj=piv_torso)

    def make_lower_shell(name, max_z, mat, r_delta=0.005, z_delta=0.002, seam=True):
        bm_s = build_capsule_bmesh(r_delta, z_delta, n_u=56, n_v=34, max_z=max_z, body_w=body_w)
        ms = bpy.data.meshes.new(pfx + name + "_M"); bm_s.to_mesh(ms); bm_s.free()
        os_ = bpy.data.objects.new(pfx + name, ms)
        bpy.context.collection.objects.link(os_)
        os_.data.materials.append(mat); set_smooth(os_)
        os_.lineart.usage = "INCLUDE"
        link_part(os_, col_body, piv_torso)
        _add_torso_garment_outline(os_, name, thickness=0.024)
        if seam:
            rxt, ryt = torso_radii_at_z(max_z, body_w)
            pts = [((rxt + r_delta + 0.001) * math.sin(i / 44.0 * 2 * math.pi), -(ryt + r_delta + 0.001) * math.cos(i / 44.0 * 2 * math.pi), max_z, 1.0) for i in range(44)]
            make_curve_obj(name + "_WaistSeam", pts, 0.0036, mat_ink, col_body, closed=True, parent_obj=piv_torso)

    # ----------------------------------------------------------------
    # 5F. ARMATURE (B-BONE + IK/FK), SLEEVELESS STICK LIMBS & 3D HAND SPHERES
    # ----------------------------------------------------------------
    pose = get_pose_data(cfg["pose"], cfg["handprop"], body_w)
    sx_arm = 0.162 * (body_w / 0.82)
    rest_arm = {
        "L": dict(
            clav_in=(-0.055, 0.004, 1.020),
            sh_in=(-sx_arm * 0.76, 0.004, 1.020),
            sh=(-sx_arm, 0.004, 1.020),
            el=(-0.238, 0.045, 0.825),
            wr=(-0.205, -0.015, 0.630),
            ht=(-0.198, -0.028, 0.575),
            pole=(-0.340, 0.420, 0.840),
        ),
        "R": dict(
            clav_in=(0.055, 0.004, 1.020),
            sh_in=(sx_arm * 0.76, 0.004, 1.020),
            sh=(sx_arm, 0.004, 1.020),
            el=(0.238, 0.045, 0.825),
            wr=(0.205, -0.015, 0.630),
            ht=(0.198, -0.028, 0.575),
            pole=(0.340, 0.420, 0.840),
        ),
    }
    rest_leg = {
        "L": dict(
            hip_in=(-0.072, 0.002, 0.637),
            hip=(-0.072, 0.002, 0.592),
            knee=(-0.074, -0.022, 0.312),
            ankle=(-0.074, 0.004, 0.042),
            toe=(-0.074, -0.080, 0.008),
            heel_piv=(-0.074, 0.038, 0.000),
            ball_piv=(-0.074, -0.096, 0.000),
            pole=(-0.074, -0.450, 0.340),
        ),
        "R": dict(
            hip_in=(0.072, 0.002, 0.637),
            hip=(0.072, 0.002, 0.592),
            knee=(0.074, -0.022, 0.312),
            ankle=(0.074, 0.004, 0.042),
            toe=(0.074, -0.080, 0.008),
            heel_piv=(0.074, 0.038, 0.000),
            ball_piv=(0.074, -0.096, 0.000),
            pole=(0.074, -0.450, 0.340),
        ),
    }

    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.object.mode_set(mode="EDIT")
    ebs = arm_data.edit_bones

    def _add_eb(name, head, tail, parent=None, connect=False, deform=True, bbone_segs=1, bbone_r=0.014, roll=0.0):
        eb = ebs.new(name)
        eb.head = head
        eb.tail = tail
        eb.roll = roll
        if parent is not None:
            eb.parent = parent
            eb.use_connect = connect
        eb.use_deform = deform
        eb.bbone_segments = bbone_segs
        eb.bbone_x = bbone_r
        eb.bbone_z = bbone_r
        if bbone_segs > 1:
            ease = 0.35 if any(k in name for k in ("Arm_", "Thigh", "Shin")) else 1.0
            eb.bbone_easein = ease
            eb.bbone_easeout = ease
        return eb

    eb_root = _add_eb("Root", (0.0, 0.0, 0.0), (0.0, 0.0, 0.16), deform=False, bbone_r=0.025)
    eb_pelvis = _add_eb("Pelvis", (0.0, 0.0, 0.580), (0.0, 0.0, 0.720), parent=eb_root, bbone_r=0.032)
    eb_sp1 = _add_eb("Spine_1", (0.0, 0.0, 0.720), (0.0, 0.0, 0.880), parent=eb_pelvis, connect=True, bbone_segs=4, bbone_r=0.024)
    eb_sp2 = _add_eb("Spine_2", (0.0, 0.0, 0.880), (0.0, 0.0, 1.020), parent=eb_sp1, connect=True, bbone_segs=4, bbone_r=0.024)
    eb_chest = _add_eb("Chest", (0.0, 0.0, 1.020), (0.0, 0.0, 1.120), parent=eb_sp2, connect=True, bbone_r=0.028)
    eb_neck = _add_eb("Neck", (0.0, 0.0, 1.120), (0.0, 0.0, 1.180), parent=eb_chest, connect=True, bbone_r=0.018)
    _add_eb("Head", (0.0, 0.0, 1.180), (0.0, 0.0, 1.520), parent=eb_neck, connect=True, bbone_r=0.035)

    for s in ("L", "R"):
        ar = rest_arm[s]
        eb_cl = _add_eb(f"Clavicle.{s}", ar["clav_in"], ar["sh"], parent=eb_chest, bbone_r=0.014)
        eb_au = _add_eb(f"Arm_Upper.{s}", ar["sh"], ar["el"], parent=eb_cl, connect=True, bbone_segs=9, bbone_r=0.012)
        eb_al = _add_eb(f"Arm_Lower.{s}", ar["el"], ar["wr"], parent=eb_au, connect=True, bbone_segs=9, bbone_r=0.012)
        _add_eb(f"Hand.{s}", ar["wr"], ar["ht"], parent=eb_al, connect=True, bbone_r=0.015)

        _add_eb(f"IK_Hand.{s}", ar["wr"], (ar["wr"][0], ar["wr"][1] - 0.08, ar["wr"][2]), parent=eb_root, deform=False, bbone_r=0.018)
        _add_eb(f"Pole_Elbow.{s}", ar["pole"], (ar["pole"][0], ar["pole"][1] + 0.08, ar["pole"][2]), parent=eb_chest, deform=False, bbone_r=0.015)

        lg = rest_leg[s]
        eb_th = _add_eb(f"Thigh.{s}", lg["hip"], lg["knee"], parent=eb_pelvis, bbone_segs=5, bbone_r=0.013)
        eb_sh = _add_eb(f"Shin.{s}", lg["knee"], lg["ankle"], parent=eb_th, connect=True, bbone_segs=5, bbone_r=0.013)
        _add_eb(f"Foot.{s}", lg["ankle"], lg["toe"], parent=eb_sh, connect=True, bbone_r=0.018)

        eb_ikf = _add_eb(f"IK_Foot.{s}", lg["ankle"], (lg["ankle"][0], lg["ankle"][1] - 0.08, lg["ankle"][2]), parent=eb_root, deform=False, bbone_r=0.020)
        eb_fheel = _add_eb(f"Foot_Heel.{s}", lg["heel_piv"], (lg["heel_piv"][0], lg["heel_piv"][1] - 0.05, 0.0), parent=eb_ikf, deform=False, bbone_r=0.012)
        eb_froll = _add_eb(f"Foot_Roll.{s}", lg["ball_piv"], (lg["ball_piv"][0], lg["ball_piv"][1] - 0.04, 0.0), parent=eb_fheel, deform=False, bbone_r=0.012)
        _add_eb(f"Ankle_IK_Target.{s}", lg["ankle"], (lg["ankle"][0], lg["ankle"][1], lg["ankle"][2] + 0.09), parent=eb_froll, deform=False, bbone_r=0.012)
        _add_eb(f"Foot_Orient.{s}", lg["ankle"], lg["toe"], parent=eb_froll, deform=False, bbone_r=0.012)
        _add_eb(f"Pole_Knee.{s}", lg["pole"], (lg["pole"][0], lg["pole"][1] - 0.08, lg["pole"][2]), parent=eb_root, deform=False, bbone_r=0.015)

    bpy.ops.object.mode_set(mode="OBJECT")

    # Configure Pose Mode defaults, IK constraints, auto-calibrated pole angles & stretch
    pb = arm_obj.pose.bones
    for pbone in pb:
        pbone.rotation_mode = "XYZ"

    def _calibrate_pole(upper_name, lower_name, desired_joint_pt, pole_con, test_bone_name=None, test_offset=None):
        if test_bone_name and test_offset:
            pb[test_bone_name].location = test_offset
        best_ang, best_err = 0.0, 1e9
        target_v = Vector(desired_joint_pt)
        for deg in range(-180, 180, 15):
            pole_con.pole_angle = math.radians(deg)
            bpy.context.view_layer.update()
            err = (arm_obj.matrix_world @ pb[upper_name].tail - target_v).length
            if err < best_err:
                best_err, best_ang = err, math.radians(deg)
        base_deg = math.degrees(best_ang)
        for sub in range(-15, 16):
            cand = math.radians(max(-180.0, min(180.0, base_deg + sub)))
            pole_con.pole_angle = cand
            bpy.context.view_layer.update()
            err = (arm_obj.matrix_world @ pb[upper_name].tail - target_v).length
            if err < best_err:
                best_err, best_ang = err, cand
        pole_con.pole_angle = best_ang
        if test_bone_name:
            pb[test_bone_name].location = (0.0, 0.0, 0.0)
        bpy.context.view_layer.update()

    for s, sg in (("L", -1), ("R", 1)):
        pb[f"Arm_Upper.{s}"].ik_stretch = 0.15
        pb[f"Arm_Lower.{s}"].ik_stretch = 0.15
        c_arm = pb[f"Arm_Lower.{s}"].constraints.new("IK")
        c_arm.name = "IK"
        c_arm.target = arm_obj
        c_arm.subtarget = f"IK_Hand.{s}"
        c_arm.pole_target = arm_obj
        c_arm.pole_subtarget = f"Pole_Elbow.{s}"
        c_arm.chain_count = 2
        c_arm.use_stretch = True
        _calibrate_pole(f"Arm_Upper.{s}", f"Arm_Lower.{s}", rest_arm[s]["el"], c_arm, f"IK_Hand.{s}", (0.0, 0.12, 0.14))

        pb[f"Thigh.{s}"].ik_stretch = 0.04
        pb[f"Shin.{s}"].ik_stretch = 0.04
        c_leg = pb[f"Shin.{s}"].constraints.new("IK")
        c_leg.name = "IK"
        c_leg.target = arm_obj
        c_leg.subtarget = f"Ankle_IK_Target.{s}"
        c_leg.pole_target = arm_obj
        c_leg.pole_subtarget = f"Pole_Knee.{s}"
        c_leg.chain_count = 2
        c_leg.use_stretch = True
        # Calibrate knee pole WITH genuine squat compression so knees point strictly FORWARD (-Y) and NEVER cross!
        _calibrate_pole(f"Thigh.{s}", f"Shin.{s}", (sg * 0.074, -0.18, 0.28), c_leg, "Pelvis", (0.0, -0.08, 0.0))

        c_frot = pb[f"Foot.{s}"].constraints.new("COPY_ROTATION")
        c_frot.name = "Foot_Orient_Copy"
        c_frot.target = arm_obj
        c_frot.subtarget = f"Foot_Orient.{s}"
        c_frot.target_space = "WORLD"
        c_frot.owner_space = "WORLD"

    # Build Stick Arm & Stick Leg Tubes (flat shadeless #080709, NO Solidify outline, roots embedded 5-10% inside torso)
    def _build_stick_tube(name, pts, weights_list, radius=0.0175, rad_segs=14, sub_per_seg=8):
        samples = []
        for si in range(len(pts) - 1):
            p0, p1 = Vector(pts[si]), Vector(pts[si + 1])
            w0, w1 = weights_list[si], weights_list[si + 1]
            steps = sub_per_seg
            for k in range(steps + (1 if si == len(pts) - 2 else 0)):
                u = k / steps
                pos = p0.lerp(p1, u)
                # Blend bone weights smoothly
                wmap = {}
                for b, v in w0.items():
                    wmap[b] = wmap.get(b, 0.0) + v * (1.0 - u)
                for b, v in w1.items():
                    wmap[b] = wmap.get(b, 0.0) + v * u
                samples.append((pos, wmap))

        bm_t = bmesh.new()
        rings, vert_wmaps = [], []
        for idx, (pos, wmap) in enumerate(samples):
            if idx == 0:
                tang = (samples[1][0] - samples[0][0]).normalized()
            elif idx == len(samples) - 1:
                tang = (samples[-1][0] - samples[-2][0]).normalized()
            else:
                tang = (samples[idx + 1][0] - samples[idx - 1][0]).normalized()
            up_ref = Vector((0.0, 1.0, 0.0)) if abs(tang.y) < 0.9 else Vector((1.0, 0.0, 0.0))
            n1 = tang.cross(up_ref).normalized()
            n2 = tang.cross(n1).normalized()
            ring = []
            for r_i in range(rad_segs):
                ang = 2.0 * math.pi * r_i / rad_segs
                v_co = pos + (n1 * math.cos(ang) + n2 * math.sin(ang)) * radius
                v = bm_t.verts.new(v_co)
                ring.append(v)
                vert_wmaps.append(wmap)
            rings.append(ring)

        for r_idx in range(len(rings) - 1):
            for i in range(rad_segs):
                inext = (i + 1) % rad_segs
                bm_t.faces.new((rings[r_idx][i], rings[r_idx][inext], rings[r_idx + 1][inext], rings[r_idx + 1][i]))
        bm_t.faces.new(list(reversed(rings[0])))
        bm_t.faces.new(rings[-1])
        bmesh.ops.recalc_face_normals(bm_t, faces=bm_t.faces)

        m_t = bpy.data.meshes.new(pfx + name + "_M")
        bm_t.to_mesh(m_t)
        bm_t.free()
        o_t = bpy.data.objects.new(pfx + name, m_t)
        bpy.context.collection.objects.link(o_t)
        o_t.data.materials.append(mat_stick_synced)
        o_t.lineart.usage = "EXCLUDE"
        set_smooth(o_t)
        for v_i, wmap in enumerate(vert_wmaps):
            for bname, wval in wmap.items():
                if wval > 1e-4:
                    vg = o_t.vertex_groups.get(bname) or o_t.vertex_groups.new(name=bname)
                    vg.add([v_i], wval, "REPLACE")
        mod_a = o_t.modifiers.new("Armature", "ARMATURE")
        mod_a.object = arm_obj
        mod_a.use_vertex_groups = True
        mod_a.use_deform_preserve_volume = True
        _reg_obj(o_t)
        o_t.parent = arm_obj
        move_to_col(o_t, col_limbs)
        return o_t

    hand_sphere_objs = {}
    foot_meshes = []

    if ot == "renji_noragi":
        foot_style = "jika_tabi"
    elif ot in ("spirit_sumi_robe", "spirit_futaai_robe"):
        foot_style = "tabi_sandals"
    elif ot in ("samue_craft", "happi_izakaya"):
        foot_style = "jika_tabi"
    else:
        foot_style = "dress_shoes"

    for s, sg in [("L", -1), ("R", 1)]:
        ar = rest_arm[s]
        _build_stick_tube(
            f"Stick_Arm_{s}",
            [ar["sh_in"], ar["sh"], ar["el"], ar["wr"]],
            [
                {"Chest": 1.0},
                {f"Arm_Upper.{s}": 1.0},
                {f"Arm_Upper.{s}": 0.5, f"Arm_Lower.{s}": 0.5},
                {f"Arm_Lower.{s}": 1.0},
            ],
            radius=0.0175,
            sub_per_seg=9,
        )
        # Uniform pure 3D Sphere hand parented directly to Hand.L/.R (360-deg round silhouette, NO Mitten_Thumb)
        hs_obj = add_prim("sphere", f"Hand_Sphere_{s}", mat_mitten, col_limbs, ar["wr"], scale=(0.032, 0.032, 0.032), outline=(0.011, 0.76), parent_obj=arm_obj)
        hs_obj.lineart.usage = "INCLUDE"
        hs_obj["_bone_parent"] = f"Hand.{s}"
        hand_sphere_objs[s] = hs_obj
        if cfg.get("sumiKnuckle") and s == "R":
            kd = add_prim("sphere", "Sumi_Knuckle_Dot", mat_sumi, col_limbs, (ar["wr"][0] + 0.014, ar["wr"][1] + 0.006, ar["wr"][2] + 0.025), scale=(0.010, 0.009, 0.007), parent_obj=arm_obj)
            kd["_bone_parent"] = "Hand.R"

        lg = rest_leg[s]
        ankle_in_shoe = (lg["ankle"][0], lg["ankle"][1], 0.026)
        _build_stick_tube(
            f"Stick_Leg_{s}",
            [lg["hip_in"], lg["hip"], lg["knee"], ankle_in_shoe],
            [
                {"Pelvis": 1.0},
                {f"Thigh.{s}": 1.0},
                {f"Thigh.{s}": 0.5, f"Shin.{s}": 0.5},
                {f"Shin.{s}": 1.0},
            ],
            radius=0.0175,
            sub_per_seg=8,
        )

        # Low-profile footwear ONLY (ZERO trousers, ZERO hakama shorts, ZERO cargo pockets, ZERO tall tabi shafts/socks), sole bottom at exact z=0.000
        yaw = math.radians(sg * 10)
        fx, fy = lg["ankle"][0], lg["ankle"][1]
        if foot_style == "jika_tabi":
            tabi_mat = mat_primary if ot == "renji_noragi" else mat_kachi
            f1 = add_prim("sphere", f"TabiHeel_{s}", tabi_mat, col_limbs, (fx, fy - 0.006, 0.025), (0, 0, yaw), scale=(0.028, 0.034, 0.018), outline=(0.008, 0.76), parent_obj=arm_obj)
            f2 = add_prim("sphere", f"TabiBigToe_{s}", tabi_mat, col_limbs, (fx - sg * 0.013, -0.054, 0.024), (0, 0, yaw), scale=(0.014, 0.036, 0.016), outline=(0.008, 0.76), parent_obj=arm_obj)
            f3 = add_prim("sphere", f"TabiOtherToes_{s}", tabi_mat, col_limbs, (fx + sg * 0.012, -0.050, 0.024), (0, 0, yaw), scale=(0.019, 0.036, 0.016), outline=(0.008, 0.76), parent_obj=arm_obj)
            f4 = add_prim("box", f"TabiSole_{s}", mat_sumi, col_limbs, (fx, -0.030, 0.007), (0, 0, yaw), scale=(0.058, 0.128, 0.014), parent_obj=arm_obj)
            for fo in (f1, f2, f3, f4):
                fo.lineart.usage = "INCLUDE"
                fo["_bone_parent"] = f"Foot.{s}"
                foot_meshes.append(fo)
        elif foot_style == "tabi_sandals":
            f1 = add_prim("sphere", f"TabiToe_{s}", mat_shironeri, col_limbs, (fx, -0.028, 0.026), (0, 0, yaw), scale=(0.028, 0.056, 0.016), outline=(0.008, 0.76), parent_obj=arm_obj)
            f2 = add_prim("box", f"GetaSole_{s}", mat_bamboo, col_limbs, (fx, -0.026, 0.008), (0, 0, yaw), scale=(0.062, 0.124, 0.016), parent_obj=arm_obj)
            f3 = add_prim("torus", f"GetaStrap_{s}", mat_shu, col_limbs, (fx, -0.020, 0.027), (math.radians(52), 0, yaw), outline=(0.006, 0.76), parent_obj=arm_obj, maj=0.025, min=0.006)
            for fo in (f1, f2, f3):
                fo.lineart.usage = "INCLUDE"
                fo["_bone_parent"] = f"Foot.{s}"
                foot_meshes.append(fo)
        else:
            f1 = add_prim("sphere", f"DressShoe_{s}", mat_kachi, col_limbs, (fx, -0.030, 0.025), (0, 0, yaw), scale=(0.029, 0.064, 0.017), outline=(0.008, 0.76), parent_obj=arm_obj)
            f2 = add_prim("box", f"DressSole_{s}", mat_sumi, col_limbs, (fx, -0.028, 0.007), (0, 0, yaw), scale=(0.056, 0.124, 0.014), parent_obj=arm_obj)
            for fo in (f1, f2):
                fo.lineart.usage = "INCLUDE"
                fo["_bone_parent"] = f"Foot.{s}"
                foot_meshes.append(fo)

    # ----------------------------------------------------------------
    # 5G. DETAIL OUTFIT BERLAPIS (OMAGATOKI CAST)
    # ----------------------------------------------------------------
    if ot == "renji_noragi":
        # Layer 1: Cropped Sashiko Noragi (Ai-iro) open in front, Shu-iro silk lapel lining & loose Shironeri himo tie
        make_armor_band("Noragi_Body", 0.725, 1.065, 0.34, 2 * math.pi - 0.34, 0.011, 0.010, 0.008, mat_primary_matte, 36, 3, False, True)
        # Shu-iro silk inner lining peeking along front opening & collar
        for s, sx in [("L", -1), ("R", 1)]:
            lapel_pts = [
                (sx * 0.076, torso_front_y(sx * 0.076, 1.072, 0.013, body_w), 1.072, 0.90),
                (sx * 0.066, torso_front_y(sx * 0.066, 0.945, 0.015, body_w), 0.945, 1.15),
                (sx * 0.054, torso_front_y(sx * 0.054, 0.770, 0.014, body_w), 0.770, 0.95),
            ]
            make_curve_obj(f"Noragi_Lapel_{s}", lapel_pts, 0.014, mat_primary_matte, col_body, parent_obj=piv_torso)
            silk_pts = [
                (sx * 0.062, torso_front_y(sx * 0.062, 1.062, 0.014, body_w), 1.062, 0.85),
                (sx * 0.052, torso_front_y(sx * 0.052, 0.945, 0.016, body_w), 0.945, 1.05),
                (sx * 0.042, torso_front_y(sx * 0.042, 0.820, 0.015, body_w), 0.820, 0.80),
            ]
            make_curve_obj(f"Noragi_SilkTrim_{s}", silk_pts, 0.0085, mat_shu, col_body, parent_obj=piv_torso)
            # Cream Sashiko stitch dashes along shoulder/chest
            for k_s, sz_st in enumerate([0.99, 0.94, 0.89]):
                px = sx * (0.102 + 0.008 * k_s)
                add_prim("box", f"Sashiko_{s}_{k_s}", mat_shironeri, col_body, (px, torso_front_y(px, sz_st, 0.014, body_w), sz_st), (0, 0, sx * 0.25), scale=(0.005, 0.004, 0.020), parent_obj=piv_torso)
        # Loose chest himo tie (Shironeri)
        hy = torso_front_y(0.0, 0.920, 0.014, body_w)
        make_curve_obj("Noragi_HimoTie", [(-0.052, torso_front_y(-0.052, 0.925, 0.014, body_w), 0.925, 0.8), (0.0, hy - 0.005, 0.916, 1.0), (0.052, torso_front_y(0.052, 0.925, 0.014, body_w), 0.925, 0.8)], 0.005, mat_shironeri, col_body, parent_obj=piv_torso)

        # Layer 2: Thermal Mock-Neck collar + Shironeri Tenugui towel draped over shoulders
        make_armor_band("MockNeck_Collar", 1.055, 1.112, 0, 2 * math.pi, 0.006, 0.005, 0.006, mat_sumi, 36, 2, True, True)
        make_armor_band("Tenugui_Drape", 1.010, 1.068, 0.25, 2 * math.pi - 0.25, 0.016, 0.015, 0.006, mat_shironeri, 34, 2, False, True)
        for s, sx in [("L", -1), ("R", 1)]:
            t_pts = [
                (sx * 0.068, torso_front_y(sx * 0.068, 1.055, 0.018, body_w), 1.055, 1.0),
                (sx * 0.052, torso_front_y(sx * 0.052, 0.960, 0.019, body_w), 0.960, 1.05),
                (sx * 0.044, torso_front_y(sx * 0.044, 0.870, 0.018, body_w), 0.870, 0.95),
            ]
            make_curve_obj(f"Tenugui_Tail_{s}", t_pts, 0.014, mat_shironeri, col_body, outline=(0.004, 0.78), parent_obj=piv_torso)
            # Ai-iro geometric pattern block on tenugui tail
            add_prim("box", f"Tenugui_Pat_{s}", mat_primary, col_body, (sx * 0.048, torso_front_y(sx * 0.048, 0.905, 0.024, body_w), 0.905), scale=(0.018, 0.008, 0.018), parent_obj=piv_torso)

        # Layer 3: Toyohashi Maekake Apron (Kachi-iro) + double-wrapped Shironeri waist cords + front knot + kamon + pockets + omamori
        make_lower_shell("Hakama_Pelvis", 0.720, mat_kachi, 0.005, 0.002, False)
        make_armor_band("Maekake_Apron", 0.578, 0.790, -0.78, 0.78, 0.014, 0.013, 0.007, mat_kachi, 20, 4, False, True)
        # Double-wrapped thick Shironeri waist cords + front knot + hanging ends
        make_armor_band("Maekake_CordTop", 0.788, 0.812, 0, 2 * math.pi, 0.015, 0.015, 0.007, mat_shironeri, 40, 2, True, True)
        make_armor_band("Maekake_CordBot", 0.762, 0.786, 0, 2 * math.pi, 0.015, 0.015, 0.007, mat_shironeri, 40, 2, True, True)
        ky = torso_front_y(0.0, 0.785, 0.022, body_w)
        add_prim("sphere", "Maekake_Knot", mat_shironeri, col_body, (0.0, ky, 0.785), scale=(0.020, 0.014, 0.018), outline=(0.004, 0.78), parent_obj=piv_torso)
        for s, sx in [("L", -1), ("R", 1)]:
            k_pts = [(0.0, ky, 0.780, 0.90), (sx * 0.018, torso_front_y(sx * 0.018, 0.725, 0.020, body_w), 0.725, 0.95), (sx * 0.024, torso_front_y(sx * 0.024, 0.675, 0.018, body_w), 0.675, 0.55)]
            make_curve_obj(f"Maekake_CordEnd_{s}", k_pts, 0.007, mat_shironeri, col_body, outline=(0.003, 0.78), parent_obj=piv_torso)
        # Subtle white flame kamon emblem lower on apron hem (clean below cords)
        add_prim("torus", "Maekake_KamonRing", mat_shironeri, col_body, (0.0, torso_front_y(0.0, 0.625, 0.018, body_w), 0.625), (math.pi / 2, 0, 0), parent_obj=piv_torso, maj=0.022, min=0.004)
        add_prim("sphere", "Maekake_KamonFlame", mat_shironeri, col_body, (0.0, torso_front_y(0.0, 0.625, 0.018, body_w), 0.625), scale=(0.010, 0.005, 0.015), parent_obj=piv_torso)
        # Front pockets with bamboo brush + carving knife
        for s, sx in [("L", -1), ("R", 1)]:
            px_p = sx * 0.072
            py_p = torso_front_y(px_p, 0.680, 0.018, body_w)
            add_prim("box", f"Maekake_Pocket_{s}", mat_sumi, col_body, (px_p, py_p, 0.675), (0, 0, -sx * 0.28), scale=(0.048, 0.010, 0.056), parent_obj=piv_torso)
        # Bamboo calligraphy brush & wooden knife protruding cleanly from pockets
        add_prim("cyl", "Pocket_Brush", mat_bamboo, col_body, (0.078, torso_front_y(0.078, 0.715, 0.022, body_w), 0.720), (0, -0.18, 0), parent_obj=piv_torso, r=0.006, d=0.085, seg=10)
        add_prim("cyl", "Pocket_KnifeSheath", mat_bamboo, col_body, (-0.076, torso_front_y(-0.076, 0.712, 0.022, body_w), 0.715), (0, 0.22, 0), parent_obj=piv_torso, r=0.008, d=0.075, seg=10)
        # Left-hip Omamori charm (Shu-iro + Yamabuki gold) + mini wooden fox mask (omen)
        om_x, om_y = -0.182 * (body_w / 0.82), -0.015
        add_prim("box", "Omamori_Pouch", mat_shu, col_body, (om_x, om_y, 0.695), (0, 0.08, 0), scale=(0.024, 0.032, 0.048), outline=(0.005, 0.75), parent_obj=piv_torso)
        add_prim("torus", "Omamori_Cord", mat_gold_spirit, col_body, (om_x, om_y, 0.735), (0, math.pi / 2, 0), parent_obj=piv_torso, maj=0.022, min=0.004)
        add_prim("sphere", "Mini_Omen_Mask", mat_shironeri, col_body, (om_x - 0.010, om_y + 0.028, 0.715), scale=(0.016, 0.022, 0.024), outline=(0.004, 0.75), parent_obj=piv_torso)

    elif ot in ("spirit_sumi_robe", "spirit_futaai_robe"):
        # Flowing 2.5D spirit haori/robe + Shu-iro obi + Yamabuki gold ribbon trails
        make_lower_shell("Spirit_Skirt", 0.730, mat_primary_matte, 0.006, 0.002, False)
        make_armor_band("Spirit_Obi", 0.735, 0.810, 0, 2 * math.pi, 0.011, 0.011, 0.007, mat_shu, 40, 2, True, True)
        make_armor_band("Spirit_Collar", 1.020, 1.075, 0, 2 * math.pi, 0.008, 0.007, 0.006, mat_shironeri, 36, 2, True, True)
        for s, sx in [("L", -1), ("R", 1)]:
            lap_pts = [(sx * 0.082, torso_front_y(sx * 0.082, 1.060, 0.012, body_w), 1.060, 0.9), (sx * 0.028, torso_front_y(sx * 0.028, 0.915, 0.013, body_w), 0.915, 1.1), (0.0, torso_front_y(0.0, 0.815, 0.013, body_w), 0.815, 0.85)]
            make_curve_obj(f"Spirit_Lapel_{s}", lap_pts, 0.012, mat_gold_spirit, col_body, parent_obj=piv_torso)
        # Gold calligraphy ribbon around waist
        make_armor_band("Spirit_GoldCord", 0.768, 0.784, 0, 2 * math.pi, 0.014, 0.014, 0.005, mat_gold_spirit, 38, 2, True, False)

    elif ot == "samue_craft":
        # Grandfather: faded indigo samue + brown craft maekake apron
        make_lower_shell("Samue_Lower", 0.730, mat_primary_matte, 0.005, 0.002, False)
        make_armor_band("Samue_Maekake", 0.590, 0.790, -0.74, 0.74, 0.012, 0.011, 0.006, mat_secondary, 18, 3, False, True)
        make_armor_band("Samue_Belt", 0.770, 0.805, 0, 2 * math.pi, 0.013, 0.013, 0.006, mat_shironeri, 38, 2, True, True)
        for s, sx in [("L", -1), ("R", 1)]:
            lap = [(sx * 0.075, torso_front_y(sx * 0.075, 1.065, 0.011, body_w), 1.065, 0.9), (sx * 0.020, torso_front_y(sx * 0.020, 0.920, 0.012, body_w), 0.920, 1.05), (0.0, torso_front_y(0.0, 0.810, 0.012, body_w), 0.810, 0.8)]
            make_curve_obj(f"Samue_Collar_{s}", lap, 0.012, mat_shironeri, col_body, parent_obj=piv_torso)

    elif ot == "happi_izakaya":
        # Izakaya master: Ai-iro happi coat + Shironeri collar + short dark apron
        make_lower_shell("Happi_Lower", 0.730, mat_secondary, 0.005, 0.002, True)
        make_armor_band("Happi_Apron", 0.600, 0.780, -0.70, 0.70, 0.012, 0.011, 0.006, mat_kachi, 18, 3, False, True)
        make_armor_band("Happi_Belt", 0.768, 0.798, 0, 2 * math.pi, 0.013, 0.013, 0.006, mat_shu, 38, 2, True, True)
        for s, sx in [("L", -1), ("R", 1)]:
            lap = [(sx * 0.078, torso_front_y(sx * 0.078, 1.065, 0.012, body_w), 1.065, 0.95), (sx * 0.048, torso_front_y(sx * 0.048, 0.910, 0.013, body_w), 0.910, 1.05), (sx * 0.036, torso_front_y(sx * 0.036, 0.790, 0.012, body_w), 0.790, 0.85)]
            make_curve_obj(f"Happi_Collar_{s}", lap, 0.013, mat_shironeri, col_body, parent_obj=piv_torso)

    elif ot == "commuter_trench":
        # Commuter: twilight trench coat + shirt V + tie + belt
        make_lower_shell("Trench_Skirt", 0.720, mat_primary_matte, 0.006, 0.002, False)
        make_armor_band("Trench_ShirtV", 0.890, 1.075, -0.28, 0.28, 0.005, 0.005, 0.005, mat_shironeri, 12, 2, False, False)
        make_armor_band("Trench_Belt", 0.755, 0.788, 0, 2 * math.pi, 0.011, 0.011, 0.006, mat_secondary, 38, 2, True, True)
        add_prim("box", "Trench_Buckle", mat_bamboo, col_body, (0.0, torso_front_y(0.0, 0.772, 0.014, body_w), 0.772), scale=(0.034, 0.012, 0.026), parent_obj=piv_torso)
        add_prim("sphere", "Trench_TieKnot", mat_shu, col_body, (0, torso_front_y(0, 1.028, 0.011, body_w), 1.028), scale=(0.014, 0.008, 0.014), parent_obj=piv_torso)
        make_curve_obj("Trench_Tie", [(0, torso_front_y(0, 1.024, 0.010, body_w), 1.024, 0.85), (0, torso_front_y(0, 0.940, 0.011, body_w), 0.940, 1.1), (0, torso_front_y(0, 0.875, 0.010, body_w), 0.875, 0.6)], 0.009, mat_shu, col_body, parent_obj=piv_torso)
        for s, sx in [("L", -1), ("R", 1)]:
            lap = [(sx * 0.082, torso_front_y(sx * 0.082, 1.055, 0.011, body_w), 1.055, 1.0), (sx * 0.055, torso_front_y(sx * 0.055, 0.940, 0.012, body_w), 0.940, 1.1), (sx * 0.022, torso_front_y(sx * 0.022, 0.820, 0.010, body_w), 0.820, 0.8)]
            make_curve_obj(f"Trench_Lapel_{s}", lap, 0.013, mat_primary_matte, col_body, parent_obj=piv_torso)

    # ----------------------------------------------------------------
    # 5H. HERO PROPS (STANDALONE KYŌ-CHŌCHIN + GRIP POINTS, KITSUNEBI, FUDE, UCHIWA, KASA)
    # ----------------------------------------------------------------
    hp = cfg["handprop"]
    chochin_root = None
    chochin_hinge = None
    grip_L = None
    grip_R = None
    lantern_light = None
    chochin_body_mat = None
    lantern_meshes = []

    def build_kyo_chochin(center, is_lit=False):
        nonlocal chochin_root, chochin_hinge, grip_L, grip_R, lantern_light, chochin_body_mat
        # Bottom-origin Empty (min_z = 0.000 on Chochin_BotGawa bottom rim!)
        lan_root = bpy.data.objects.new(f"{pfx}KyoChochin_Root", None)
        lan_root.location = (center[0], center[1], center[2] - 0.128)
        col_limbs.objects.link(lan_root)
        _reg_obj(lan_root)
        chochin_root = lan_root

        body_mat = make_chochin_paper_mat(pfx + "Mat_Chochin_Paper", is_lit=is_lit)
        chochin_body_mat = body_mat
        ring_mat = mat_shu if is_lit else mat_sumi
        b1 = add_prim("cyl", "Chochin_Body", body_mat, col_limbs, (0, 0, 0.128), outline=(0.011, 0.74), parent_obj=lan_root, local_to_parent=True, r=0.092, d=0.220, seg=24)
        b2 = add_prim("cyl", "Chochin_TopGawa", ring_mat, col_limbs, (0, 0, 0.241), outline=(0.009, 0.74), parent_obj=lan_root, local_to_parent=True, r=0.078, d=0.026, seg=22)
        b3 = add_prim("cyl", "Chochin_BotGawa", ring_mat, col_limbs, (0, 0, 0.013), outline=(0.009, 0.74), parent_obj=lan_root, local_to_parent=True, r=0.078, d=0.026, seg=22)
        b4 = add_prim("torus", "Chochin_TrimT", mat_shu, col_limbs, (0, 0, 0.228), parent_obj=lan_root, local_to_parent=True, maj=0.088, min=0.006)
        b5 = add_prim("torus", "Chochin_TrimB", mat_shu, col_limbs, (0, 0, 0.026), parent_obj=lan_root, local_to_parent=True, maj=0.088, min=0.006)
        lantern_meshes.extend([b1, b2, b3, b4, b5])
        for r_idx, rz in enumerate([-0.068, -0.034, 0.0, 0.034, 0.068]):
            rb = add_prim("torus", f"Chochin_Rib_{r_idx}", mat_bamboo if not is_lit else mat_gold_spirit, col_limbs, (0, 0, 0.128 + rz), parent_obj=lan_root, local_to_parent=True, maj=0.0925, min=0.003)
            lantern_meshes.append(rb)
        c1 = add_prim("sphere", "Chochin_CrestBase", mat_ink, col_limbs, (0, -0.092, 0.120), scale=(0.028, 0.008, 0.038), parent_obj=lan_root, local_to_parent=True)
        c2 = add_prim("cone", "Chochin_CrestTip", mat_ink, col_limbs, (0, -0.092, 0.160), scale=(1.0, 0.35, 1.0), parent_obj=lan_root, local_to_parent=True, r1=0.022, r2=0.002, d=0.042, seg=12)
        lantern_meshes.extend([c1, c2])

        # Hinged bamboo hoop handle at top gawa rim (flops 2-3 frames after floor impact)
        hinge = bpy.data.objects.new(f"{pfx}Chochin_Hoop_Hinge", None)
        hinge.location = (0.0, 0.0, 0.252)
        hinge.parent = lan_root
        col_limbs.objects.link(hinge)
        _reg_obj(hinge)
        chochin_hinge = hinge
        hoop_pts = [(0.065 * math.cos(a), 0.0, 0.072 * math.sin(a), 1.0) for a in [i / 12.0 * math.pi for i in range(13)]]
        hp_obj = make_curve_obj("Chochin_Hoop", hoop_pts, 0.0065, mat_bamboo, col_limbs, outline=(0.004, 0.78), parent_obj=hinge, local_to_parent=True, force_mesh=True)
        lantern_meshes.append(hp_obj)

        # Strict Grip Points for Left & Right Hands
        gL = bpy.data.objects.new(f"{pfx}Grip_Point.L", None)
        gL.location = (-0.118, -0.005, 0.128)
        gL.parent = lan_root
        col_limbs.objects.link(gL)
        _reg_obj(gL)
        grip_L = gL

        gR = bpy.data.objects.new(f"{pfx}Grip_Point.R", None)
        gR.location = (0.118, -0.005, 0.128)
        gR.parent = lan_root
        col_limbs.objects.link(gR)
        _reg_obj(gR)
        grip_R = gR

        # Internal Lantern Light for impact flicker & glow
        ldata = bpy.data.lights.new(f"{pfx}Lantern_Flicker_L", type="POINT")
        ldata.color = (1.0, 0.62, 0.18)
        ldata.energy = 18.0 if is_lit else 0.0
        ldata.shadow_soft_size = 0.08
        lobj = bpy.data.objects.new(f"{pfx}Lantern_Flicker_Light", ldata)
        lobj.location = (0.0, -0.02, 0.128)
        lobj.parent = lan_root
        col_rig.objects.link(lobj)
        _reg_obj(lobj)
        lantern_light = lobj

    if hp == "kyo_chochin_unlit":
        build_kyo_chochin((0.0, -0.325, 0.840), is_lit=False)
    elif hp == "kyo_chochin_lit":
        build_kyo_chochin((0.0, -0.345, 0.890), is_lit=True)
    elif hp == "kitsunebi_lantern":
        wr_r = rest_arm["R"]["wr"]
        pp = make_pivot("KitsuneLantern_Pivot", wr_r, arm_obj)
        pp["_bone_parent"] = "Hand.R"
        make_curve_obj("SpiritPole", [(0.0, 0.05, -0.08, 0.9), (0.05, -0.08, 0.10, 1.0), (0.09, -0.22, 0.28, 0.85)], 0.008, mat_bamboo, col_limbs, outline=(0.004, 0.78), parent_obj=pp, local_to_parent=True)
        make_curve_obj("SpiritCord", [(0.09, -0.22, 0.28, 1.0), (0.09, -0.22, 0.16, 1.0)], 0.0035, mat_shu, col_limbs, parent_obj=pp, local_to_parent=True)
        add_prim("cyl", "Kitsunebi_Lantern", mat_kitsunebi, col_limbs, (0.09, -0.22, 0.06), outline=(0.009, 0.75), parent_obj=pp, local_to_parent=True, r=0.064, d=0.145, seg=20)
        add_prim("cyl", "Kitsunebi_CapT", mat_sumi, col_limbs, (0.09, -0.22, 0.136), parent_obj=pp, local_to_parent=True, r=0.056, d=0.016, seg=18)
        add_prim("cyl", "Kitsunebi_CapB", mat_sumi, col_limbs, (0.09, -0.22, -0.016), parent_obj=pp, local_to_parent=True, r=0.056, d=0.016, seg=18)
    elif hp == "kitsunebi_orb":
        wr_r = rest_arm["R"]["wr"]
        op = make_pivot("KitsunebiOrb_Pivot", (wr_r[0], wr_r[1] - 0.030, wr_r[2] + 0.075), arm_obj)
        op["_bone_parent"] = "Hand.R"
        add_prim("sphere", "Kitsunebi_Orb", mat_kitsunebi, col_limbs, (0, 0, 0), scale=(0.058, 0.058, 0.068), outline=(0.007, 0.75), parent_obj=op, local_to_parent=True)
        add_prim("torus", "Kitsunebi_OrbRing", mat_shu, col_limbs, (0, 0, 0), (0.5, 0.4, 0.0), parent_obj=op, local_to_parent=True, maj=0.074, min=0.005)
    elif hp == "fude_brush":
        wr_r = rest_arm["R"]["wr"]
        fp_p = make_pivot("Fude_Pivot", (wr_r[0], wr_r[1] - 0.025, wr_r[2] + 0.035), arm_obj)
        fp_p["_bone_parent"] = "Hand.R"
        fp_p.rotation_euler = (math.radians(-22), math.radians(10), 0.0)
        add_prim("cyl", "Fude_Shaft", mat_bamboo, col_limbs, (0, 0, 0.01), outline=(0.005, 0.78), parent_obj=fp_p, local_to_parent=True, r=0.009, d=0.220, seg=12)
        add_prim("cone", "Fude_Tip", mat_ink, col_limbs, (0, 0, 0.135), outline=(0.004, 0.78), parent_obj=fp_p, local_to_parent=True, r1=0.012, r2=0.001, d=0.042, seg=12)
    elif hp == "uchiwa_fan":
        wr_r = rest_arm["R"]["wr"]
        up = make_pivot("Uchiwa_Pivot", (wr_r[0], wr_r[1] - 0.035, wr_r[2] + 0.085), arm_obj)
        up["_bone_parent"] = "Hand.R"
        up.rotation_euler = (math.radians(-12), math.radians(-15), 0.0)
        add_prim("cyl", "Uchiwa_Handle", mat_bamboo, col_limbs, (0, 0, -0.07), outline=(0.005, 0.78), parent_obj=up, local_to_parent=True, r=0.008, d=0.110, seg=10)
        add_prim("cyl", "Uchiwa_Disc", mat_shironeri, col_limbs, (0, 0, 0.05), (math.pi / 2, 0, 0), scale=(1.0, 1.0, 1.12), outline=(0.008, 0.75), parent_obj=up, local_to_parent=True, r=0.088, d=0.010, seg=24)
        add_prim("sphere", "Uchiwa_Mark", mat_shu, col_limbs, (0, -0.006, 0.05), scale=(0.032, 0.005, 0.040), parent_obj=up, local_to_parent=True)
    elif hp == "vinyl_kasa":
        wr_r = rest_arm["R"]["wr"]
        wr_l = rest_arm["L"]["wr"]
        kp = make_pivot("Kasa_Pivot", (wr_r[0] + 0.04, wr_r[1], wr_r[2]), arm_obj)
        kp["_bone_parent"] = "Hand.R"
        kp.rotation_euler = (math.radians(6), math.radians(-14), 0.0)
        add_prim("cyl", "Kasa_Shaft", mat_shironeri, col_limbs, (0, 0, 0.36), outline=(0.004, 0.78), parent_obj=kp, local_to_parent=True, r=0.007, d=0.920, seg=10)
        add_prim("torus", "Kasa_JHandle", mat_shironeri, col_limbs, (0, 0.025, -0.095), (0, math.pi / 2, 0), outline=(0.004, 0.78), parent_obj=kp, local_to_parent=True, maj=0.026, min=0.007)
        add_prim("cone", "Kasa_Canopy", mat_vinyl_kasa, col_limbs, (0, 0, 0.78), outline=(0.008, 0.75), parent_obj=kp, local_to_parent=True, r1=0.350, r2=0.020, d=0.160, seg=12)
        add_prim("cyl", "Kasa_Tip", mat_sumi, col_limbs, (0, 0, 0.875), parent_obj=kp, local_to_parent=True, r=0.009, d=0.045, seg=10)
        bp = make_pivot("Briefcase_Pivot", (wr_l[0] - 0.02, wr_l[1], wr_l[2] - 0.085), arm_obj)
        bp["_bone_parent"] = "Hand.L"
        add_prim("box", "Briefcase_Body", mat_secondary, col_limbs, (0, 0, 0), scale=(0.068, 0.235, 0.165), outline=(0.009, 0.75), parent_obj=bp, local_to_parent=True)
        add_prim("torus", "Briefcase_Handle", mat_sumi, col_limbs, (0, 0, 0.092), (0, math.pi / 2, 0), parent_obj=bp, local_to_parent=True, maj=0.042, min=0.008)

    # Flowing gold/vermilion back spirit ribbons (kitsune cast -> skinned with torso!)
    if cfg.get("backprop") == "spirit_ribbon":
        for s, sg in [("L", -1), ("R", 1)]:
            rb_pts = [
                (sg * 0.08, 0.14, 0.94, 0.8),
                (sg * 0.18, 0.24, 0.82, 1.15),
                (sg * 0.24, 0.30, 0.64, 0.9),
                (sg * 0.16, 0.36, 0.44, 0.4),
            ]
            make_curve_obj(f"Spirit_BackRibbon_{s}", rb_pts, 0.015, mat_gold_spirit, col_back, outline=(0.005, 0.75), parent_obj=piv_torso, force_mesh=True)

    # Skin all Torso meshes & outlines & sleeveless outfits to Pelvis/Spine_1/Spine_2/Chest
    def _skin_torso_mesh(obj):
        if obj.type != "MESH":
            return
        # Analytical root-space transform relative to Armature at unit rest (safe even in excluded view-layer collections!)
        mw = piv_torso.matrix_basis @ obj.matrix_parent_inverse @ obj.matrix_basis
        if (mw.translation.length > 1e-6) or (mw.to_3x3() != Matrix.Identity(3)):
            obj.data.transform(mw)
        for bname in ("Pelvis", "Spine_1", "Spine_2", "Chest"):
            if bname not in obj.vertex_groups:
                obj.vertex_groups.new(name=bname)
        vg_p = obj.vertex_groups["Pelvis"]
        vg_s1 = obj.vertex_groups["Spine_1"]
        vg_s2 = obj.vertex_groups["Spine_2"]
        vg_ch = obj.vertex_groups["Chest"]
        for v in obj.data.vertices:
            z = v.co.z
            if z <= 0.68:
                vg_p.add([v.index], 1.0, "REPLACE")
            elif z < 0.76:
                u = 0.5 - 0.5 * math.cos(math.pi * (z - 0.68) / 0.08)
                vg_p.add([v.index], 1.0 - u, "REPLACE")
                vg_s1.add([v.index], u, "REPLACE")
            elif z <= 0.84:
                vg_s1.add([v.index], 1.0, "REPLACE")
            elif z < 0.92:
                u = 0.5 - 0.5 * math.cos(math.pi * (z - 0.84) / 0.08)
                vg_s1.add([v.index], 1.0 - u, "REPLACE")
                vg_s2.add([v.index], u, "REPLACE")
            elif z <= 0.99:
                vg_s2.add([v.index], 1.0, "REPLACE")
            elif z < 1.06:
                u = 0.5 - 0.5 * math.cos(math.pi * (z - 0.99) / 0.07)
                vg_s2.add([v.index], 1.0 - u, "REPLACE")
                vg_ch.add([v.index], u, "REPLACE")
            else:
                vg_ch.add([v.index], 1.0, "REPLACE")
        obj.parent = arm_obj
        obj.matrix_parent_inverse = Matrix.Identity(4)
        obj.location = (0.0, 0.0, 0.0)
        obj.rotation_euler = (0.0, 0.0, 0.0)
        obj.scale = (1.0, 1.0, 1.0)
        mod_a = obj.modifiers.new("Armature", "ARMATURE")
        mod_a.object = arm_obj
        mod_a.use_vertex_groups = True
        mod_a.use_deform_preserve_volume = True
        # Ensure Armature runs BEFORE Solidify outlines (no bpy.ops needed even in excluded view layer collections)
        if len(obj.modifiers) > 1:
            obj.modifiers.move(len(obj.modifiers) - 1, 0)

    for tobj in list(torso_skin_objs):
        _skin_torso_mesh(tobj)

    # Bake h_scale cleanly into bones, meshes, curves, and pivots BEFORE final placement so arm_obj.scale == (1,1,1)
    if abs(h_scale - 1.0) > 1e-6:
        bpy.context.view_layer.objects.active = arm_obj
        bpy.ops.object.mode_set(mode="EDIT")
        for eb in arm_data.edit_bones:
            eb.head = eb.head * h_scale
            eb.tail = eb.tail * h_scale
            eb.bbone_x *= h_scale
            eb.bbone_z *= h_scale
        bpy.ops.object.mode_set(mode="OBJECT")

        scaled_meshes = set()
        scaled_curves = set()
        for o in created_objs:
            if o is piv_torso:
                continue
            if o.type == "MESH" and o.data not in scaled_meshes:
                o.data.transform(Matrix.Scale(h_scale, 4))
                scaled_meshes.add(o.data)
            elif o.type == "CURVE" and o.data not in scaled_curves:
                for sp_c in o.data.splines:
                    for pt in sp_c.points:
                        pt.co.x *= h_scale; pt.co.y *= h_scale; pt.co.z *= h_scale
                    for bpt in sp_c.bezier_points:
                        bpt.co *= h_scale; bpt.handle_left *= h_scale; bpt.handle_right *= h_scale
                o.data.bevel_depth *= h_scale
                scaled_curves.add(o.data)
            for mod in o.modifiers:
                if mod.type == "SOLIDIFY":
                    mod.thickness *= h_scale
            if o.location.length > 0.0:
                o.location = o.location * h_scale
            if o.parent is not None and o.parent is not root and o.parent is not arm_obj:
                mpi = o.matrix_parent_inverse.copy()
                mpi.translation = mpi.translation * h_scale
                o.matrix_parent_inverse = mpi

    # Re-apply exact BONE parenting for Head, Hand Spheres, Footwear & Hand Props cleanly at baked rest scale
    def _bind_bone_parent(obj, bone_name):
        bpy.context.view_layer.update()
        pbone = arm_obj.pose.bones[bone_name]
        bone_tip_mat = arm_obj.matrix_world @ pbone.matrix @ Matrix.Translation((0.0, pbone.bone.length, 0.0))
        obj.parent = arm_obj
        obj.parent_type = "BONE"
        obj.parent_bone = bone_name
        obj.matrix_parent_inverse = bone_tip_mat.inverted()

    piv_head.parent = arm_obj
    bpy.context.view_layer.update()
    _bind_bone_parent(piv_head, "Head")

    for o in created_objs:
        bp = o.get("_bone_parent")
        if bp:
            _bind_bone_parent(o, bp)

    # Register character meshes in GP_Outline_Targets (excluding Stick_Arm/Leg to prevent double outlines)
    col_gp_targets = cols.get("GP_Outline_Targets") or bpy.data.collections.get("GP_Outline_Targets")
    _gp_include_tokens = (
        "NG_Head", "NG_Hair", "WolfBang_", "WolfSide_", "WolfNape_", "KMask_", "Hachimaki_",
        "Torso_Base", "Noragi_Body", "MockNeck_Collar", "Tenugui_Drape", "Hakama_Pelvis",
        "Maekake_Apron", "Maekake_CordTop", "Maekake_CordBot", "Spirit_Skirt", "Spirit_Obi",
        "Spirit_Collar", "Samue_", "Happi_", "Trench_", "Hand_Sphere_",
        "TabiHeel_", "TabiBigToe_", "TabiOtherToes_", "TabiToe_", "GetaSole_", "GetaStrap_",
        "DressShoe_", "DressSole_",
    )
    for o in created_objs:
        if o.type != "MESH":
            continue
        if o.name.startswith(pfx + "Stick_Arm_") or o.name.startswith(pfx + "Stick_Leg_"):
            o.lineart.usage = "EXCLUDE"
            if col_gp_targets and o.name in col_gp_targets.objects:
                col_gp_targets.objects.unlink(o)
        elif any(tok in o.name for tok in _gp_include_tokens) and not o.name.endswith(("_Outline", "_Holdout", "_Seam", "_WaistSeam")):
            o.lineart.usage = "INCLUDE"
            if col_gp_targets and o.name not in col_gp_targets.objects:
                col_gp_targets.objects.link(o)

    # Apply preset hand IK target pose in Pose Mode (matches character preset cleanly while keeping rest Armature neutral A-pose!)
    bpy.context.view_layer.update()
    for s in ("L", "R"):
        target_wr = Vector(pose[f"hand{s}"]) * h_scale
        rest_wr = Vector(rest_arm[s]["wr"]) * h_scale
        pb[f"IK_Hand.{s}"].location = Vector((target_wr.x - rest_wr.x, -(target_wr.y - rest_wr.y), -(target_wr.z - rest_wr.z)))
        #Wait: map arm_obj-space offset to IK_Hand rest bone local frame cleanly via matrix math!
        rest_m = pb[f"IK_Hand.{s}"].bone.matrix_local
        pb[f"IK_Hand.{s}"].location = (rest_m.to_3x3().inverted()) @ (target_wr - rest_wr)
        # Subtle elbow pole tweak per preset
        target_el = Vector(pose[f"elbow{s}"]) * h_scale
        pole_goal = target_el + (target_el - (Vector(pose[f"shoulder{s}"]) * h_scale).lerp(target_wr, 0.5)).normalized() * (0.35 * h_scale)
        rest_pm = pb[f"Pole_Elbow.{s}"].bone.matrix_local
        pb[f"Pole_Elbow.{s}"].location = (rest_pm.to_3x3().inverted()) @ (pole_goal - Vector(rest_arm[s]["pole"]) * h_scale)

    # Place Character_25D_Root in world space (arm_obj.scale == (1,1,1))
    root.scale = (1.0, 1.0, 1.0)
    root.rotation_euler = (0.0, 0.0, rot_z)
    root.location = location
    bpy.context.view_layer.update()

    # If Kyo-Chochin is present, attach it cleanly in world space + bind CHILD_OF constraints
    chochin_con_chest = None
    grip_cons = {}
    if chochin_root is not None:
        bpy.context.view_layer.update()
        # Attach KyoChochin_Root to Chest via CHILD_OF (inverse_matrix maps Chest -> root frame so local offset works cleanly!)
        cc = chochin_root.constraints.new("CHILD_OF")
        cc.name = "Follow_Chest"
        cc.target = arm_obj
        cc.subtarget = "Chest"
        p_ch = pb["Chest"]
        ch_w = arm_obj.matrix_world @ p_ch.matrix
        cc.inverse_matrix = ch_w.inverted() @ root.matrix_world

        # Attach IK_Hand.L & IK_Hand.R to Grip_Point.L & Grip_Point.R via CHILD_OF (<0.015m strict lock)
        for s, g_pt in [("L", grip_L), ("R", grip_R)]:
            c_gp = pb[f"IK_Hand.{s}"].constraints.new("CHILD_OF")
            c_gp.name = f"Grip_Chochin_{s}"
            c_gp.target = g_pt
            c_gp.inverse_matrix = pb[f"IK_Hand.{s}"].bone.matrix_local.inverted()
            # Zero IK_Hand local location while CHILD_OF is active so bone head sits directly on Grip_Point!
            pb[f"IK_Hand.{s}"].location = (0.0, 0.0, 0.0)
            grip_cons[s] = c_gp
        chochin_con_chest = cc
        bpy.context.view_layer.update()

    return {
        "root": root,
        "armature": arm_obj,
        "cfg": cfg,
        "h_scale": h_scale,
        "rest_arm": rest_arm,
        "rest_leg": rest_leg,
        "piv_torso": piv_torso,
        "piv_head": piv_head,
        "piv_browL": piv_browL,
        "piv_browR": piv_browR,
        "piv_eyeL": piv_eyeL,
        "piv_eyeR": piv_eyeR,
        "piv_gaze": piv_gaze,
        "piv_pupilL": piv_pupilL,
        "piv_pupilR": piv_pupilR,
        "piv_mouth": piv_mouth,
        "eye_open_objs": eye_open_objs,
        "eye_blink_objs": eye_blink_objs,
        "viseme_groups": viseme_groups,
        "hand_spheres": hand_sphere_objs,
        "foot_meshes": foot_meshes,
        "chochin_root": chochin_root,
        "chochin_hinge": chochin_hinge,
        "grip_L": grip_L,
        "grip_R": grip_R,
        "lantern_light": lantern_light,
        "lantern_body_mat": chochin_body_mat,
        "lantern_meshes": lantern_meshes,
        "chochin_chest_con": chochin_con_chest,
        "grip_cons": grip_cons,
    }


# ====================================================================
# 6. LIVE NATURAL FACE & BODY ANIMATION (24 FPS ON-TWOS / BEZIER)
# ====================================================================
def _text_to_visemes(text):
    if not text:
        return ["rest"]
    vis = []
    for ch in text.lower():
        if ch in "ao":
            vis.append("ah")
        elif ch in "ei":
            vis.append("ee")
        elif ch in "u":
            vis.append("oh")
        elif ch in "fvbm":
            vis.append("fv")
        elif ch.isalpha():
            vis.append("closed")
    return vis or ["rest"]


def _set_const_vis(obj, frame, hide):
    obj.hide_viewport = hide
    obj.hide_render = hide
    obj.keyframe_insert("hide_viewport", frame=frame)
    obj.keyframe_insert("hide_render", frame=frame)
    if obj.animation_data and obj.animation_data.action:
        for fc in obj.animation_data.action.fcurves:
            for kp in fc.keyframe_points:
                kp.interpolation = "CONSTANT"


def apply_natural_face_anim(rig, frame_start=1, frame_end=48, talking=False, text=None, seed_offset=0.0):
    """Natural 4-frame eye blinks (0.5-2.3s), gaze tracking, subtle brow motion & lip-sync visemes."""
    vis_seq = _text_to_visemes(text or rig["cfg"].get("dialogueText", ""))
    piv_gaze = rig["piv_gaze"]
    piv_browL, piv_browR = rig["piv_browL"], rig["piv_browR"]
    base_bL, base_bR = piv_browL.location.copy(), piv_browR.location.copy()

    for f in range(frame_start, frame_end + 1):
        t = (f - frame_start) / 24.0 + seed_offset
        blink = (f % 36) in (14, 15, 16, 17)
        for o in rig["eye_open_objs"]:
            _set_const_vis(o, f, blink)
        for o in rig["eye_blink_objs"]:
            _set_const_vis(o, f, not blink)

        vis_active = "rest"
        if talking and vis_seq:
            vis_active = vis_seq[(f // 3) % len(vis_seq)]
        for vid, objs in rig["viseme_groups"].items():
            show = (vid == vis_active)
            for o in objs:
                _set_const_vis(o, f, not show)

        if f % 2 == 1:
            piv_gaze.location = Vector((0.008 * math.sin(t * 1.4), 0.0, 0.004 * math.cos(t * 1.1)))
            piv_gaze.keyframe_insert("location", frame=f)
            amp = 1.0 if talking else 0.3
            piv_browL.location = base_bL + Vector((0, 0, 0.003 * math.sin(t * 1.8) * amp))
            piv_browR.location = base_bR + Vector((0, 0, 0.003 * math.cos(t * 1.6) * amp))
            piv_browL.keyframe_insert("location", frame=f)
            piv_browR.keyframe_insert("location", frame=f)


def set_pose_bone_world_pos(arm_obj, bone_name, world_pos):
    """Set IK/target PoseBone location so its head sits at exact world_pos (respecting rest orientation)."""
    pb = arm_obj.pose.bones[bone_name]
    local_arm_target = arm_obj.matrix_world.inverted() @ Vector(world_pos)
    rest_head = pb.bone.matrix_local.translation
    pb.location = pb.bone.matrix_local.to_3x3().inverted() @ (local_arm_target - rest_head)


def set_armature_bezier_fcurves(arm_obj):
    """Ensure every F-Curve on character armature uses BEZIER (Ease-In / Ease-Out), NEVER LINEAR."""
    if not arm_obj or not arm_obj.animation_data or not arm_obj.animation_data.action:
        return
    for fc in arm_obj.animation_data.action.fcurves:
        for kp in fc.keyframe_points:
            if kp.interpolation == "LINEAR" or kp.interpolation == "CONSTANT":
                kp.interpolation = "BEZIER"
                kp.handle_left_type = "AUTO_CLAMPED"
                kp.handle_right_type = "AUTO_CLAMPED"


def clamp_meshes_world_min_z(root_obj, mesh_objs, floor_z):
    """Compute world_min_z of evaluated meshes and shift root_obj upward if below floor_z."""
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    min_z = 1e9
    for o in mesh_objs:
        eo = o.evaluated_get(dg)
        mw = eo.matrix_world
        for v in eo.data.vertices:
            wz = (mw @ Vector(v.co)).z
            if wz < min_z:
                min_z = wz
    if min_z < floor_z:
        root_obj.location.z += (floor_z - min_z)
        bpy.context.view_layer.update()
    return max(min_z, floor_z)


def bind_ik_hands_to_world_target(rig, target_L, target_R=None, con_name="Rope_Grip", fade_in=None):
    """Attach IK_Hand.L/.R via CHILD_OF to target_L/R (<0.001 m lock) with optional influence keyframing."""
    if target_R is None:
        target_R = target_L
    arm_obj = rig["armature"]
    pb = arm_obj.pose.bones
    cons = {}
    for s, tgt in [("L", target_L), ("R", target_R)]:
        bname = f"IK_Hand.{s}"
        # Mute Chochin constraints if present so rope grip takes clean ownership
        for cname_old in list(pb[bname].constraints.keys()):
            if cname_old.startswith("Grip_Chochin"):
                pb[bname].constraints[cname_old].influence = 0.0
        c = pb[bname].constraints.get(f"{con_name}_{s}") or pb[bname].constraints.new("CHILD_OF")
        c.name = f"{con_name}_{s}"
        c.target = tgt
        c.inverse_matrix = pb[bname].bone.matrix_local.inverted()
        pb[bname].location = (0.0, 0.0, 0.0)
        pb[bname].rotation_euler = (0.0, 0.0, 0.0)
        if fade_in is not None:
            f0, f1 = fade_in
            c.influence = 0.0
            c.keyframe_insert("influence", frame=f0)
            c.influence = 1.0
            c.keyframe_insert("influence", frame=f1)
        else:
            c.influence = 1.0
        cons[s] = c
    bpy.context.view_layer.update()
    return cons


def apply_natural_body_anim(rig, mode="run", frame_start=1, frame_end=48, on_twos=False):
    """Organic 4-phase Armature walk/run cycle with BEZIER curves, 3-5% Pelvis bounce, ±6 deg Chest counter-rotation, Foot Roll & head follow-through."""
    arm_obj = rig["armature"]
    pb = arm_obj.pose.bones
    hs = rig.get("h_scale", 1.0)
    is_run = (mode == "run")
    fps = 24.0
    step = 2 if is_run else 3
    leg_len = 0.55 * hs
    bounce_amp = (0.048 if is_run else 0.036) * leg_len

    for f in range(frame_start, frame_end + 1, step):
        t = (f - frame_start) / fps
        ph = t * (8.2 if is_run else 5.4)

        # Pelvis 3-5% bounce (local Y = world +Z!) + lateral shift (local X)
        pelv_z = -bounce_amp * (0.5 - 0.5 * math.cos(2.0 * ph)) + (0.015 * hs * max(0.0, math.sin(2.0 * ph - 0.8)) if is_run else 0.0)
        pelv_x = (0.016 if is_run else 0.012) * hs * math.sin(ph)
        pb["Pelvis"].location = (pelv_x, pelv_z, 0.0)
        pb["Pelvis"].rotation_euler = (0.0, 0.045 * math.sin(ph), 0.025 * math.sin(ph))
        pb["Pelvis"].keyframe_insert("location", frame=f)
        pb["Pelvis"].keyframe_insert("rotation_euler", frame=f)

        # Chest ±6 deg vertical yaw counter-rotation (local Y = world +Z!) + forward lean (local X) + tilt (local Z)
        pb["Spine_1"].rotation_euler = (0.05 if is_run else 0.02, -0.052 * math.sin(ph), 0.015 * math.sin(ph))
        pb["Spine_2"].rotation_euler = (0.06 if is_run else 0.025, -0.052 * math.sin(ph), 0.015 * math.sin(ph))
        pb["Chest"].rotation_euler = (0.02, math.radians(-6.0 if not is_run else -8.0) * math.sin(ph), 0.018 * math.sin(ph))
        for bname in ("Spine_1", "Spine_2", "Chest"):
            pb[bname].keyframe_insert("rotation_euler", frame=f)

        # Head follow-through (~2-3 frames lagging behind chest)
        ph_lag = ph - 0.55
        pb["Head"].rotation_euler = (-0.04 if is_run else -0.02, 0.045 * math.sin(ph_lag), 0.02 * math.cos(ph_lag))
        pb["Head"].keyframe_insert("rotation_euler", frame=f)

        # 4-phase IK Foot Roll + step lift (strictly world_min_z >= floor_z)
        for side_idx, s in enumerate(["L", "R"]):
            p_leg = ph + (0.0 if side_idx == 0 else math.pi)
            y_sw = (-0.18 if is_run else -0.12) * hs * math.sin(p_leg)
            lift = (0.11 if is_run else 0.065) * hs * max(0.0, -math.cos(p_leg)) ** 1.15
            pb[f"IK_Foot.{s}"].location = (0.0, -y_sw, lift)
            # Heel-strike lifts toe (+X around heel_piv in -X bone axis); Push-off lifts heel (-X around ball_piv)
            heel_x =  math.radians(14.0) * max(0.0, -math.sin(p_leg + 0.4))
            roll_x = -math.radians(22.0) * max(0.0,  math.sin(p_leg - 0.6))
            pb[f"Foot_Heel.{s}"].rotation_euler = (heel_x, 0.0, 0.0)
            pb[f"Foot_Roll.{s}"].rotation_euler = (roll_x, 0.0, 0.0)
            pb[f"IK_Foot.{s}"].keyframe_insert("location", frame=f)
            pb[f"Foot_Heel.{s}"].keyframe_insert("rotation_euler", frame=f)
            pb[f"Foot_Roll.{s}"].keyframe_insert("rotation_euler", frame=f)

    set_armature_bezier_fcurves(arm_obj)


# ====================================================================
# 7. STUDIO SCENE, 4-LAYER COMPOSITOR & CYCLES CEL WRAPPER
# ====================================================================
def setup_4layer_3d_compositor(scene, env_collections=None, composite_env_pass=False):
    """4-View-Layer 2.5D Compositor: VL_Body -> VL_Torso_Outline -> VL_Limbs_And_Back -> VL_Head."""
    ensure_collections(scene)
    scene.render.film_transparent = True
    env_names = [c.name if hasattr(c, "name") else str(c) for c in (env_collections or [])]

    def _get_or_create_vl(name, use_first=False):
        vl = scene.view_layers.get(name)
        if vl:
            return vl
        if use_first and len(scene.view_layers) > 0:
            scene.view_layers[0].name = name
            return scene.view_layers[0]
        return scene.view_layers.new(name=name)

    vl_body = _get_or_create_vl("VL_Body", use_first=True)
    vl_out = _get_or_create_vl("VL_Torso_Outline")
    vl_limbs = _get_or_create_vl("VL_Limbs_And_Back")
    vl_head = _get_or_create_vl("VL_Head")
    keep_names = {"VL_Body", "VL_Torso_Outline", "VL_Limbs_And_Back", "VL_Head"}
    for vl in list(scene.view_layers):
        if vl.name not in keep_names:
            scene.view_layers.remove(vl)
    for vl in (vl_body, vl_out, vl_limbs, vl_head):
        vl.use_pass_z = True

    def set_flags(vl, cname, ex=False, ho=False, ind=False):
        def _apply(lc):
            lc.exclude = ex
            if hasattr(lc, "holdout"):
                lc.holdout = ho
            if hasattr(lc, "indirect_only"):
                lc.indirect_only = ind
            for child in lc.children:
                _apply(child)
        for lc in vl.layer_collection.children:
            if lc.name == cname:
                _apply(lc)

    vl_body.use_pass_environment = bool(composite_env_pass)
    for c in ["Col_Rig_And_Lights", "Col_Body_And_Floor"] + env_names:
        set_flags(vl_body, c, False, False, False)
    for c in ["Col_Back_Props", "Col_Limbs_And_Props", "Col_Head"]:
        set_flags(vl_body, c, False, False, True)
    for c in ["Col_Torso_Outline", "Col_Torso_Holdout", "Col_Torso_Outline_Holdout", "GP_Outline_Targets"]:
        set_flags(vl_body, c, True, False, False)

    for c in ["Col_Rig_And_Lights", "Col_Torso_Outline"]:
        set_flags(vl_out, c, False, False)
    set_flags(vl_out, "Col_Body_And_Floor", False, True)
    set_flags(vl_out, "Col_Torso_Holdout", False, True)
    for c in env_names:
        set_flags(vl_out, c, False, True)
    for c in ["Col_Torso_Outline_Holdout", "Col_Back_Props", "Col_Limbs_And_Props", "Col_Head", "GP_Outline_Targets"]:
        set_flags(vl_out, c, True, False)

    for c in ["Col_Rig_And_Lights", "Col_Back_Props", "Col_Limbs_And_Props"]:
        set_flags(vl_limbs, c, False, False)
    set_flags(vl_limbs, "Col_Torso_Holdout", False, True)
    set_flags(vl_limbs, "Col_Torso_Outline_Holdout", False, True)
    for c in env_names:
        set_flags(vl_limbs, c, False, True)
    for c in ["Col_Body_And_Floor", "Col_Torso_Outline", "Col_Head", "GP_Outline_Targets"]:
        set_flags(vl_limbs, c, True, False)

    for c in ["Col_Rig_And_Lights", "Col_Head"]:
        set_flags(vl_head, c, False, False)
    set_flags(vl_head, "Col_Limbs_And_Props", False, True)
    set_flags(vl_head, "Col_Back_Props", False, True)
    for c in env_names:
        set_flags(vl_head, c, False, True)
    for c in ["Col_Body_And_Floor", "Col_Torso_Outline", "Col_Torso_Holdout", "Col_Torso_Outline_Holdout", "GP_Outline_Targets"]:
        set_flags(vl_head, c, True, False)

    scene.use_nodes = True
    cn, cl = scene.node_tree.nodes, scene.node_tree.links
    cn.clear()
    r1 = cn.new("CompositorNodeRLayers"); r1.scene = scene; r1.layer = vl_body.name
    r2 = cn.new("CompositorNodeRLayers"); r2.scene = scene; r2.layer = vl_out.name
    r3 = cn.new("CompositorNodeRLayers"); r3.scene = scene; r3.layer = vl_limbs.name
    r4 = cn.new("CompositorNodeRLayers"); r4.scene = scene; r4.layer = vl_head.name
    a1, a2, a3, co = cn.new("CompositorNodeAlphaOver"), cn.new("CompositorNodeAlphaOver"), cn.new("CompositorNodeAlphaOver"), cn.new("CompositorNodeComposite")
    if composite_env_pass:
        a0 = cn.new("CompositorNodeAlphaOver")
        cl.new(r1.outputs["Env"], a0.inputs[1]); cl.new(r1.outputs["Image"], a0.inputs[2])
        cl.new(a0.outputs["Image"], a1.inputs[1])
    else:
        cl.new(r1.outputs["Image"], a1.inputs[1])
    cl.new(r2.outputs["Image"], a1.inputs[2])
    cl.new(a1.outputs["Image"], a2.inputs[1]); cl.new(r3.outputs["Image"], a2.inputs[2])
    cl.new(a2.outputs["Image"], a3.inputs[1]); cl.new(r4.outputs["Image"], a3.inputs[2])
    cl.new(a3.outputs["Image"], co.inputs["Image"])


def reset_studio_scene(res_x=720, res_y=960, bg_hex="#7A768C", floor_radius=6.0):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    try:
        scene.render.engine = "BLENDER_EEVEE_NEXT"
    except Exception:
        scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = res_x
    scene.render.resolution_y = res_y
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.film_transparent = True
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "None"

    world = bpy.data.worlds.new("StudioWorld_Omagatoki")
    scene.world = world
    world.use_nodes = True
    wn, wl = world.node_tree.nodes, world.node_tree.links
    wn.clear()
    w_out = wn.new("ShaderNodeOutputWorld")
    w_bg = wn.new("ShaderNodeBackground")
    w_bg.inputs["Color"].default_value = (0.0, 0.0, 0.0, 1.0)
    w_bg.inputs["Strength"].default_value = 0.0
    wl.new(w_bg.outputs["Background"], w_out.inputs["Surface"])

    cols = ensure_collections(scene)
    col_body, col_rig = cols["Col_Body_And_Floor"], cols["Col_Rig_And_Lights"]

    bpy.ops.mesh.primitive_uv_sphere_add(segments=24, ring_count=16, radius=28.0, location=(0, 0, 1.0))
    dome = bpy.context.active_object
    dome.name = "Studio_Backdrop"
    dome.data.materials.append(make_flat_mat("Mat_BG", bg_hex))
    dome.visible_shadow = False; dome.visible_diffuse = False; dome.visible_glossy = False
    move_to_col(dome, col_body)

    bpy.ops.mesh.primitive_cylinder_add(vertices=48, radius=floor_radius, depth=0.05, location=(0, 0, -0.025))
    fl = bpy.context.active_object
    fl.name = "Studio_Floor"
    fl.data.materials.append(make_crisp_cel_mat("Mat_Floor", "#4B4854", hex_shadow="#302D38", no_hi=True, isolated_2d=True))
    move_to_col(fl, col_body)

    setup_4layer_3d_compositor(scene)
    return scene, cols, col_rig


def add_camera_and_sun(scene, col_rig, pivot_loc=(0, 0, 0.90), cam_dist=3.35, lens=50.0, light_angle=-32):
    pivot = bpy.data.objects.new("Turnaround_Pivot", None)
    pivot.location = pivot_loc
    col_rig.objects.link(pivot)
    bpy.ops.object.camera_add(location=(pivot_loc[0], pivot_loc[1] - cam_dist, pivot_loc[2]), rotation=(math.radians(90), 0, 0))
    cam = bpy.context.active_object
    cam.data.lens = lens
    cam.data.sensor_fit = "VERTICAL"
    cam.data.sensor_height = 36.0
    cam.parent = pivot
    cam.matrix_parent_inverse = pivot.matrix_world.inverted()
    move_to_col(cam, col_rig)
    scene.camera = cam

    bpy.ops.object.light_add(type="SUN", location=(-2.0, -2.5, 3.0), rotation=(math.radians(52), math.radians(6), math.radians(light_angle)))
    sun = bpy.context.active_object
    sun.data.energy = 3.1416
    sun.data.angle = math.radians(0.6)
    sun.parent = pivot
    sun.matrix_parent_inverse = pivot.matrix_world.inverted()
    move_to_col(sun, col_rig)
    return pivot, sun


def convert_materials_for_cycles_cel(scene):
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 8
    scene.cycles.use_adaptive_sampling = False
    scene.cycles.use_denoising = False
    scene.cycles.max_bounces = 2
    scene.cycles.transparent_max_bounces = 16
    scene.render.film_transparent = True

    for mat in bpy.data.materials:
        if not mat.use_nodes or not mat.node_tree:
            continue
        n, l = mat.node_tree.nodes, mat.node_tree.links
        if mat.use_backface_culling and not mat.get("_cycles_bf_wrapped"):
            out_node = next((nd for nd in n if nd.type == "OUTPUT_MATERIAL"), None)
            if out_node and out_node.inputs["Surface"].is_linked:
                orig_sock = out_node.inputs["Surface"].links[0].from_socket
                geo = n.new("ShaderNodeNewGeometry")
                lp = n.new("ShaderNodeLightPath")
                inv_bf = n.new("ShaderNodeMath"); inv_bf.operation = "SUBTRACT"; inv_bf.inputs[0].default_value = 1.0
                l.new(geo.outputs["Backfacing"], inv_bf.inputs[1])
                ink_mask = n.new("ShaderNodeMath"); ink_mask.operation = "MULTIPLY"
                l.new(lp.outputs["Is Camera Ray"], ink_mask.inputs[0])
                l.new(inv_bf.outputs["Value"], ink_mask.inputs[1])
                ink_bin = n.new("ShaderNodeMath"); ink_bin.operation = "GREATER_THAN"; ink_bin.inputs[1].default_value = 0.5
                l.new(ink_mask.outputs["Value"], ink_bin.inputs[0])
                transp = n.new("ShaderNodeBsdfTransparent")
                mix_sh = n.new("ShaderNodeMixShader")
                l.new(ink_bin.outputs["Value"], mix_sh.inputs["Fac"])
                l.new(transp.outputs["BSDF"], mix_sh.inputs[1])
                l.new(orig_sock, mix_sh.inputs[2])
                l.new(mix_sh.outputs["Shader"], out_node.inputs["Surface"])
                mat["_cycles_bf_wrapped"] = True


def save_concat_png(paths, out_path, axis=1):
    imgs = []
    for p in paths:
        im = bpy.data.images.load(p)
        im.colorspace_settings.name = "Non-Color"
        w, h = im.size
        arr = np.empty(w * h * 4, dtype=np.float32)
        im.pixels.foreach_get(arr)
        imgs.append(arr.reshape((h, w, 4)))
        bpy.data.images.remove(im)
    combined = np.concatenate(imgs, axis=axis)
    ch, cw, _ = combined.shape
    si = bpy.data.images.new("Combined_Out", width=cw, height=ch, alpha=True)
    si.colorspace_settings.name = "Non-Color"
    si.pixels.foreach_set(combined.ravel())
    si.filepath_raw = out_path
    si.file_format = "PNG"
    si.save()
    bpy.data.images.remove(si)


# ====================================================================
# 8. EXPORT PRESETS, TURNAROUNDS, LINEUP, SECONDARY & STRESS TEST
# ====================================================================
def export_json_presets(base_dir):
    preset_dir = os.path.join(base_dir, "presets")
    os.makedirs(preset_dir, exist_ok=True)
    all_out = {}
    for key in ALL_CAST_ORDER:
        cfg = dict(CHARACTER_PRESETS[key])
        cfg["activeCastId"] = key
        all_out[key] = cfg
        with open(os.path.join(preset_dir, f"{key}.json"), "w", encoding="utf-8") as f:
            json.dump(cfg, f, indent=2)
    with open(os.path.join(preset_dir, "omagatoki_cast.json"), "w", encoding="utf-8") as f:
        json.dump(all_out, f, indent=2)
    print("Exported JSON presets to:", preset_dir)


def render_individual_turnarounds(base_dir, engine="cycles_cpu"):
    blend_dir = os.path.join(base_dir, "blend")
    render_dir = os.path.join(base_dir, "renders")
    os.makedirs(blend_dir, exist_ok=True); os.makedirs(render_dir, exist_ok=True)

    front_paths = []
    for key in MAIN_CAST_ORDER:
        bg_hex = "#3E3B52" if key in ("renji_lit", "kitsune_leader", "kitsune_attendant") else "#7A768C"
        scene, cols, col_rig = reset_studio_scene(res_x=720, res_y=960, bg_hex=bg_hex)
        cfg = CHARACTER_PRESETS[key]
        h_scale = cfg["heightCm"] / 170.0
        build_character(key, collections=cols)
        pivot, _ = add_camera_and_sun(scene, col_rig, pivot_loc=(0, 0, 0.94 * h_scale), cam_dist=3.65 * (0.25 + 0.75 * h_scale), light_angle=cfg["lightAngle"])

        blend_path = os.path.join(blend_dir, f"char_{key}.blend")
        bpy.ops.wm.save_as_mainfile(filepath=blend_path)
        print("Saved blend:", blend_path)

        if engine == "cycles_cpu":
            convert_materials_for_cycles_cel(scene)

        view_paths = []
        for f_idx, deg, tag in [(1, 0.0, "front"), (2, 90.0, "side"), (3, 180.0, "back")]:
            scene.frame_set(f_idx)
            pivot.rotation_euler = (0, 0, math.radians(deg))
            fp = os.path.join(render_dir, f"_tmp_{key}_{tag}.png")
            scene.render.filepath = fp
            bpy.ops.render.render(write_still=True)
            view_paths.append(fp)
            if tag == "front":
                front_fp = os.path.join(render_dir, f"front_{key}.png")
                if os.path.exists(front_fp):
                    os.remove(front_fp)
                os.replace(fp, front_fp)
                view_paths[-1] = front_fp
                front_paths.append(front_fp)

        sheet_path = os.path.join(render_dir, f"turnaround_{key}.png")
        save_concat_png(view_paths, sheet_path, axis=1)
        print("Rendered turnaround:", sheet_path)
        for vp in view_paths[1:]:
            if os.path.exists(vp):
                os.remove(vp)

    top_row = os.path.join(render_dir, "_tmp_row_top.png")
    bot_row = os.path.join(render_dir, "_tmp_row_bot.png")
    save_concat_png(front_paths[0:2], top_row, axis=1)
    save_concat_png(front_paths[2:4], bot_row, axis=1)
    grid_path = os.path.join(render_dir, "cast_evaluation_grid.png")
    save_concat_png([bot_row, top_row], grid_path, axis=0)
    print("Saved evaluation grid:", grid_path)
    for tmp in [top_row, bot_row] + front_paths:
        if os.path.exists(tmp):
            os.remove(tmp)


def render_scale_lineup(base_dir, engine="cycles_cpu"):
    blend_dir = os.path.join(base_dir, "blend")
    render_dir = os.path.join(base_dir, "renders")
    os.makedirs(blend_dir, exist_ok=True); os.makedirs(render_dir, exist_ok=True)

    scene, cols, col_rig = reset_studio_scene(res_x=1920, res_y=1080, bg_hex="#6E6A82", floor_radius=9.0)
    col_body = cols["Col_Body_And_Floor"]

    x_positions = [-1.65, -0.55, 0.55, 1.65]
    for key, x_pos in zip(MAIN_CAST_ORDER, x_positions):
        build_character(key, location=(x_pos, 0.0, 0.0), collections=cols)

    mat_guide = make_flat_mat("Mat_Height_Guide", "#94A3B8")
    guide_bars = []
    for label, cm in [("162", 162.0), ("174", 174.0), ("178", 178.0)]:
        z_g = 1.685 * (cm / 170.0)
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.0, 1.25, z_g))
        bar = bpy.context.active_object
        bar.name = f"HeightGuide_{label}cm"
        bar.scale = (4.8, 0.006, 0.008)
        bpy.ops.object.transform_apply(scale=True)
        bar.data.materials.append(mat_guide)
        move_to_col(bar, col_body)
        guide_bars.append(bar)

    pivot, _ = add_camera_and_sun(scene, col_rig, pivot_loc=(0.0, 0.0, 0.96), cam_dist=5.8, lens=44.0, light_angle=-32)

    blend_path = os.path.join(blend_dir, "cast_lineup.blend")
    bpy.ops.wm.save_as_mainfile(filepath=blend_path)
    print("Saved lineup blend:", blend_path)

    if engine == "cycles_cpu":
        convert_materials_for_cycles_cel(scene)

    for f_idx, deg, fname in [(1, 0.0, "cast_lineup_front.png"), (2, 180.0, "cast_lineup_back.png")]:
        scene.frame_set(f_idx)
        pivot.rotation_euler = (0, 0, math.radians(deg))
        for b in guide_bars:
            b.hide_render = (deg != 0.0)
        fp = os.path.join(render_dir, fname)
        scene.render.filepath = fp
        bpy.ops.render.render(write_still=True)
        print("Rendered lineup:", fp)


def render_secondary_grid(base_dir, engine="cycles_cpu"):
    blend_dir = os.path.join(base_dir, "blend")
    render_dir = os.path.join(base_dir, "renders")
    os.makedirs(blend_dir, exist_ok=True); os.makedirs(render_dir, exist_ok=True)

    front_paths = []
    for key in SECONDARY_CAST_ORDER:
        scene, cols, col_rig = reset_studio_scene(res_x=640, res_y=920, bg_hex="#7A768C")
        cfg = CHARACTER_PRESETS[key]
        h_scale = cfg["heightCm"] / 170.0
        build_character(key, collections=cols)
        add_camera_and_sun(scene, col_rig, pivot_loc=(0, 0, 1.00 * h_scale), cam_dist=4.20 * (0.25 + 0.75 * h_scale), light_angle=cfg["lightAngle"])

        blend_path = os.path.join(blend_dir, f"char_{key}.blend")
        bpy.ops.wm.save_as_mainfile(filepath=blend_path)
        if engine == "cycles_cpu":
            convert_materials_for_cycles_cel(scene)
        fp = os.path.join(render_dir, f"_tmp_sec_{key}.png")
        scene.render.filepath = fp
        bpy.ops.render.render(write_still=True)
        front_paths.append(fp)

    out_path = os.path.join(render_dir, "secondary_cast_grid.png")
    save_concat_png(front_paths, out_path, axis=1)
    print("Saved secondary cast grid:", out_path)
    for tmp in front_paths:
        if os.path.exists(tmp):
            os.remove(tmp)


def render_outline_stress_test(base_dir, engine="cycles_cpu"):
    """4-Layer 3D Environment stress test at ±38 deg against bright twilight-amber/violet Omagatoki backdrop."""
    render_dir = os.path.join(base_dir, "renders")
    os.makedirs(render_dir, exist_ok=True)

    panel_paths = []
    panels = [
        ("p1", [("renji", -0.50, 0.0, math.radians(-38.0)), ("renji_lit", 0.50, 0.0, math.radians(38.0))]),
        ("p2", [("kitsune_leader", -0.50, 0.0, math.radians(-38.0)), ("kitsune_attendant", 0.50, 0.0, math.radians(38.0))]),
    ]

    for tag, pair in panels:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        scene = bpy.context.scene
        try:
            scene.render.engine = "BLENDER_EEVEE_NEXT"
        except Exception:
            scene.render.engine = "BLENDER_EEVEE"
        scene.render.resolution_x = 720
        scene.render.resolution_y = 960
        scene.render.resolution_percentage = 100
        scene.render.image_settings.file_format = "PNG"
        scene.render.film_transparent = True
        scene.view_settings.view_transform = "Standard"
        scene.view_settings.look = "None"

        world = bpy.data.worlds.new("StressWorld_Omagatoki")
        scene.world = world
        world.use_nodes = True
        wn, wl = world.node_tree.nodes, world.node_tree.links
        wn.clear()
        w_out = wn.new("ShaderNodeOutputWorld")
        w_bg = wn.new("ShaderNodeBackground")
        w_bg.inputs["Color"].default_value = (0.0, 0.0, 0.0, 1.0)
        w_bg.inputs["Strength"].default_value = 0.0
        wl.new(w_bg.outputs["Background"], w_out.inputs["Surface"])

        cols = ensure_collections(scene)
        col_rig = cols["Col_Rig_And_Lights"]
        col_env = bpy.data.collections.new("Col_Env")
        scene.collection.children.link(col_env)

        bpy.ops.mesh.primitive_uv_sphere_add(segments=24, ring_count=16, radius=28.0, location=(0.0, 0.0, 1.0))
        dome = bpy.context.active_object; dome.name = "Stress_SkyDome"
        dome.data.materials.append(make_flat_mat("Mat_StressDome", "#FFB36B"))
        dome.visible_shadow = False; dome.visible_diffuse = False; dome.visible_glossy = False
        move_to_col(dome, col_env)

        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.0, 2.2, 1.5))
        wall = bpy.context.active_object; wall.name = "Stress_Wall"
        wall.scale = (10.0, 0.2, 5.0); bpy.ops.object.transform_apply(scale=True)
        wall.data.materials.append(make_flat_mat("Mat_StressWall", "#614E6E"))
        wall.visible_shadow = False; move_to_col(wall, col_env)

        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.0, 2.1, 1.05))
        stripe = bpy.context.active_object; stripe.name = "Stress_WallStripe"
        stripe.scale = (10.0, 0.22, 0.16); bpy.ops.object.transform_apply(scale=True)
        stripe.data.materials.append(make_flat_mat("Mat_StressStripe", "#FFC47C"))
        stripe.visible_shadow = False; move_to_col(stripe, col_env)

        bpy.ops.mesh.primitive_cylinder_add(vertices=48, radius=8.0, depth=0.05, location=(0.0, 0.0, -0.025))
        fl = bpy.context.active_object; fl.name = "Stress_Floor"
        fl.data.materials.append(make_crisp_cel_mat("Mat_StressFloor", "#3E3B4A", hex_shadow="#252330", no_hi=True, isolated_2d=True))
        move_to_col(fl, col_env)

        for key, px, py, rz in pair:
            build_character(key, location=(px, py, 0.0), rot_z=rz, collections=cols, single_layer_3d=False)

        setup_4layer_3d_compositor(scene, env_collections=[col_env])

        bpy.ops.object.camera_add(location=(0.0, -3.55, 1.08), rotation=(math.radians(88.5), 0.0, 0.0))
        cam = bpy.context.active_object
        cam.data.lens = 45.0; cam.data.sensor_fit = "VERTICAL"; cam.data.sensor_height = 36.0
        move_to_col(cam, col_rig); scene.camera = cam

        bpy.ops.object.light_add(type="SUN", location=(-2.0, -2.5, 3.0), rotation=(math.radians(52), math.radians(6), math.radians(-32)))
        sun = bpy.context.active_object
        sun.data.energy = 3.1416; sun.data.angle = math.radians(0.6)
        move_to_col(sun, col_rig)

        if engine == "cycles_cpu":
            convert_materials_for_cycles_cel(scene)

        fp = os.path.join(render_dir, f"_tmp_stress_{tag}.png")
        scene.render.filepath = fp
        bpy.ops.render.render(write_still=True)
        panel_paths.append(fp)

    out_path = os.path.join(render_dir, "outline_stress_test_34.png")
    save_concat_png(panel_paths, out_path, axis=1)
    print("Saved 3/4 4-layer outline stress test:", out_path)
    for tmp in panel_paths:
        if os.path.exists(tmp):
            os.remove(tmp)


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser(description="Omagatoki: The Last Lantern 2.5D Character Builder & Renderer")
    parser.add_argument("--mode", choices=["all", "turnarounds", "lineup", "secondary", "stress_test"], default="all")
    parser.add_argument("--engine", choices=["cycles_cpu", "eevee"], default="cycles_cpu")
    args = parser.parse_args(argv)

    base_dir = os.path.dirname(os.path.abspath(__file__))
    export_json_presets(base_dir)
    if args.mode in ("all", "turnarounds"):
        render_individual_turnarounds(base_dir, engine=args.engine)
    if args.mode in ("all", "lineup"):
        render_scale_lineup(base_dir, engine=args.engine)
    if args.mode in ("all", "secondary"):
        render_secondary_grid(base_dir, engine=args.engine)
    if args.mode in ("all", "stress_test"):
        render_outline_stress_test(base_dir, engine=args.engine)


if __name__ == "__main__":
    main()
