"""
Omagatoki: The Last Lantern — Complete 3-Zone Realistic-Poly 3D Environment Builder
(Blender 4.2+ Cycles CPU, 1.0 BU = 1.0 m)

Zona Kedalaman:
  1. Set Dressing (Hero 0-20 m): Aspal basah + genangan cermin, saluran sokkō & kisi baja,
     rumah toko kyō-machiya 2 lantai berdetail tinggi (taruki kasau atap, balkon tesuri lantai 2,
     bingkai jendela berpalang, kap ventilasi dapur & uap hangat, kōshi, inu-yarai bambu,
     talang air amadoi, sode-kanban kanji, chōchin realistis), tirai Noren & spanduk vertikal
     Nobori bersimulasi Cloth Physics nyata + Wind/Turbulence, jidōhanbaiki 午後の紅茶 +
     bak sampah, gentong sake komodaru, papan menu kayu, tanaman pot, sepeda mamachari, AC,
     botol neko-yoke, tiang denchū + jaring kabel, dan ceruk Kuil Inari dengan pembatas belakang.
  2. Set Extension (20-85 m): Jalan silang gādo-shita berlampu jalan klasik, jembatan lengkung
     bata 3-span berisi kedai yakitori bercahaya di bawah lengkungan, gelagar baja I-beam + rel +
     pagar jembatan + kabel pantograf, kereta komuter JR 4 gerbong realistis (jendela interior
     bercahaya & siluet penumpang, papan LED, bogie roda & pantograf), serta 14 menara zakkyo
     berartikulasi (lis lantai, balkon berpagar, jendela multi-panel, tangga darurat zig-zag,
     tangki air & turbin ventilasi atap).
  3. Background Dressing (85-280 m): Gedung Tokyo bertingkat bertangga (podium, shaft, mahkota,
     antena & pita jendela) + Menara Komunikasi Rangka Kisi Tokyo setinggi 115 m.
"""

import math
import random
import bpy
import bmesh
from mathutils import Vector

from env_common import (
    add_box,
    add_catenary_cable,
    add_cyl,
    add_point_light,
    ensure_col,
    ensure_env_hierarchy,
    hex_to_linear,
    load_prop_library,
    make_emissive_mat,
    make_glass_mat,
    make_pbr_mat,
    make_puddle_mirror_mat,
    make_solid_mat,
    make_wet_asphalt_puddle_mat,
    move_to_col,
    place_prop_instance,
    set_smooth,
    setup_omagatoki_sky_and_lights,
)


def _make_steam_mat(name="Mat_Izakaya_Steam"):
    existing = bpy.data.materials.get(name)
    if existing:
        return existing
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    n, l = mat.node_tree.nodes, mat.node_tree.links
    n.clear()
    out = n.new("ShaderNodeOutputMaterial")
    bsdf = n.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (*hex_to_linear("#FFE8D2"), 1.0)
    bsdf.inputs["Roughness"].default_value = 0.92
    bsdf.inputs["Emission Color"].default_value = (*hex_to_linear("#FFD7B0"), 1.0)
    bsdf.inputs["Emission Strength"].default_value = 0.35

    tc = n.new("ShaderNodeTexCoord")
    grad = n.new("ShaderNodeTexGradient")
    grad.gradient_type = "QUADRATIC_SPHERE"
    mp = n.new("ShaderNodeMapping")
    mp.inputs["Location"].default_value = (-1.0, -1.0, -1.0)
    mp.inputs["Scale"].default_value = (2.0, 2.0, 2.0)
    l.new(tc.outputs["Generated"], mp.inputs["Vector"])
    l.new(mp.outputs["Vector"], grad.inputs["Vector"])

    noise = n.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 3.8
    noise.inputs["Detail"].default_value = 4.0
    l.new(tc.outputs["Object"], noise.inputs["Vector"])

    mul1 = n.new("ShaderNodeMath")
    mul1.operation = "MULTIPLY"
    l.new(grad.outputs["Fac"], mul1.inputs[0])
    l.new(noise.outputs["Fac"], mul1.inputs[1])

    mul2 = n.new("ShaderNodeMath")
    mul2.operation = "MULTIPLY"
    mul2.inputs[1].default_value = 0.22
    l.new(mul1.outputs["Value"], mul2.inputs[0])
    l.new(mul2.outputs["Value"], bsdf.inputs["Alpha"])
    l.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def _create_mats():
    return {
        "asphalt":      make_wet_asphalt_puddle_mat("Mat_Yokocho_WetAsphalt"),
        "puddle":       make_puddle_mirror_mat("Mat_Puddle_Mirror"),
        "wood_dark":    make_pbr_mat("Mat_Machiya_Cedar", "polyhaven-dark_wooden_planks", tint_hex="#3A2A22", tint_mix=0.45, uv_scale=0.65, rough_min=0.35, rough_max=0.68, bump_strength=0.45),
        "wood_trim":    make_pbr_mat("Mat_Machiya_Trim", "polyhaven-dark_wooden_planks", tint_hex="#5A4030", tint_mix=0.35, uv_scale=0.80, rough_min=0.38, rough_max=0.72, bump_strength=0.35),
        "kawara":       make_pbr_mat("Mat_Kawara_Wet", "polyhaven-grey_roof_tiles_02", tint_hex="#2D3242", tint_mix=0.55, uv_scale=0.75, rough_min=0.18, rough_max=0.34, bump_strength=0.55, coat=0.45),
        "plaster":      make_pbr_mat("Mat_Tsuchikabe", "polyhaven-painted_plaster_wall", tint_hex="#B8A992", tint_mix=0.42, uv_scale=0.45, rough_min=0.55, rough_max=0.85, bump_strength=0.42),
        "concrete":     make_pbr_mat("Mat_Concrete_Urban", "polyhaven-cracked_concrete_wall", tint_hex="#686C78", tint_mix=0.35, uv_scale=0.45, rough_min=0.45, rough_max=0.82, bump_strength=0.45),
        "moss_stone":   make_pbr_mat("Mat_Inari_MossStone", "polyhaven-mossy_stone_wall", tint_hex="#7A8478", tint_mix=0.28, uv_scale=0.65, rough_min=0.48, rough_max=0.88, bump_strength=0.55),
        "iron_rust":    make_pbr_mat("Mat_Viaduct_Iron", "polyhaven-rusty_corrugated_iron", tint_hex="#464A58", tint_mix=0.45, uv_scale=0.55, rough_min=0.35, rough_max=0.75, bump_strength=0.48, metallic=0.65),
        "brick_arch":   make_pbr_mat("Mat_Viaduct_Brick", "polyhaven-brick_wall_02", tint_hex="#8E4D3E", tint_mix=0.38, uv_scale=0.42, rough_min=0.48, rough_max=0.82, bump_strength=0.55),
        "zakkyo_tile":  make_pbr_mat("Mat_Zakkyo_BrickTile", "polyhaven-brick_wall_02", tint_hex="#5A5F72", tint_mix=0.58, uv_scale=0.55, rough_min=0.48, rough_max=0.80, bump_strength=0.40),
        "zakkyo_plstr": make_pbr_mat("Mat_Zakkyo_Plaster", "polyhaven-painted_plaster_wall", tint_hex="#6E7488", tint_mix=0.55, uv_scale=0.35, rough_min=0.52, rough_max=0.85, bump_strength=0.35),
        "noren_indigo": make_solid_mat("Mat_Noren_Indigo", "#1E384E", roughness=0.78),
        "noren_red":    make_solid_mat("Mat_Noren_Crimson", "#7D2322", roughness=0.78),
        "banner_ochre": make_solid_mat("Mat_Nobori_Ochre", "#C27C1E", roughness=0.76),
        "banner_teal":  make_solid_mat("Mat_Nobori_Teal", "#1F6862", roughness=0.76),
        "shironeri":    make_solid_mat("Mat_Shironeri_Cloth", "#F4EFE2", roughness=0.70),
        "shu_lacquer":  make_solid_mat("Mat_Torii_ShuIro", "#D92B08", roughness=0.32),
        "bib_red":      make_solid_mat("Mat_Yodarekake_Red", "#B8261C", roughness=0.82),
        "brass":        make_solid_mat("Mat_Inari_Brass", "#C99A2E", roughness=0.25, metallic=0.92),
        "leaf_wet":     make_solid_mat("Mat_Autumn_Leaf", "#9C431C", roughness=0.28),
        "safety_yel":   make_solid_mat("Mat_Denchu_Yellow", "#E0B41B", roughness=0.45),
        "black_matte":  make_solid_mat("Mat_Cable_Dark", "#1A1B22", roughness=0.55),
        "win_frame":    make_solid_mat("Mat_Alum_WinFrame", "#252936", roughness=0.38, metallic=0.55),
        "win_dark":     make_solid_mat("Mat_Win_GlassDark", "#182236", roughness=0.14, metallic=0.15),
        "zakkyo_wall":  make_pbr_mat("Mat_Zakkyo_Concrete", "polyhaven-cracked_concrete_wall", tint_hex="#4C536A", tint_mix=0.48, uv_scale=0.35, rough_min=0.50, rough_max=0.86, bump_strength=0.38),
        "skyline_dark": make_solid_mat("Mat_Skyline_Silhouette", "#2B3046", roughness=0.88),
        "skyline_band": make_emissive_mat("Mat_Skyline_WinBand", "#FFE1A8", strength=1.1, base_hex="#5A5E7A"),
        "steam":        _make_steam_mat(),
        "emit_chochin": make_emissive_mat("Mat_AkaChochin_Glow", "#FF5E1E", strength=6.5, base_hex="#E03814"),
        "emit_chochin_w": make_emissive_mat("Mat_ShiroChochin_Glow", "#FFB86C", strength=5.0, base_hex="#F4DFC4"),
        "emit_shoji":   make_emissive_mat("Mat_Shoji_Warm", "#FF9A48", strength=2.4, base_hex="#E8B884"),
        "emit_kanban":  make_emissive_mat("Mat_SodeKanban", "#FFD078", strength=4.2, base_hex="#FFE2A8"),
        "emit_kanban_c":make_emissive_mat("Mat_SodeKanban_Cool", "#7AD4FF", strength=3.8, base_hex="#B5E8FF"),
        "emit_train":   make_emissive_mat("Mat_Train_Window", "#FFD27D", strength=4.2, base_hex="#FFE8B0"),
        "emit_red":     make_emissive_mat("Mat_Warning_Red", "#FF2418", strength=8.5, base_hex="#FF2418"),
        "emit_kitsune": make_emissive_mat("Mat_Kitsunebi_Yamabuki", "#FFA400", strength=6.8, base_hex="#FFE082"),
    }


def _add_cloth_panel(name, x0, y0, z_top, width, height, axis_span, main_mat, stripe_mat, cols, nx=7, ny=12, pin_side=None):
    """Membangun panel kain ber-Cloth Physics nyata dengan vertex group Pin + Solidify."""
    bm = bmesh.new()
    verts = []
    for iz in range(ny + 1):
        tz = iz / float(ny)
        pz = z_top - tz * height
        row = []
        for ix in range(nx + 1):
            tx = (ix / float(nx)) - 0.5
            # Slight initial ripple seed so cloth catches breeze organically from frame 1
            seed_wave = 0.012 * math.sin(tz * math.pi) * math.cos(tx * 2.5)
            if axis_span == "Y":
                vx = x0 + seed_wave
                vy = y0 + tx * width
            else:
                vx = x0 + tx * width
                vy = y0 + seed_wave
            row.append(bm.verts.new((vx, vy, pz)))
        verts.append(row)

    for iz in range(ny):
        is_stripe = (iz in (ny - 2,))
        for ix in range(nx):
            f = bm.faces.new([verts[iz][ix], verts[iz][ix + 1], verts[iz + 1][ix + 1], verts[iz + 1][ix]])
            f.material_index = 1 if is_stripe else 0

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(f"{name}_Mesh")
    bm.to_mesh(mesh)
    bm.free()

    obj = bpy.data.objects.new(name, mesh)
    obj.data.materials.append(main_mat)
    obj.data.materials.append(stripe_mat)
    set_smooth(obj)
    move_to_col(obj, cols["Dynamic_Animated"])

    # Pin vertex group along top edge (+ optionally one vertical side edge tied to a pole)
    vg = obj.vertex_groups.new(name="Pin")
    pin_ids = []
    for v in obj.data.vertices:
        if v.co.z >= z_top - 0.015:
            pin_ids.append(v.index)
        elif pin_side == "MIN_X" and v.co.x <= (x0 - width * 0.5 + 0.02):
            pin_ids.append(v.index)
        elif pin_side == "MAX_X" and v.co.x >= (x0 + width * 0.5 - 0.02):
            pin_ids.append(v.index)
        elif pin_side == "MIN_Y" and v.co.y <= (y0 - width * 0.5 + 0.02):
            pin_ids.append(v.index)
    vg.add(pin_ids, 1.0, "REPLACE")

    cl = obj.modifiers.new("Cloth", "CLOTH")
    cs = cl.settings
    cs.mass = 0.25
    cs.tension_stiffness = 14.0
    cs.compression_stiffness = 14.0
    cs.shear_stiffness = 12.0
    cs.bending_stiffness = 0.35
    cs.air_damping = 1.2
    cs.quality = 5
    cs.vertex_group_mass = "Pin"
    cl.collision_settings.use_collision = True
    cl.collision_settings.distance_min = 0.015
    if hasattr(cl, "point_cache"):
        cl.point_cache.frame_start = 1
        cl.point_cache.frame_end = 1560

    sld = obj.modifiers.new("Solidify", "SOLIDIFY")
    sld.thickness = 0.008
    return obj


def _build_machiya_bay(name, x_center, y_center, side_sign, mats, cols, idx, enable_cloth=True):
    """Rumah toko kyō-machiya 2 lantai kaya detail: kasau taruki, balkon tesuri, jendela berpalang, ventilasi & cloth noren."""
    col_arch = cols["Arch_Shell"]
    col_l1 = cols["L1_Hero"]
    col_l2 = cols["L2_Storytelling"]
    face_x = x_center - side_sign * 2.0  # inner alley facade X (±2.35)
    in_dir = -side_sign                  # pointing toward alley center (x=0)

    # Structural timber shell + invisible cloth collision wall proxy on facade
    add_box(f"{name}_Shell", (x_center, y_center, 3.0), (4.0, 5.2, 6.0), mats["wood_dark"], col_arch, bevel=0.015)
    wall_col = add_box(f"{name}_ClothCollider", (face_x + in_dir * 0.06, y_center, 2.0), (0.04, 5.2, 4.0), mats["black_matte"], col_arch, bevel=0.0)
    wall_col.visible_camera = False
    wall_col.visible_diffuse = False
    wall_col.visible_glossy = False
    wall_col.visible_shadow = False
    cmod = wall_col.modifiers.new("Collision", "COLLISION")
    cmod.settings.thickness_outer = 0.04

    # Upper floor tsuchikabe clay plaster wall + horizontal timber tie beam (nuki)
    add_box(f"{name}_UpperPlaster", (face_x + in_dir * 0.04, y_center, 4.35), (0.14, 5.05, 2.55), mats["plaster"], col_arch, bevel=0.01)
    add_box(f"{name}_UpperNukiBeam", (face_x + in_dir * 0.10, y_center, 5.58), (0.14, 5.18, 0.14), mats["wood_trim"], col_arch, bevel=0.01)

    # Ground-floor timber pillars & header beam
    for py in (-2.45, -0.82, 0.82, 2.45):
        add_box(f"{name}_Post_{py:.1f}", (face_x + in_dir * 0.08, y_center + py, 1.55), (0.16, 0.16, 3.10), mats["wood_trim"], col_arch, bevel=0.012)
        add_box(f"{name}_UpperPost_{py:.1f}", (face_x + in_dir * 0.09, y_center + py, 4.35), (0.14, 0.14, 2.45), mats["wood_trim"], col_arch, bevel=0.01)
    add_box(f"{name}_HeaderBeam", (face_x + in_dir * 0.08, y_center, 3.02), (0.20, 5.20, 0.18), mats["wood_trim"], col_arch, bevel=0.012)

    # Warm backlit shoji + individual 3D kōshi wood slats
    add_box(f"{name}_ShojiGlow", (face_x + in_dir * 0.02, y_center - 1.25, 1.55), (0.04, 2.10, 2.05), mats["emit_shoji"], col_l2, bevel=0.0)
    for k in range(13):
        sy = (y_center - 2.25) + k * 0.17
        add_box(f"{name}_Koshi_{k}", (face_x + in_dir * 0.09, sy, 1.55), (0.045, 0.032, 2.15), mats["wood_trim"], col_l2, bevel=0.004)

    # 2nd-floor recessed framed window with wooden sill, balusters (tesuri) & alternating warm interior glow
    win_y = y_center + 0.40
    add_box(f"{name}_UpperWinFrame", (face_x + in_dir * 0.09, win_y, 4.35), (0.10, 2.45, 1.15), mats["wood_dark"], col_l2, bevel=0.008)
    win_mat = mats["emit_shoji"] if (idx % 2 == 0) else mats["win_dark"]
    add_box(f"{name}_UpperWinPane", (face_x + in_dir * 0.07, win_y, 4.35), (0.05, 2.30, 1.00), win_mat, col_l2, bevel=0.0)
    for m in range(10):
        my = (y_center - 0.65) + m * 0.23
        add_box(f"{name}_MushikoBar_{m}", (face_x + in_dir * 0.13, my, 4.35), (0.05, 0.045, 1.00), mats["wood_trim"], col_l2, bevel=0.004)
    # 2nd-floor protruding wooden railing (tesuri) with brackets
    if idx in (0, 2, 3):
        add_box(f"{name}_TesuriSill", (face_x + in_dir * 0.22, win_y, 3.68), (0.28, 2.48, 0.08), mats["wood_trim"], col_l2, bevel=0.008)
        add_box(f"{name}_TesuriRail", (face_x + in_dir * 0.32, win_y, 4.18), (0.06, 2.48, 0.06), mats["wood_trim"], col_l2, bevel=0.006)
        for tb in range(9):
            add_box(f"{name}_TesuriBal_{tb}", (face_x + in_dir * 0.32, win_y - 1.12 + tb * 0.28, 3.92), (0.035, 0.035, 0.48), mats["wood_dark"], col_l2, bevel=0.004)

    # Curved slatted bamboo Inu-yarai guard along wall base + vertical rainwater downspout (amadoi)
    for b_i in range(9):
        by_b = y_center + 0.38 + b_i * 0.24
        add_cyl(f"{name}_InuSlat_{b_i}", (face_x + in_dir * 0.14, by_b, 0.44), 0.016, 0.90, mats["wood_trim"], col_l2, rot=(0.0, in_dir * 0.22, 0.0), seg=8)
    add_box(f"{name}_InuRail", (face_x + in_dir * 0.06, y_center + 1.34, 0.88), (0.06, 2.08, 0.05), mats["wood_trim"], col_l2, bevel=0.008)

    dp_x = face_x + in_dir * 0.14
    dp_y = y_center - 2.30
    add_cyl(f"{name}_Amadoi", (dp_x, dp_y, 1.55), 0.036, 3.10, mats["iron_rust"], col_l2, seg=12)
    for st_z in (0.75, 1.75, 2.65):
        add_box(f"{name}_AmadoiClamp_{st_z:.1f}", (dp_x, dp_y, st_z), (0.085, 0.085, 0.03), mats["black_matte"], col_l2, bevel=0.004)

    # Kitchen exhaust vent & soft rising steam plumes on izakaya bays
    if idx in (0, 2):
        vx_p = face_x + in_dir * 0.22
        vy_p = y_center + 1.75
        add_box(f"{name}_ExhaustHood", (vx_p, vy_p, 2.55), (0.36, 0.42, 0.34), mats["iron_rust"], col_l2, bevel=0.01)
        add_cyl(f"{name}_ExhaustPipe", (vx_p + in_dir * 0.08, vy_p, 2.85), 0.08, 0.55, mats["iron_rust"], col_l2, seg=12)
        for s_i in range(3):
            bpy.ops.mesh.primitive_uv_sphere_add(segments=10, ring_count=8, radius=0.22 + s_i * 0.10, location=(vx_p + in_dir * (0.25 + s_i * 0.10), vy_p + 0.08 * s_i, 3.18 + s_i * 0.42))
            sm = bpy.context.active_object
            sm.name = f"{name}_KitchenSteam_{s_i}"
            sm.data.materials.append(mats["steam"])
            set_smooth(sm)
            move_to_col(sm, cols["Dynamic_Animated"])

    # Projecting hisashi canopy eave + exposed wooden taruki rafters
    eave_x = face_x + in_dir * 0.48
    add_box(f"{name}_Hisashi", (eave_x, y_center, 3.05), (1.02, 5.18, 0.12), mats["kawara"], col_arch, rot=(0.0, in_dir * -0.22, 0.0), bevel=0.015)
    for r_i in range(11):
        ry = y_center - 2.35 + r_i * 0.47
        add_box(f"{name}_HisashiTaruki_{r_i}", (face_x + in_dir * 0.46, ry, 2.94), (0.98, 0.055, 0.065), mats["wood_trim"], col_l2, rot=(0.0, in_dir * -0.22, 0.0), bevel=0.004)

    # Upper pitched kawara roof + exposed upper taruki rafters + ridge + onigawara tiles (front & rear)
    roof_x = x_center - side_sign * 0.65
    add_box(f"{name}_KawaraRoof", (roof_x, y_center, 6.25), (3.65, 5.28, 0.24), mats["kawara"], col_arch, rot=(0.0, in_dir * -0.32, 0.0), bevel=0.02)
    add_box(f"{name}_RoofRidge", (x_center, y_center, 6.72), (0.32, 5.30, 0.26), mats["kawara"], col_arch, bevel=0.018)
    for r_i in range(9):
        ry = y_center - 2.20 + r_i * 0.55
        add_box(f"{name}_UpperTaruki_{r_i}", (face_x + in_dir * 0.24, ry, 5.62), (0.85, 0.065, 0.08), mats["wood_trim"], col_l2, rot=(0.0, in_dir * -0.32, 0.0), bevel=0.004)
    add_cyl(f"{name}_Onigawara_F", (face_x + in_dir * 0.72, y_center - 2.52, 5.75), 0.12, 0.24, mats["kawara"], col_l2, rot=(math.pi / 2, 0, 0), seg=12)
    add_cyl(f"{name}_Onigawara_R", (face_x + in_dir * 0.72, y_center + 2.52, 5.75), 0.12, 0.24, mats["kawara"], col_l2, rot=(math.pi / 2, 0, 0), seg=12)

    # Split Noren curtains hung on pole (real Cloth Physics on hero alley, static drape on south extension)
    if idx in (0, 2):
        ny = y_center - 1.1
        nx = face_x + in_dir * 0.72
        nmat = mats["noren_indigo"] if idx == 0 else mats["noren_red"]
        for p_i in (-1, 0, 1):
            if enable_cloth:
                _add_cloth_panel(
                    f"{name}_Noren_{p_i}", nx, ny + p_i * 0.42, 2.86, 0.37, 0.94, "Y",
                    nmat, mats["shironeri"], cols, nx=6, ny=10, pin_side=None
                )
            else:
                add_box(f"{name}_NorenStatic_{p_i}", (nx, ny + p_i * 0.42, 2.39), (0.014, 0.37, 0.94), nmat, cols["Set_Extension"], bevel=0.0)
        add_cyl(f"{name}_NorenPole", (nx, ny, 2.87), 0.018, 1.38, mats["wood_trim"], col_l2, rot=(math.pi / 2, 0, 0), seg=10)

    # Realistic-poly Chōchin paper lanterns hanging beneath hisashi eaves
    cho_rot = math.radians(90) if in_dir > 0 else math.radians(-90)
    for l_i, ly_off in enumerate((-1.8, 0.2, 2.0)):
        if (idx + l_i) % 2 == 0 or idx < 2:
            lx = face_x + in_dir * 0.76
            ly = y_center + ly_off
            cname = "Prop_Chochin" if (idx + l_i) % 3 != 1 else "Prop_Chochin_White"
            place_prop_instance(cname, f"{name}_Chochin_{l_i}", (lx, ly, 2.86), rot_z=cho_rot + (0.18 * (l_i - 1)), scale=1.06, target_col=col_l1)
            add_cyl(f"{name}_ChochinCord_{l_i}", (lx, ly, 2.91), 0.007, 0.12, mats["black_matte"], col_l1, seg=8)
            if idx < 3 and l_i == 0:
                add_point_light(f"{name}_ChochinLight_{l_i}", (lx + in_dir * 0.10, ly, 2.66), "#FF6A2A", 34.0, 0.18, cols["Col_Rig"])

    # Realistic-poly vertical kanji sode-kanban lightboxes mounted cleanly on wall brackets (-X/+X flush against wall!)
    if idx in (1, 2):
        kx = face_x + in_dir * 0.22
        ky = y_center + 1.55
        krot = 0.0 if in_dir > 0 else math.pi
        place_prop_instance("Prop_KanjiSign", f"{name}_KanjiSign", (kx, ky, 3.15), rot_z=krot, scale=1.0, target_col=col_l2)


def _build_nobori_banner(name, wall_x, y_pos, in_dir, color_mat, mats, cols):
    """Spanduk vertikal kedai (nobori) bersimulasi Cloth Physics tertambat pada tiang bambu dinding."""
    pole_x = wall_x + in_dir * 0.16
    arm_len = 0.42
    # Vertical post anchored to wall bracket (high above curb, zero floor obstruction!) + top horizontal arm
    add_cyl(f"{name}_Pole", (pole_x, y_pos, 1.75), 0.016, 1.55, mats["wood_trim"], cols["L2_Storytelling"], seg=10)
    add_cyl(f"{name}_ArmTop", (pole_x + in_dir * arm_len * 0.5, y_pos, 2.48), 0.012, arm_len, mats["wood_trim"], cols["L2_Storytelling"], rot=(0.0, math.pi / 2, 0.0), seg=8)
    add_box(f"{name}_WallBracket", (wall_x + in_dir * 0.08, y_pos, 1.85), (0.18, 0.05, 0.06), mats["black_matte"], cols["L2_Storytelling"], bevel=0.005)
    # Subdivided Cloth banner pinned at top AND along the side pole
    _add_cloth_panel(
        f"{name}_Cloth", pole_x + in_dir * arm_len * 0.5, y_pos, 2.47, arm_len - 0.04, 1.32, "X",
        color_mat, mats["shironeri"], cols, nx=7, ny=14,
        pin_side="MIN_X" if in_dir > 0 else "MAX_X"
    )


def _build_vending_machine(name, loc, in_dir, bins_y_off, col_l2, col_rig):
    """Realistic-poly Japanese jidōhanbaiki beverage vending machine + alley waste bins."""
    rot_z = math.pi / 2.0 if in_dir > 0 else -math.pi / 2.0
    place_prop_instance("Prop_VendingMachine", name, loc, rot_z=rot_z, scale=1.0, target_col=col_l2)
    place_prop_instance("Prop_WasteBins", f"{name}_Bins", (loc[0] - in_dir * 0.10, loc[1] + bins_y_off, loc[2]), rot_z=rot_z, scale=0.82, target_col=col_l2)
    ld = bpy.data.lights.new(f"{name}_Light", type="AREA")
    ld.color = (0.80, 0.92, 1.0)
    ld.energy = 32.0
    ld.size = 0.85
    lobj = bpy.data.objects.new(f"{name}_Light", ld)
    lobj.location = (loc[0] + in_dir * 0.58, loc[1], loc[2] + 1.28)
    lobj.rotation_euler = Vector((in_dir, 0.0, 0.0)).to_track_quat("-Z", "Y").to_euler()
    lobj.visible_glossy = False
    move_to_col(lobj, col_rig)


def _build_shitsugaiki(name, loc, in_dir, rusted, mats, col_l2, scale=1.0):
    """Realistic-poly Poly Haven outdoor AC condenser unit on concrete block."""
    rot_z = (math.pi / 2.0 if in_dir > 0 else -math.pi / 2.0) + (0.04 if rusted else -0.03)
    add_box(f"{name}_Pad", (loc[0], loc[1], loc[2] + 0.03), (0.34, 0.66, 0.06), mats["concrete"], col_l2, bevel=0.008)
    cname = "Prop_ACUnit_Rusted" if rusted else "Prop_ACUnit"
    place_prop_instance(cname, name, (loc[0], loc[1], loc[2] + 0.06), rot_z=rot_z, scale=scale, target_col=col_l2)


def _build_denchu_pole(name, x, y, mats, col_l1, col_l2):
    """Concrete Japanese utility pole (denchū) with safety stripes, transformer & crossarms."""
    add_cyl(f"{name}_Pole", (x, y, 4.4), 0.135, 8.8, mats["concrete"], col_l1, seg=16)
    add_cyl(f"{name}_SafetyGuard", (x, y, 1.1), 0.146, 1.4, mats["safety_yel"], col_l2, seg=16)
    add_cyl(f"{name}_GuardStripe", (x, y, 1.1), 0.148, 0.28, mats["black_matte"], col_l2, seg=16)
    in_dir = -1.0 if x > 0 else 1.0
    add_cyl(f"{name}_Trafo", (x + in_dir * 0.28, y, 6.1), 0.18, 0.62, mats["concrete"], col_l2, seg=16)
    for cz in (7.0, 7.8):
        add_box(f"{name}_Arm_{cz}", (x, y, cz), (1.35, 0.09, 0.09), mats["iron_rust"], col_l2, bevel=0.008)


def _build_inari_shrine_alcove(mats, cols, mode="twilight"):
    """Setpiece Klimaks dengan detail fasad sisi machiya, tembok pembatas batu belakang & zero clipping."""
    col_l1 = cols["L1_Hero"]
    col_l2 = cols["L2_Storytelling"]
    col_arch = cols["Arch_Shell"]
    col_rig = cols["Col_Rig"]

    # Stone terrace steps (z=0.08 and z=0.16)
    add_box("Inari_Terrace_1", (0.0, 22.1, 0.04), (3.8, 1.6, 0.08), mats["moss_stone"], col_arch, bevel=0.012)
    add_box("Inari_Terrace_2", (0.0, 23.6, 0.08), (3.8, 2.0, 0.16), mats["moss_stone"], col_arch, bevel=0.012)

    # Articulated Machiya Courtyard Side Walls (wainscot moss stone + cedar posts + plaster upper panels + vents)
    for s, sx in (("L", -1), ("R", 1)):
        wx = sx * 2.25
        in_x = -sx
        add_box(f"Inari_SideWall_{s}", (wx, 22.3, 2.1), (0.55, 5.2, 4.2), mats["wood_dark"], col_arch, bevel=0.015)
        add_box(f"Inari_SideWainscot_{s}", (wx + in_x * 0.26, 22.3, 0.55), (0.08, 5.0, 1.10), mats["moss_stone"], col_arch, bevel=0.01)
        add_box(f"Inari_SidePlaster_{s}", (wx + in_x * 0.25, 22.3, 2.55), (0.06, 4.95, 2.75), mats["plaster"], col_arch, bevel=0.008)
        for py in (20.0, 21.5, 23.0, 24.5):
            add_box(f"Inari_SidePost_{s}_{py:.1f}", (wx + in_x * 0.29, py, 2.1), (0.10, 0.12, 4.2), mats["wood_trim"], col_arch, bevel=0.008)
        add_box(f"Inari_SideNuki_{s}", (wx + in_x * 0.29, 22.3, 1.15), (0.08, 5.0, 0.10), mats["wood_trim"], col_arch, bevel=0.006)
        add_box(f"Inari_SideNukiHi_{s}", (wx + in_x * 0.29, 22.3, 3.85), (0.10, 5.0, 0.14), mats["wood_trim"], col_arch, bevel=0.008)

    # Grounded mossy stone & kawara Rear Shrine Boundary Wall behind shrine (prevents empty mirror gap)
    add_box("Inari_RearWall_Body", (0.0, 24.65, 0.72), (4.55, 0.36, 1.44), mats["moss_stone"], col_arch, bevel=0.018)
    add_box("Inari_RearWall_Cap", (0.0, 24.65, 1.50), (4.70, 0.48, 0.14), mats["kawara"], col_arch, bevel=0.015)

    # Realistic-poly Vermilion Torii Gate (y=20.4 m)
    place_prop_instance("Prop_Torii", "Inari_Torii_Gate", (0.0, 20.4, 0.0), rot_z=0.0, scale=1.0, target_col=col_l1)

    # Twin Realistic-poly Stone Tōrō Lanterns (y=21.3 m, on terrace z=0.08)
    for s, sx in (("L", -1), ("R", 1)):
        place_prop_instance("Prop_StoneToro", f"Inari_StoneToro_{s}", (sx * 1.48, 21.3, 0.08), rot_z=(-0.22 * sx), scale=1.0, target_col=col_l2)

    # Twin Mossy Stone Inari Fox Statues (y=22.0 m)
    for s, sx in (("L", -1), ("R", 1)):
        place_prop_instance("Prop_FoxStatue", f"Inari_FoxStatue_{s}", (sx * 1.06, 22.0, 0.08), rot_z=math.radians(-sx * 16.0), scale=1.0, target_col=col_l1)

    # Offering Sake Barrels (Komodaru) tucked cleanly along left shrine terrace
    place_prop_instance("Prop_SakeBarrel", "Shrine_Sake_0", (-1.45, 22.85, 0.16), rot_z=math.radians(25), scale=0.88, target_col=col_l2)
    place_prop_instance("Prop_SakeBarrel", "Shrine_Sake_1", (-1.45, 23.48, 0.16), rot_z=math.radians(-15), scale=0.88, target_col=col_l2)

    # Realistic Nagare-zukuri Wooden Inari Shrine (y=23.4 m, on terrace z=0.16)
    sy, sz = 23.4, 0.16
    place_prop_instance("Prop_InariShrine", "Inari_Main_Shrine", (0.0, sy, sz), rot_z=0.0, scale=1.0, target_col=col_l1)
    # ANTI-CLIPPING FIX: Brass bell, 7-bone flexible bell rope, grip & hinged paper shide strictly UNDER roof soffit
    rx, ry = 0.28, sy - 0.72
    add_box("Shrine_BellBracket", (rx, sy - 0.68, sz + 1.50), (0.04, 0.16, 0.025), mats["black_matte"], col_l1, bevel=0.004)
    col_dyn = cols["Dynamic_Animated"]

    bell_pivot = bpy.data.objects.new("Shrine_Bell_Pivot", None)
    bell_pivot.location = (rx, ry, sz + 1.49)
    col_dyn.objects.link(bell_pivot)
    bell_obj = add_cyl("Shrine_Bell", (rx, ry, sz + 1.42), 0.085, 0.14, mats["brass"], col_dyn, seg=18)
    bell_obj.parent = bell_pivot
    bpy.context.view_layer.update()
    bell_obj.matrix_parent_inverse = bell_pivot.matrix_world.inverted()

    # 7-Bone B-Bone Armature (Rope_1..Rope_7) + curved rope mesh + Shrine_Rope_Grip at middle segment 4
    rope_top_z = sz + 1.38   # 1.54
    rope_bot_z = sz + 0.54   # 0.70 (total 0.84 m = 7 x 0.12 m)
    n_bones = 7
    seg_len = (rope_top_z - rope_bot_z) / n_bones

    rope_arm_d = bpy.data.armatures.new("Arm_Shrine_BellRope_D")
    rope_arm_d.display_type = "BBONE"
    rope_arm = bpy.data.objects.new("Arm_Shrine_BellRope", rope_arm_d)
    rope_arm.location = (rx, ry, rope_top_z)
    col_dyn.objects.link(rope_arm)

    bpy.context.view_layer.objects.active = rope_arm
    bpy.ops.object.mode_set(mode="EDIT")
    r_ebs = rope_arm_d.edit_bones
    prev_eb = None
    for bi in range(n_bones):
        eb = r_ebs.new(f"Rope_{bi + 1}")
        eb.head = (0.0, 0.0, -bi * seg_len)
        eb.tail = (0.0, 0.0, -(bi + 1) * seg_len)
        eb.bbone_segments = 4
        eb.bbone_x = 0.014
        eb.bbone_z = 0.014
        eb.bbone_easein = 1.0
        eb.bbone_easeout = 1.0
        eb.use_deform = True
        if prev_eb is not None:
            eb.parent = prev_eb
            eb.use_connect = True
        prev_eb = eb
    bpy.ops.object.mode_set(mode="OBJECT")

    for pb_r in rope_arm.pose.bones:
        pb_r.rotation_mode = "XYZ"
    for bi in range(4):
        rope_arm.pose.bones[f"Rope_{bi + 1}"].ik_stretch = 0.06

    # Grip Empty at middle of Rope_4 (local z = -3.5 * seg_len -> world z ~ 1.12 m)
    grip_z_world = rope_top_z - 3.5 * seg_len
    rope_grip = bpy.data.objects.new("Shrine_Rope_Grip", None)
    rope_grip.location = (rx, ry, grip_z_world)
    col_dyn.objects.link(rope_grip)

    # Bind Rope_4 IK (chain_count=4) to Shrine_Rope_Grip so moving Grip bends segments 1..4 organically!
    c_rope_ik = rope_arm.pose.bones["Rope_4"].constraints.new("IK")
    c_rope_ik.name = "Rope_Grip_IK"
    c_rope_ik.target = rope_grip
    c_rope_ik.chain_count = 4
    c_rope_ik.use_stretch = True

    # Build curved braided 36-ring Shrine_BellRope mesh weighted smoothly across Rope_1..Rope_7
    bm_rp = bmesh.new()
    n_rings, rad_segs = 36, 14
    rp_rings, rp_w = [], []
    for ri in range(n_rings + 1):
        u = ri / n_rings
        lz = -u * (rope_top_z - rope_bot_z)
        r_ring = 0.022 + 0.006 * math.exp(-(((u - 0.50) / 0.11) ** 2)) + 0.007 * max(0.0, (u - 0.88) / 0.12)
        bf = u * n_bones
        b0 = min(n_bones, max(1, int(math.floor(bf)) + 1))
        frac = bf - math.floor(bf)
        if frac > 0.65 and b0 < n_bones:
            t_w = (frac - 0.65) / 0.35
            wmap = {f"Rope_{b0}": 1.0 - t_w, f"Rope_{b0 + 1}": t_w}
        elif frac < 0.35 and b0 > 1:
            t_w = frac / 0.35
            wmap = {f"Rope_{b0 - 1}": 1.0 - t_w, f"Rope_{b0}": t_w}
        else:
            wmap = {f"Rope_{b0}": 1.0}
        ring = []
        for si in range(rad_segs):
            ang = 2.0 * math.pi * si / rad_segs + u * math.pi * 6.0
            v = bm_rp.verts.new((r_ring * math.cos(ang), r_ring * math.sin(ang), lz))
            ring.append(v)
            rp_w.append(wmap)
        rp_rings.append(ring)
    for ri in range(n_rings):
        for si in range(rad_segs):
            snext = (si + 1) % rad_segs
            bm_rp.faces.new((rp_rings[ri][si], rp_rings[ri][snext], rp_rings[ri + 1][snext], rp_rings[ri + 1][si]))
    bm_rp.faces.new(list(reversed(rp_rings[0])))
    bm_rp.faces.new(rp_rings[-1])
    bmesh.ops.recalc_face_normals(bm_rp, faces=bm_rp.faces)
    m_rp = bpy.data.meshes.new("Shrine_BellRope_M")
    bm_rp.to_mesh(m_rp)
    bm_rp.free()
    o_rp = bpy.data.objects.new("Shrine_BellRope", m_rp)
    o_rp.data.materials.append(mats["shironeri"])
    set_smooth(o_rp)
    for vi, wmap in enumerate(rp_w):
        for bname, wval in wmap.items():
            vg = o_rp.vertex_groups.get(bname) or o_rp.vertex_groups.new(name=bname)
            vg.add([vi], wval, "REPLACE")
    o_rp.parent = rope_arm
    mod_rp = o_rp.modifiers.new("Armature", "ARMATURE")
    mod_rp.object = rope_arm
    mod_rp.use_vertex_groups = True
    mod_rp.use_deform_preserve_volume = True
    col_dyn.objects.link(o_rp)

    # 4 separate hinged white origami paper Shide strips along eaves (flutter 2f after bell)
    for sh_i, sh_x in enumerate((-0.36, -0.14, 0.12, 0.36)):
        bm_sh = bmesh.new()
        zpts = [
            (0.0, 0.0, 0.0), (0.018, 0.0, -0.045),
            (-0.018, -0.004, -0.048), (0.016, -0.006, -0.095),
            (-0.016, -0.008, -0.098), (0.012, -0.010, -0.142),
            (0.0, -0.012, -0.175),
        ]
        hw = 0.018
        strips = []
        for zp in zpts:
            strips.append((bm_sh.verts.new((zp[0] - hw, zp[1], zp[2])), bm_sh.verts.new((zp[0] + hw, zp[1], zp[2]))))
        for k in range(len(strips) - 1):
            bm_sh.faces.new((strips[k][0], strips[k][1], strips[k + 1][1], strips[k + 1][0]))
        bmesh.ops.recalc_face_normals(bm_sh, faces=bm_sh.faces)
        m_sh = bpy.data.meshes.new(f"Shrine_Shide_{sh_i}_M")
        bm_sh.to_mesh(m_sh)
        bm_sh.free()
        o_sh = bpy.data.objects.new(f"Shrine_Shide_{sh_i}", m_sh)
        o_sh.location = (sh_x, sy - 0.74, sz + 1.35)
        o_sh.data.materials.append(mats["shironeri"])
        s_sh = o_sh.modifiers.new("Thick", "SOLIDIFY")
        s_sh.thickness = 0.003
        col_dyn.objects.link(o_sh)

    add_box("Shrine_LanternHook", (-0.28, sy - 0.68, sz + 1.50), (0.03, 0.16, 0.024), mats["black_matte"], col_l1, bevel=0.004)

    sky_fill = add_point_light("Inari_Alcove_SkyFill", (0.0, 19.0, 2.75), "#A6B2EE", 205.0, 1.2, col_rig)
    sky_fill.visible_glossy = False

    # Ema wooden plaque rack tucked flush against right courtyard wall (zero overlap with FoxStatue_R)
    add_box("Shrine_EmaRack", (1.76, 22.9, sz + 0.68), (0.08, 0.82, 0.92), mats["wood_trim"], col_l2, rot=(0, 0, 0.0), bevel=0.008)
    for e_i in range(4):
        add_box(f"Shrine_Ema_{e_i}", (1.70, 22.65 + e_i * 0.17, sz + 0.82), (0.03, 0.12, 0.16), mats["shironeri"], col_l2, rot=(0, 0, 0.0), bevel=0.003)

    shrine_light = None
    if mode == "climax":
        lx, ly, lz = -0.28, sy - 0.72, sz + 1.49
        place_prop_instance("Prop_Chochin_Kitsune", "Shrine_LitChochin", (lx, ly, lz), rot_z=math.radians(90), scale=0.76, target_col=col_l1)
        shrine_light = add_point_light("Inari_Kitsunebi_Light", (lx, sy - 0.76, sz + 1.34), "#FFA400", 260.0, 0.25, col_rig)
        puddle_bounce = add_point_light("Inari_Puddle_Bounce", (0.0, 20.6, 0.95), "#FF9A28", 115.0, 0.55, col_rig)
        puddle_bounce.visible_glossy = False
        rng = random.Random(2026)
        for sp_i in range(22):
            sx_p = rng.uniform(-1.35, 1.35)
            sy_p = rng.uniform(19.6, 23.2)
            sz_p = rng.uniform(0.35, 3.60)
            r_sp = rng.uniform(0.016, 0.034)
            bpy.ops.mesh.primitive_uv_sphere_add(segments=12, ring_count=8, radius=r_sp, location=(sx_p, sy_p, sz_p))
            sp_obj = bpy.context.active_object
            sp_obj.name = f"Kitsunebi_Spark_{sp_i}"
            sp_obj.data.materials.append(mats["emit_kitsune"])
            set_smooth(sp_obj)
            move_to_col(sp_obj, cols["Dynamic_Animated"])
    return shrine_light


def _add_bm_box(bm, cx, cy, cz, sx, sy, sz, mat_idx=0):
    hx, hy, hz = sx * 0.5, sy * 0.5, sz * 0.5
    v = [
        bm.verts.new((cx - hx, cy - hy, cz - hz)),
        bm.verts.new((cx + hx, cy - hy, cz - hz)),
        bm.verts.new((cx + hx, cy + hy, cz - hz)),
        bm.verts.new((cx - hx, cy + hy, cz - hz)),
        bm.verts.new((cx - hx, cy - hy, cz + hz)),
        bm.verts.new((cx + hx, cy - hy, cz + hz)),
        bm.verts.new((cx + hx, cy + hy, cz + hz)),
        bm.verts.new((cx - hx, cy + hy, cz + hz)),
    ]
    quads = [
        (v[0], v[3], v[2], v[1]),
        (v[4], v[5], v[6], v[7]),
        (v[0], v[1], v[5], v[4]),
        (v[1], v[2], v[6], v[5]),
        (v[2], v[3], v[7], v[6]),
        (v[3], v[0], v[4], v[7]),
    ]
    for q in quads:
        f = bm.faces.new(q)
        f.material_index = mat_idx


def _build_zakkyo_building(name, zx, zy, zw, zd, zh, idx, mats, cols, rng, facing_dir=-1):
    """Menara komersial Tokyo 4-6 lantai dalam 1 mesh multi-material + Prop_KanjiSign, AC, WaterTank & RoofVent."""
    col_ext = cols["Set_Extension"]
    wall_mat = mats["zakkyo_wall"] if idx % 3 == 0 else (mats["zakkyo_tile"] if idx % 3 == 1 else mats["zakkyo_plstr"])

    bm = bmesh.new()
    # Slot 0=wall, 1=frame_dark/rail, 2=win_warm, 3=win_cool, 4=win_dark, 5=balcony_slab
    _add_bm_box(bm, zx, zy, zh * 0.5, zw, zd, zh, mat_idx=0)
    # Corner vertical structural pilasters + rooftop parapet walls
    for sx_s in (-1, 1):
        for sy_s in (-1, 1):
            _add_bm_box(bm, zx + sx_s * (zw * 0.48), zy + sy_s * (zd * 0.48), zh * 0.5, 0.34, 0.34, zh + 0.15, mat_idx=1)
    _add_bm_box(bm, zx, zy - zd * 0.47, zh + 0.38, zw + 0.14, 0.24, 0.76, mat_idx=0)
    _add_bm_box(bm, zx, zy + zd * 0.47, zh + 0.38, zw + 0.14, 0.24, 0.76, mat_idx=0)
    _add_bm_box(bm, zx - zw * 0.47, zy, zh + 0.38, 0.24, zd + 0.14, 0.76, mat_idx=0)
    _add_bm_box(bm, zx + zw * 0.47, zy, zh + 0.38, 0.24, zd + 0.14, 0.76, mat_idx=0)

    # Rooftop elevator penthouse + steel mast
    _add_bm_box(bm, zx - zw * 0.20, zy - facing_dir * zd * 0.15, zh + 0.95, zw * 0.36, zd * 0.36, 1.9, mat_idx=1)
    _add_bm_box(bm, zx - zw * 0.20, zy - facing_dir * zd * 0.15, zh + 3.1, 0.08, 0.08, 2.6, mat_idx=1)

    n_floors = int(zh // 3.0)
    fd = 1.0 if facing_dir > 0 else -1.0
    fy_front = zy + fd * zd * 0.50
    for fl in range(1, n_floors):
        fz = fl * 3.0
        # Protruding horizontal floor cornice belt around building
        _add_bm_box(bm, zx, zy, fz - 1.42, zw + 0.20, zd + 0.20, 0.18, mat_idx=1)

        # Multi-pane framed windows across facing wall + inward face facing alley
        if fl >= 1:
            bay_w = (zw - 0.85) / 3.0
            for b in range(3):
                bx = zx - (zw * 0.5 - 0.42 - bay_w * 0.5) + b * bay_w
                _add_bm_box(bm, bx, fy_front + fd * 0.03, fz, bay_w * 0.82, 0.10, 1.32, mat_idx=1)
                r_roll = (idx * 7 + fl * 5 + b * 3) % 10
                w_idx = 2 if r_roll in (0, 2, 5, 7) else (3 if r_roll in (1, 8) else 4)
                _add_bm_box(bm, bx, fy_front + fd * 0.06, fz, bay_w * 0.68, 0.05, 1.12, mat_idx=w_idx)
                _add_bm_box(bm, bx, fy_front + fd * 0.09, fz, 0.06, 0.06, 1.14, mat_idx=1)

            # Side windows facing alley X=0 on towers flanking corridor
            in_dir = 1.0 if zx < 0 else -1.0
            fx_side = zx + in_dir * zw * 0.50
            for sb in range(2):
                sby = zy - zd * 0.25 + sb * zd * 0.50
                _add_bm_box(bm, fx_side + in_dir * 0.03, sby, fz, 0.10, 1.25, 1.28, mat_idx=1)
                r_s = (idx * 3 + fl + sb * 2) % 6
                w_s = 2 if r_s in (0, 3) else (3 if r_s == 1 else 4)
                _add_bm_box(bm, fx_side + in_dir * 0.06, sby, fz, 0.05, 1.05, 1.08, mat_idx=w_s)

        # Protruding metal balcony & safety railings on alternating floors
        if fl >= 2 and (fl + idx) % 2 == 0:
            _add_bm_box(bm, zx, fy_front + fd * 0.34, fz - 0.72, zw * 0.76, 0.62, 0.10, mat_idx=5)
            _add_bm_box(bm, zx, fy_front + fd * 0.62, fz - 0.02, zw * 0.76, 0.05, 0.06, mat_idx=1)
            for rx_i in range(6):
                rx = zx - zw * 0.34 + rx_i * (zw * 0.68 / 5.0)
                _add_bm_box(bm, rx, fy_front + fd * 0.62, fz - 0.36, 0.05, 0.05, 0.66, mat_idx=1)

        # Exterior steel zigzag fire escape stairs on facing-inner corner of midground hero towers
        if idx in (0, 1, 3, 4, 6, 8) and fl >= 1:
            ex_x = zx + (zw * 0.35 if zx < 0 else -zw * 0.35)
            _add_bm_box(bm, ex_x, fy_front + fd * 0.32, fz - 1.35, 1.15, 0.62, 0.08, mat_idx=1)
            _add_bm_box(bm, ex_x, fy_front + fd * 0.60, fz - 0.85, 1.15, 0.04, 0.05, mat_idx=1)

    # Vertical exterior galvanized exhaust/drain riser pipe along side
    pipe_x = zx + (zw * 0.44 if zx < 0 else -zw * 0.44)
    _add_bm_box(bm, pipe_x, fy_front + fd * 0.08, zh * 0.48, 0.14, 0.14, zh * 0.92, mat_idx=1)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(f"{name}_Mesh")
    bm.to_mesh(mesh); bm.free()
    obj = bpy.data.objects.new(name, mesh)
    for m in (wall_mat, mats["win_frame"], mats["emit_train"], mats["emit_kanban_c"], mats["win_dark"], mats["concrete"]):
        obj.data.materials.append(m)
    move_to_col(obj, col_ext)

    # Populate rooftop & signage with our realistic-poly library props!
    if idx % 2 == 0:
        place_prop_instance("Prop_WaterTank", f"{name}_WaterTank", (zx + zw * 0.22, zy + fd * zd * 0.14, zh), rot_z=rng.uniform(0, 3.14), scale=0.88, target_col=col_ext)
    if idx in (1, 2, 4, 6, 7, 9, 11, 13):
        place_prop_instance("Prop_RoofVent", f"{name}_RoofVent", (zx + zw * 0.18, zy - fd * zd * 0.18, zh), rot_z=rng.uniform(0, 3.14), scale=0.95, target_col=col_ext)
    if idx in (0, 2, 3, 5, 6, 7, 8):
        in_dir = 1.0 if zx < 0 else -1.0
        place_prop_instance("Prop_KanjiSign", f"{name}_KanjiSign", (zx + in_dir * (zw * 0.50 + 0.05), zy + fd * zd * 0.28, zh * 0.48), rot_z=(0.0 if in_dir > 0 else math.pi), scale=1.45, target_col=col_ext)


def _build_brick_viaduct_and_shops(vy, mats, cols):
    """Membangun jembatan kereta bata ber-3 lengkungan & kedai yakitori bercahaya di bawah rel."""
    col_ext = cols["Set_Extension"]
    bm = bmesh.new()
    # Masonry viaduct walls with genuine vaulted semicircular arch openings!
    # Main central alley opening x in [-4.4, +4.4], flanking shopfront arches at [-13.5, -7.5] and [+7.5, +13.5]
    # Vertical brick piers around openings (from y = vy-1.8 to vy+1.8, height z=0..7.5)
    pier_spans = [(-22.0, -14.2), (-7.2, -4.6), (4.6, 7.2), (14.2, 22.0)]
    for x0, x1 in pier_spans:
        _add_bm_box(bm, 0.5 * (x0 + x1), vy, 3.75, x1 - x0, 3.8, 7.5, mat_idx=0)
        # Concrete pier base plinth & capital belt
        _add_bm_box(bm, 0.5 * (x0 + x1), vy, 0.25, (x1 - x0) + 0.16, 4.0, 0.5, mat_idx=1)
        _add_bm_box(bm, 0.5 * (x0 + x1), vy, 6.20, (x1 - x0) + 0.16, 4.0, 0.28, mat_idx=1)

    # Vaulted arch lintels above shop openings (-14.2..-7.2 and 7.2..14.2) + stone arch blocks
    for a_cx, span_w in ((-10.7, 7.0), (10.7, 7.0)):
        _add_bm_box(bm, a_cx, vy, 6.35, span_w, 3.8, 2.3, mat_idx=0)
        r_arch = 3.1
        segs = 10
        for s_i in range(segs):
            th0 = math.pi * (s_i / float(segs))
            th1 = math.pi * ((s_i + 1) / float(segs))
            th_mid = 0.5 * (th0 + th1)
            ax_b = a_cx + math.cos(th_mid) * r_arch
            az_b = 2.6 + math.sin(th_mid) * 2.2
            _add_bm_box(bm, ax_b, vy - 1.92, az_b, 0.72, 0.16, 0.48, mat_idx=1)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    vmesh = bpy.data.meshes.new("Viaduct_BrickArches_Mesh")
    bm.to_mesh(vmesh); bm.free()
    vobj = bpy.data.objects.new("Viaduct_BrickArches", vmesh)
    vobj.data.materials.append(mats["brick_arch"])
    vobj.data.materials.append(mats["concrete"])
    move_to_col(vobj, col_ext)

    # Warm illuminated izakaya/yakitori shopfronts tucked INSIDE the brick arches on both sides of alley mouth!
    for s_tag, sx in (("L", -10.7), ("R", 10.7)):
        add_box(f"GadoShop_Shell_{s_tag}", (sx, vy - 0.1, 2.1), (6.4, 3.2, 4.2), mats["wood_dark"], col_ext, bevel=0.015)
        add_box(f"GadoShop_Shoji_{s_tag}", (sx, vy - 1.72, 1.55), (4.6, 0.08, 1.95), mats["emit_shoji"], col_ext, bevel=0.0)
        for p_i in range(-2, 3):
            add_box(f"GadoShop_Post_{s_tag}_{p_i}", (sx + p_i * 1.15, vy - 1.74, 1.55), (0.12, 0.12, 2.40), mats["wood_trim"], col_ext, bevel=0.008)
        place_prop_instance("Prop_Chochin", f"GadoShop_ChochinL_{s_tag}", (sx - 1.5, vy - 1.92, 2.75), rot_z=0.0, scale=1.1, target_col=col_ext)
        place_prop_instance("Prop_Chochin", f"GadoShop_ChochinR_{s_tag}", (sx + 1.5, vy - 1.92, 2.75), rot_z=0.0, scale=1.1, target_col=col_ext)
        place_prop_instance("Prop_ACUnit_Rusted", f"GadoShop_AC_{s_tag}", (sx + 2.4, vy - 1.85, 0.0), rot_z=0.0, scale=1.0, target_col=col_ext)


def _build_skyline_and_spire(mats, cols):
    """Background Dressing 360 deg: Gedung Tokyo bertingkat bertangga + Menara Komunikasi Rangka Kisi 115 m."""
    col_bg = cols["Background_Dressing"]
    rng = random.Random(77)

    # Stepped terraced skyscrapers across 360 deg concentric horizon rings (95..235 m)
    arc_ranges = ((-82.0, 82.0), (100.0, 260.0))
    for r_dist, count, h_min, h_max in ((95.0, 20, 18.0, 36.0), (165.0, 26, 26.0, 50.0), (235.0, 28, 32.0, 62.0)):
        for arc_i, (a0, a1) in enumerate(arc_ranges):
            for k in range(count):
                ang = math.radians(a0 + (a1 - a0) * k / max(1, count - 1))
                bx = r_dist * math.sin(ang)
                by = r_dist * math.cos(ang)
                bh = rng.uniform(h_min, h_max)
                bw = rng.uniform(11.0, 19.0)
                bd = rng.uniform(11.0, 17.0)
                bm = bmesh.new()
                _add_bm_box(bm, bx, by, bh * 0.25, bw * 1.15, bd * 1.15, bh * 0.50, mat_idx=0)
                _add_bm_box(bm, bx, by, bh * 0.62, bw * 0.92, bd * 0.92, bh * 0.45, mat_idx=0)
                _add_bm_box(bm, bx, by, bh * 0.90, bw * 0.70, bd * 0.70, bh * 0.20, mat_idx=0)
                _add_bm_box(bm, bx, by, bh + 1.8, bw * 0.35, bd * 0.35, 3.6, mat_idx=0)
                if k % 2 == 0:
                    _add_bm_box(bm, bx, by, bh + 6.5, 0.38, 0.38, 7.5, mat_idx=0)
                face_in = -1.0 if by >= 0.0 else 1.0
                for sb_z in (bh * 0.38, bh * 0.56, bh * 0.72, bh * 0.88):
                    if (k + int(sb_z)) % 3 == 0:
                        _add_bm_box(bm, bx, by + face_in * bd * 0.47, sb_z, bw * 0.66, 0.15, 0.65, mat_idx=1)
                if bh > 50.0 and k % 3 == 0:
                    _add_bm_box(bm, bx, by, bh + 4.2, 0.75, 0.75, 0.75, mat_idx=2)

                bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
                mesh = bpy.data.meshes.new(f"Skyline_{int(r_dist)}_{arc_i}_{k}_Mesh")
                bm.to_mesh(mesh); bm.free()
                sobj = bpy.data.objects.new(f"Skyline_{int(r_dist)}_{arc_i}_{k}", mesh)
                for m in (mats["skyline_dark"], mats["skyline_band"], mats["emit_red"]):
                    sobj.data.materials.append(m)
                move_to_col(sobj, col_bg)

    # Landmark Tokyo Communications Truss Tower at (28.0, 185.0, 0.0), height 115 m
    tx, ty = 28.0, 185.0
    bm_t = bmesh.new()
    tiers = [(0.0, 10.5, 42.0, 4.8), (42.0, 4.8, 76.0, 2.6), (76.0, 2.6, 100.0, 1.4)]
    for z0, w0, z1, w1 in tiers:
        for sx_s in (-1, 1):
            for sy_s in (-1, 1):
                # Slanted corner leg approximated by 2 stepped lattice segments
                xm, ym, zm = 0.5 * (w0 + w1) * sx_s, 0.5 * (w0 + w1) * sy_s, 0.5 * (z0 + z1)
                _add_bm_box(bm_t, tx + xm, ty + ym, zm, 0.85, 0.85, (z1 - z0), mat_idx=0)
        for z_ring in (z0 + 8.0, 0.5 * (z0 + z1), z1 - 4.0):
            t_r = (z_ring - z0) / max(1.0, (z1 - z0))
            wr = (w0 * (1.0 - t_r) + w1 * t_r) * 2.0
            _add_bm_box(bm_t, tx, ty, z_ring, wr, wr, 0.8, mat_idx=0)
    # Main & Upper observation decks + glowing amber ring + spire + red aviation beacon
    _add_bm_box(bm_t, tx, ty, 44.0, 12.5, 12.5, 5.2, mat_idx=0)
    _add_bm_box(bm_t, tx, ty, 44.0, 12.8, 12.8, 1.2, mat_idx=1)
    _add_bm_box(bm_t, tx, ty, 78.0, 7.8, 7.8, 3.6, mat_idx=0)
    _add_bm_box(bm_t, tx, ty, 108.0, 0.7, 0.7, 16.0, mat_idx=0)
    _add_bm_box(bm_t, tx, ty, 116.5, 1.2, 1.2, 1.4, mat_idx=2)
    bmesh.ops.recalc_face_normals(bm_t, faces=bm_t.faces)
    tm = bpy.data.meshes.new("Tokyo_CommSpire_Mesh")
    bm_t.to_mesh(tm); bm_t.free()
    tobj = bpy.data.objects.new("Tokyo_CommSpire", tm)
    for m in (mats["skyline_dark"], mats["emit_kitsune"], mats["emit_red"]):
        tobj.data.materials.append(m)
    move_to_col(tobj, col_bg)


def _build_set_extension_and_skyline(mats, cols):
    """Zona 2 & 3: Jalan silang gādo-shita, jembatan rel lengkung bata, kereta komuter detail, zakkyo & Tokyo spire."""
    col_ext = cols["Set_Extension"]
    col_bg = cols["Background_Dressing"]
    col_dyn = cols["Dynamic_Animated"]

    # Outer wet ground plane (full 360 deg city coverage)
    add_box("City_GroundPlane", (0.0, 0.0, -0.06), (460.0, 460.0, 0.10), mats["asphalt"], col_bg, bevel=0.0)

    # Gādo-shita Cross-Street stone sidewalks & vintage Street Lamps
    add_box("CrossStreet_Sidewalk_Near", (0.0, 25.4, 0.025), (36.0, 1.2, 0.05), mats["concrete"], col_ext, bevel=0.008)
    for lx_s in (-10.0, -3.9, 3.9, 10.0):
        place_prop_instance("Prop_StreetLamp", f"Gado_StreetLamp_{lx_s:.1f}", (lx_s, 25.5, 0.05), rot_z=0.0, scale=1.0, target_col=col_ext)

    # Detailed Brick Arch Viaduct + Izakaya Shops beneath arches + Steel Girder Bridge & Track
    vy = 29.0
    _build_brick_viaduct_and_shops(vy, mats, cols)

    # Riveted I-beam steel bridge span with top/bottom flanges, vertical stiffeners & handrails
    add_box("Viaduct_SteelSpan_Web", (0.0, vy, 7.35), (14.4, 4.1, 1.25), mats["iron_rust"], col_ext, bevel=0.02)
    add_box("Viaduct_SteelFlange_Bot", (0.0, vy, 6.72), (14.6, 4.35, 0.14), mats["black_matte"], col_ext, bevel=0.01)
    add_box("Viaduct_SteelFlange_Top", (0.0, vy, 7.98), (14.6, 4.35, 0.14), mats["black_matte"], col_ext, bevel=0.01)
    for st_i in range(-6, 7):
        add_box(f"Viaduct_Stiffener_{st_i}", (st_i * 1.15, vy - 2.10, 7.35), (0.08, 0.14, 1.20), mats["iron_rust"], col_ext, bevel=0.005)
    for sx in (-4.8, 4.8):
        add_box(f"Viaduct_Col_{sx}", (sx, vy, 3.6), (0.55, 0.65, 7.2), mats["iron_rust"], col_ext, bevel=0.02)

    add_box("Viaduct_DeckSlab", (0.0, vy, 8.15), (90.0, 4.8, 0.36), mats["concrete"], col_ext, bevel=0.02)
    # Track sleepers + twin steel rails (z=8.34) + front bridge safety handrails
    for r_y in (vy - 0.54, vy + 0.54):
        add_box(f"Viaduct_Rail_{r_y:.2f}", (0.0, r_y, 8.36), (86.0, 0.08, 0.08), mats["iron_rust"], col_ext, bevel=0.005)
    for sl_i in range(-35, 36):
        add_box(f"Viaduct_Sleeper_{sl_i}", (sl_i * 0.95, vy, 8.33), (0.22, 2.0, 0.06), mats["wood_dark"], col_ext, bevel=0.004)
    add_box("Viaduct_HandrailTop_F", (0.0, vy - 2.30, 9.25), (86.0, 0.06, 0.06), mats["iron_rust"], col_ext, bevel=0.005)
    add_box("Viaduct_HandrailMid_F", (0.0, vy - 2.30, 8.80), (86.0, 0.04, 0.04), mats["iron_rust"], col_ext, bevel=0.004)
    for hr_i in range(-14, 15):
        add_box(f"Viaduct_HandrailPost_{hr_i}", (hr_i * 2.5, vy - 2.30, 8.80), (0.06, 0.06, 0.96), mats["iron_rust"], col_ext, bevel=0.005)

    # Overhead railway catenary gantries & live power contact wires touching train pantograph height (~11.92)
    for gx in (-12.0, 0.0, 12.0):
        add_box(f"Viaduct_GantryP_F_{gx}", (gx, vy - 2.25, 10.2), (0.22, 0.22, 3.8), mats["iron_rust"], col_ext, bevel=0.01)
        add_box(f"Viaduct_GantryP_R_{gx}", (gx, vy + 2.25, 10.2), (0.22, 0.22, 3.8), mats["iron_rust"], col_ext, bevel=0.01)
        add_box(f"Viaduct_GantryCross_{gx}", (gx, vy, 12.05), (0.22, 4.70, 0.22), mats["iron_rust"], col_ext, bevel=0.01)
    add_box("Viaduct_GantryBeam", (0.0, vy - 2.25, 12.05), (36.0, 0.20, 0.22), mats["iron_rust"], col_ext, bevel=0.01)
    add_catenary_cable("Train_ContactWire", (-36.0, vy, 11.88), (36.0, vy, 11.88), 0.04, 0.014, mats["black_matte"], col_ext, steps=16)
    add_catenary_cable("Train_MessengerWire", (-36.0, vy, 12.35), (36.0, vy, 12.35), 0.18, 0.012, mats["black_matte"], col_ext, steps=16)

    # 4-Car Realistic-Poly Japanese Commuter Train (JR Yellow-Stripe, glowing windows + passenger silhouettes + pantographs!)
    train_root = bpy.data.objects.new("GadoShita_CommuterTrain", None)
    col_dyn.objects.link(train_root)
    for c_i in range(4):
        cx = -16.725 + c_i * 11.15
        car_inst = place_prop_instance("Prop_TrainCar", f"Train_Car_{c_i}", (cx, vy, 8.38), rot_z=0.0, scale=1.0, target_col=col_dyn)
        car_inst.parent = train_root

    # Side-alley Fumikiri crossing visible at right gap (x=6.2, y=18.2)
    add_cyl("Fumikiri_Post", (6.2, 18.2, 1.3), 0.09, 2.6, mats["safety_yel"], col_ext, seg=12)
    add_box("Fumikiri_Arm", (6.2, 17.2, 1.15), (0.08, 2.4, 0.09), mats["safety_yel"], col_ext, rot=(0.08, 0, 0), bevel=0.006)
    add_cyl("Fumikiri_LampL", (6.05, 18.2, 2.25), 0.11, 0.10, mats["emit_red"], col_ext, rot=(0, math.pi / 2, 0), seg=12)
    add_cyl("Fumikiri_LampR", (6.05, 18.45, 2.25), 0.11, 0.10, mats["emit_red"], col_ext, rot=(0, math.pi / 2, 0), seg=12)

    # Midground 4-6 story Articulated Zakkyo Commercial Towers
    rng = random.Random(77)
    zakkyo_specs = [
        (-8.2, 4.5, 15.0), (-8.5, 13.5, 17.5), (-9.0, 22.5, 15.5),
        (8.4, 5.0, 16.5),  (9.2, 12.2, 18.5),  (8.8, 23.0, 14.5),
        (-7.5, 39.0, 18.0), (0.5, 42.5, 21.0), (8.2, 40.5, 19.5),
        (-16.0, 44.0, 22.0), (16.5, 46.0, 20.5),
        (-12.0, 58.0, 24.0), (4.5, 60.0, 26.0), (15.0, 58.0, 23.0),
    ]
    for z_i, (zx, zy, zh) in enumerate(zakkyo_specs):
        zw = rng.uniform(4.4, 6.2)
        zd = rng.uniform(4.4, 6.0)
        _build_zakkyo_building(f"Zakkyo_{z_i}", zx, zy, zw, zd, zh, z_i, mats, cols, rng, facing_dir=-1)

    _build_south_set_extension(mats, cols, rng)
    _build_skyline_and_spire(mats, cols)
    return train_root


def _build_south_set_extension(mats, cols, rng):
    """Zona Set Extension & Background Dressing sisi selatan (-Y) menutup ujung belakang gang secara penuh."""
    col_ext = cols["Set_Extension"]
    col_l2 = cols["L2_Storytelling"]
    col_rig = cols["Col_Rig"]

    # 1. Extended South Kyō-Machiya Bays (y = -7.0 & -12.5) without heavy cloth overhead
    for s_i, by in enumerate((-7.0, -12.5)):
        _build_machiya_bay(f"Machiya_S_L_{s_i}", -4.35, by, -1.0, mats, cols, s_i, enable_cloth=False)
        _build_machiya_bay(f"Machiya_S_R_{s_i}",  4.35, by,  1.0, mats, cols, s_i + 1, enable_cloth=False)

    # 2. South Denchū utility poles & overhead catenary cables
    south_poles = [(-2.05, -5.2), (2.05, -11.4)]
    for sp_i, (px, py) in enumerate(south_poles):
        _build_denchu_pole(f"Denchu_S_{sp_i}", px, py, mats, col_ext, col_l2)
    south_cables = [
        ((-2.05, 1.5, 7.8),  (-2.05, -5.2, 7.8), 0.38),
        ((-2.05, 1.5, 7.0),  (-2.05, -5.2, 7.0), 0.48),
        ((-2.05, -5.2, 7.8), (2.05, -11.4, 7.8), 0.42),
        ((-2.05, -5.2, 7.1), (2.05, -11.4, 7.1), 0.56),
        ((-2.45, -6.5, 6.3), (2.45, -6.8, 6.4),  0.34),
        ((-2.45, -12.2, 6.2),(2.45, -12.0, 6.3), 0.36),
    ]
    for sc_i, (p0, p1, sag) in enumerate(south_cables):
        add_catenary_cable(f"AlleyCable_S_{sc_i}", p0, p1, sag, 0.014, mats["black_matte"], col_ext)

    # 3. South Alley Storytelling Curb Clutter (strictly |x| >= 1.72, clear corridor)
    _build_vending_machine("Vending_S_L", (-1.84, -10.4, 0.0), 1.0, 1.30, col_ext, col_rig)
    place_prop_instance("Prop_Bicycle", "Bike_S_L", (-1.72, -4.8, 0.0), rot_z=math.radians(176.0), scale=0.98, target_col=col_ext)
    place_prop_instance("Prop_Bicycle", "Bike_S_R", (1.72, -8.8, 0.0), rot_z=math.radians(-6.0), scale=1.0, target_col=col_ext)
    _build_shitsugaiki("Shitsugaiki_S_0", (-2.02, -6.2, 0.06), 1.0, True, mats, col_ext, scale=0.98)
    _build_shitsugaiki("Shitsugaiki_S_1", (2.02, -9.8, 0.06), -1.0, False, mats, col_ext, scale=0.96)
    place_prop_instance("Prop_PottedPlant", "PottedPlant_S_0", (-1.82, -8.2, 0.06), rot_z=0.6, scale=0.95, target_col=col_ext)
    place_prop_instance("Prop_PottedPlant", "PottedPlant_S_1", (1.82, -5.2, 0.06), rot_z=-1.2, scale=0.90, target_col=col_ext)
    place_prop_instance("Prop_SakeBarrel", "SakeBarrel_S_0", (1.84, -11.8, 0.06), rot_z=math.radians(-18), scale=0.82, target_col=col_ext)
    place_prop_instance("Prop_SakeBarrel", "SakeBarrel_S_1", (1.84, -12.4, 0.06), rot_z=math.radians(12), scale=0.82, target_col=col_ext)

    # 4. Iconic Japanese Shōtengai / Yokocho Entrance Archway (y = -15.6 m) + Cross-Street
    ay = -15.6
    for sx in (-2.25, 2.25):
        add_box(f"Shotengai_Col_{sx:.1f}", (sx, ay, 2.7), (0.38, 0.38, 5.4), mats["iron_rust"], col_ext, bevel=0.015)
        add_box(f"Shotengai_Plinth_{sx:.1f}", (sx, ay, 0.35), (0.52, 0.52, 0.70), mats["concrete"], col_ext, bevel=0.012)
    add_box("Shotengai_ArchBeam", (0.0, ay, 5.15), (5.1, 0.42, 0.85), mats["iron_rust"], col_ext, bevel=0.015)
    add_box("Shotengai_ArchSignGlow", (0.0, ay + 0.19, 5.15), (2.7, 0.08, 0.58), mats["emit_shoji"], col_ext, bevel=0.005)
    for m_i in range(-3, 4):
        add_box(f"Shotengai_SignMullion_{m_i}", (m_i * 0.42, ay + 0.24, 5.15), (0.05, 0.04, 0.62), mats["wood_dark"], col_ext, bevel=0.003)
    for lc_i, lx_c in enumerate((-1.6, -0.6, 0.6, 1.6)):
        place_prop_instance("Prop_Chochin", f"Shotengai_ArchChochin_{lc_i}", (lx_c, ay + 0.16, 4.68), rot_z=0.0, scale=1.05, target_col=col_ext)

    # South cross-street sidewalk & street lamps
    add_box("CrossStreet_Sidewalk_South", (0.0, -18.5, 0.025), (44.0, 1.6, 0.05), mats["concrete"], col_ext, bevel=0.008)
    for lx_s, ly_s in ((-3.2, -16.4), (3.2, -16.4), (-9.5, -18.6), (9.5, -18.6)):
        place_prop_instance("Prop_StreetLamp", f"South_StreetLamp_{lx_s:.1f}", (lx_s, ly_s, 0.05), rot_z=math.pi, scale=1.0, target_col=col_ext)

    # 5. 10 Articulated Southern Zakkyo Commercial Towers closing -Y axis cleanly
    south_zakkyo_specs = [
        (0.2,  -27.5, 19.0),   # Hero building directly centered behind entrance archway
        (-6.5, -24.5, 16.5),
        (6.8,  -25.0, 17.5),
        (-13.5,-26.0, 15.0),
        (13.8, -26.5, 16.0),
        (-8.5, -14.0, 15.5),
        (8.6,  -13.5, 16.5),
        (-5.5, -39.0, 22.0),
        (6.0,  -40.5, 24.0),
        (0.0,  -48.0, 26.0),
    ]
    for sz_i, (zx, zy, zh) in enumerate(south_zakkyo_specs):
        zw = rng.uniform(4.6, 6.4)
        zd = rng.uniform(4.4, 6.0)
        _build_zakkyo_building(f"Zakkyo_S_{sz_i}", zx, zy, zw, zd, zh, sz_i + 1, mats, cols, rng, facing_dir=1)


def audit_anti_clipping(scene):
    """Memeriksa potensi tumpang-tindih (clipping) objek penting dan batas koridor pejalan kaki."""
    bpy.context.view_layer.update()

    def bbox_of(name):
        o = bpy.data.objects.get(name)
        if not o:
            return None
        if o.type == "MESH" and o.data and len(o.data.vertices) > 0:
            pts = [o.matrix_world @ Vector(b) for b in o.bound_box]
        elif o.instance_type == "COLLECTION" and o.instance_collection:
            pts = []
            for ch in o.instance_collection.objects:
                if ch.type == "MESH" and len(ch.data.vertices) > 0:
                    for b in ch.bound_box:
                        pts.append(o.matrix_world @ (ch.matrix_world @ Vector(b)))
        else:
            return None
        if not pts:
            return None
        return (
            Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts))),
            Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts))),
        )

    def overlap_3d(a, b, tol=0.02):
        mnA, mxA = a
        mnB, mxB = b
        ox = min(mxA.x, mxB.x) - max(mnA.x, mnB.x)
        oy = min(mxA.y, mxB.y) - max(mnA.y, mnB.y)
        oz = min(mxA.z, mxB.z) - max(mnA.z, mnB.z)
        if ox > tol and oy > tol and oz > tol:
            return min(ox, oy, oz)
        return 0.0

    pairs = [
        ("Inari_Torii_Gate", "Inari_SideWall_L"),
        ("Inari_Torii_Gate", "Inari_SideWall_R"),
        ("Inari_Main_Shrine", "Inari_RearWall_Body"),
        ("Shrine_EmaRack", "Inari_FoxStatue_R"),
        ("Shrine_EmaRack", "Inari_Main_Shrine"),
        ("Shrine_LanternHook", "Inari_Main_Shrine"),
        ("Vending_R", "Vending_R_Bins"),
        ("Vending_L", "Vending_L_Bins"),
        ("Bike_R", "Vending_R"),
        ("Bike_L", "Shitsugaiki_0"),
        ("Bike_L", "MenuBoard_L"),
        ("PottedPlant_1", "Vending_R_Bins"),
        ("PottedPlant_2", "Shrine_Sake_0"),
        ("Crate_L1", "Crate_L3"),
    ]
    if bpy.data.objects.get("Shrine_LitChochin"):
        pairs.append(("Shrine_LitChochin", "Shrine_Bell"))
        pairs.append(("Shrine_LitChochin", "Shrine_BellRope"))

    issues = []
    for n1, n2 in pairs:
        b1, b2 = bbox_of(n1), bbox_of(n2)
        if not b1 or not b2:
            continue
        ov = overlap_3d(b1, b2, tol=0.02)
        if ov > 0.0:
            issues.append(f"OVERLAP {n1} vs {n2}: {ov:.3f}m")

    # Check corridor clearance [-1.10, +1.10] for curb props (y in -2..19)
    corridor_props = [
        "Vending_R", "Vending_L", "Vending_R_Bins", "Vending_L_Bins",
        "Bike_R", "Bike_L", "MenuBoard_R", "MenuBoard_L",
        "PottedPlant_0", "PottedPlant_1", "PottedPlant_2", "PottedPlant_3",
        "SakeBarrel_L_0", "SakeBarrel_L_1", "Nobori_0_Cloth", "Nobori_1_Cloth", "Nobori_2_Cloth", "Nobori_3_Cloth",
    ]
    for cname in corridor_props:
        bb = bbox_of(cname)
        if not bb:
            continue
        mn, mx = bb
        # Prop is either strictly right (mn.x >= 1.15) or strictly left (mx.x <= -1.15)
        if not (mn.x >= 1.15 or mx.x <= -1.15):
            issues.append(f"CORRIDOR_INTRUSION {cname}: x=[{mn.x:.2f}, {mx.x:.2f}]")

    print(f"Anti-Clipping Audit: checked {len(pairs)} prop pairs & {len(corridor_props)} corridor bounds -> issues={len(issues)}")
    for iss in issues:
        print("  WARN:", iss)
    return issues


def build_env_yokocho(scene, mode="twilight"):
    """Membangun lingkungan lengkap Omagatoki (twilight atau climax) dan mengembalikan info dict."""
    root_col, subs = ensure_env_hierarchy("Col_Env", scene=scene)
    col_rig = ensure_col("Col_Rig_And_Lights", scene=scene)
    subs["Col_Rig"] = col_rig

    load_prop_library()
    mats = _create_mats()
    setup_omagatoki_sky_and_lights(scene, col_rig, mode=mode)

    # Gentle twilight breeze Force Fields driving real Cloth physics on noren & vertical shop banners
    bpy.ops.object.effector_add(type="WIND", location=(0.0, -4.0, 2.2), rotation=(math.radians(-78.0), 0.0, math.radians(-18.0)))
    wind = bpy.context.active_object
    wind.name = "Yokocho_Twilight_Wind"
    wind.field.strength = 3.8
    wind.field.noise = 0.85
    wind.field.flow = 0.65
    move_to_col(wind, col_rig)

    bpy.ops.object.effector_add(type="TURBULENCE", location=(0.0, 8.0, 2.0))
    turb = bpy.context.active_object
    turb.name = "Yokocho_Cloth_Turbulence"
    turb.field.strength = 1.6
    turb.field.size = 1.4
    turb.field.noise = 0.5
    move_to_col(turb, col_rig)

    # 1. Wet Asphalt Road (seamless multi-scale puddle reflections) + Sokkō Gutters
    add_box("Yokocho_Road_Asphalt", (0.0, 2.0, -0.025), (5.0, 52.0, 0.05), mats["asphalt"], subs["Arch_Shell"], bevel=0.0)
    for s, sx in (("L", -1.92), ("R", 1.92)):
        add_box(f"Sokko_Curb_{s}", (sx, 2.5, 0.03), (0.48, 45.0, 0.06), mats["concrete"], subs["Arch_Shell"], bevel=0.008)
    add_box("Sokko_GrateFrame_SH07", (-1.58, 14.8, 0.004), (0.38, 1.15, 0.012), mats["iron_rust"], subs["L1_Hero"], bevel=0.003)
    for g_i in range(9):
        add_box(f"Sokko_Bar_{g_i}", (-1.58, 14.32 + g_i * 0.12, 0.010), (0.34, 0.035, 0.012), mats["iron_rust"], subs["L1_Hero"], bevel=0.002)

    for m_i, (mx, my, m_rz) in enumerate(((0.42, 5.4, 0.25), (-0.34, 11.9, 1.85))):
        place_prop_instance("Prop_Manhole", f"Manhole_{m_i}", (mx, my, -0.008), rot_z=m_rz, scale=(1.0, 1.0, 0.22), target_col=subs["L3_MicroClutter"])

    # 2. Left & Right Kyō-Machiya 2-Story Shop-Houses
    left_ys = (-1.5, 4.0, 9.5, 15.0)
    right_ys = (-1.5, 4.0, 9.5, 14.8)
    for i, by in enumerate(left_ys):
        _build_machiya_bay(f"Machiya_L_{i}", -4.35, by, -1.0, mats, subs, i)
    for i, by in enumerate(right_ys):
        _build_machiya_bay(f"Machiya_R_{i}", 4.35, by, 1.0, mats, subs, i)

    # 3. Vertical Cloth-Physics Shop Banners (Nobori) strictly clear of ground props
    _build_nobori_banner("Nobori_0", -2.30,  2.35,  1.0, mats["noren_indigo"], mats, subs)
    _build_nobori_banner("Nobori_1", -2.30,  7.65,  1.0, mats["noren_red"],    mats, subs)
    _build_nobori_banner("Nobori_2", -2.30, 15.85,  1.0, mats["banner_teal"],  mats, subs)
    _build_nobori_banner("Nobori_3",  2.30,  7.05, -1.0, mats["banner_ochre"], mats, subs)

    # 4. 10-30-60 Realistic-Poly Urban Clutter Clusters (Anti-Clipping Verified Spacing)
    _build_vending_machine("Vending_R", (1.84, 5.8, 0.0), -1.0, -1.30, subs["L2_Storytelling"], col_rig)
    _build_vending_machine("Vending_L", (-1.84, 11.2, 0.0), 1.0, 1.30, subs["L2_Storytelling"], col_rig)

    place_prop_instance("Prop_PlasticCrate_Yel", "Crate_L1", (-1.80, 13.45, 0.0), rot_z=0.14, scale=0.85, target_col=subs["L2_Storytelling"])
    place_prop_instance("Prop_BeerCrateBottles", "Crate_L2", (-1.80, 13.45, 0.26), rot_z=-0.08, scale=0.92, target_col=subs["L2_Storytelling"])
    place_prop_instance("Prop_PlasticCrate_Blu", "Crate_L3", (-1.80, 14.12, 0.0), rot_z=-0.16, scale=0.85, target_col=subs["L2_Storytelling"])
    place_prop_instance("Prop_BeerCrateBottles", "Crate_R1", (1.80, 15.85, 0.0), rot_z=math.radians(82), scale=0.95, target_col=subs["L2_Storytelling"])

    for a_i, (ax, ay, in_dir, rusted, scl) in enumerate((
        (-2.02, 1.2,  1.0, False, 1.00), (2.02, 2.4, -1.0, True,  0.96),
        (-2.02, 7.2,  1.0, True,  1.02), (2.02, 11.8,-1.0, False, 0.98),
        (-2.02, 16.4, 1.0, False, 0.95), (2.02, 16.8,-1.0, True,  1.00),
    )):
        _build_shitsugaiki(f"Shitsugaiki_{a_i}", (ax, ay, 0.06), in_dir, rusted, mats, subs["L2_Storytelling"], scale=scl)

    place_prop_instance("Prop_Bicycle", "Bike_R", (1.72, 9.20, 0.0), rot_z=math.radians(-8.0), scale=1.0, target_col=subs["L2_Storytelling"])
    place_prop_instance("Prop_Bicycle", "Bike_L", (-1.72, 3.60, 0.0), rot_z=math.radians(173.0), scale=0.96, target_col=subs["L2_Storytelling"])

    # Wooden Menu Boards & Stacked Sake Barrels tucked neatly along curbs
    place_prop_instance("Prop_MenuBoard", "MenuBoard_L", (-1.76, 5.10, 0.06), rot_z=math.radians(78.0), scale=0.95, target_col=subs["L2_Storytelling"])
    place_prop_instance("Prop_MenuBoard", "MenuBoard_R", (1.76, 7.35, 0.06), rot_z=math.radians(-78.0), scale=0.95, target_col=subs["L2_Storytelling"])
    place_prop_instance("Prop_SakeBarrel", "SakeBarrel_L_0", (-1.84, 8.15, 0.06), rot_z=math.radians(15), scale=0.82, target_col=subs["L2_Storytelling"])
    place_prop_instance("Prop_SakeBarrel", "SakeBarrel_L_1", (-1.84, 8.75, 0.06), rot_z=math.radians(-20), scale=0.82, target_col=subs["L2_Storytelling"])
    place_prop_instance("Prop_SakeBarrel", "SakeBarrel_L_Top", (-1.84, 8.45, 0.57), rot_z=math.radians(8), scale=0.80, target_col=subs["L2_Storytelling"])

    for pp_i, (px, py, p_rz, p_sc) in enumerate((
        (-1.82, -0.25, 0.4, 0.92), (1.82, 3.35, 2.1, 1.00),
        (-1.82, 9.55, 1.2, 0.88), (1.82, 13.70, -0.7, 1.00),
    )):
        place_prop_instance("Prop_PottedPlant", f"PottedPlant_{pp_i}", (px, py, 0.06), rot_z=p_rz, scale=p_sc, target_col=subs["L2_Storytelling"])

    for n_i, (nx, ny, n_rz) in enumerate((
        (-2.04, 0.20, 0.3), (-2.04, 0.44, 1.1), (-2.04, 6.20, 2.2),
        (2.04, 7.95, -0.5), (2.04, 8.18, 0.8), (2.04, 13.20, 1.7),
    )):
        place_prop_instance("Prop_NekoBottle", f"NekoYoke_{n_i}", (nx, ny, 0.06), rot_z=n_rz, scale=0.95, target_col=subs["L3_MicroClutter"])

    rng = random.Random(314)
    for lf_i in range(44):
        side = -1.0 if lf_i % 2 == 0 else 1.0
        lx = side * rng.uniform(1.35, 1.85)
        ly = rng.uniform(-1.0, 19.5)
        add_box(f"Leaf_{lf_i}", (lx, ly, 0.008), (0.06, 0.04, 0.005), mats["leaf_wet"], subs["L3_MicroClutter"], rot=(0.0, 0.0, rng.uniform(0, 6.28)), bevel=0.0)

    # 5. Concrete Denchū Poles & Spiderweb Overhead Cables
    poles = [(-2.05, 1.5), (2.05, 8.2), (-2.05, 15.2), (2.05, 19.2)]
    for p_i, (px, py) in enumerate(poles):
        _build_denchu_pole(f"Denchu_{p_i}", px, py, mats, subs["L1_Hero"], subs["L2_Storytelling"])
    cable_pairs = [
        ((-2.05, 1.5, 7.8), (2.05, 8.2, 7.8), 0.42),
        ((-2.05, 1.5, 7.1), (2.05, 8.2, 7.1), 0.55),
        ((2.05, 8.2, 7.8), (-2.05, 15.2, 7.8), 0.40),
        ((2.05, 8.2, 7.0), (-2.05, 15.2, 7.0), 0.58),
        ((-2.05, 15.2, 7.8), (2.05, 19.2, 7.8), 0.35),
        ((-2.05, 15.2, 7.0), (2.05, 19.2, 7.0), 0.48),
        ((-2.45, 4.0, 6.2), (2.45, 4.2, 6.3), 0.38),
        ((-2.45, 9.8, 6.4), (2.45, 10.2, 6.1), 0.44),
        ((-2.45, 14.5, 6.2), (2.45, 14.8, 6.4), 0.36),
        ((2.05, 8.2, 6.6), (2.05, 19.2, 6.8), 0.62),
        ((-2.05, 1.5, 6.7), (-2.05, 15.2, 6.7), 0.72),
    ]
    for c_i, (p0, p1, sag) in enumerate(cable_pairs):
        add_catenary_cable(f"AlleyCable_{c_i}", p0, p1, sag, 0.016 if c_i % 3 == 0 else 0.011, mats["black_matte"], subs["L2_Storytelling"])

    # 6. Inari Shrine Alcove + Set Extension + Skyline
    shrine_light = _build_inari_shrine_alcove(mats, subs, mode=mode)
    train_root = _build_set_extension_and_skyline(mats, subs)

    def terrain_z(x, y):
        if y >= 22.8:
            return 0.16
        if y >= 21.3:
            return 0.08
        return 0.0

    return {
        "root_col": root_col,
        "subs": subs,
        "terrain_z": terrain_z,
        "train_root": train_root,
        "shrine_light": shrine_light,
        "mode": mode,
    }
