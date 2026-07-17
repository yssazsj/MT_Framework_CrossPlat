# -*- coding: utf-8 -*-
"""
MT Framework Mobile (.mod) Import/Export
=========================================
Supports MH3U, MH4U, MH Stories, MH Generations (3DS/Wii U) .mod files
Header format: 0xe5 / 0xe6

Adapted from BlenderMTFrameworkMobile.py by Seth VanHeulen / Aman
"""

import bpy, bmesh, struct, array, os, re, operator
from mathutils import Vector, Matrix
from collections import deque

modifier_tables = (
    (2, 8, -2, -8), (5, 17, -5, -17), (9, 29, -9, -29),
    (13, 42, -13, -42), (18, 60, -18, -60), (24, 80, -24, -80),
    (33, 106, -33, -106), (47, 183, -47, -183)
)

# ── Triangle Strip utilities ────────────────────────────────────────

def triangles_list_to_triangles_strip(mesh):
    edges_faces = {}
    current_strip = []
    strips = []
    joined_strips = []
    face_cnt = len(mesh.polygons)
    faces_indices = deque(p for p in range(face_cnt))
    done_faces_indices = set()
    current_face_index = faces_indices.popleft() if faces_indices else None
    process_faces = True
    face_edges = []
    face_verts = []
    tri_verts = deque()
    for poly in mesh.polygons:
        for v in poly.vertices:
            tri_verts.append(v)
    while len(tri_verts) >= 3:
        v1 = tri_verts.popleft()
        v2 = tri_verts.popleft()
        v3 = tri_verts.popleft()
        if v2 > v1: e1 = (v1, v2)
        else: e1 = (v2, v1)
        if v3 > v2: e2 = (v2, v3)
        else: e2 = (v3, v2)
        if v3 > v1: e3 = (v1, v3)
        else: e3 = (v3, v1)
        face_edges.append([e1, e2, e3])
        face_verts.append([v1, v2, v3])
    for index, edges in enumerate(face_edges):
        for edge in edges:
            edges_faces.setdefault(edge, set()).add(index)
    if current_face_index is None:
        return []
    while process_faces:
        current_face_verts = face_verts[current_face_index][:]
        strip_indices = [v for v in current_face_verts if v not in current_strip[-2:]]
        if current_strip:
            face_to_add = tuple(current_strip[-2:]) + tuple(strip_indices)
            if face_to_add != current_face_verts and face_to_add != tuple(reversed(current_face_verts)):
                current_strip.append(current_strip[-2])
        current_strip.extend(strip_indices)
        done_faces_indices.add(current_face_index)
        next_face_index = None
        possible_face_indices = {}
        for edge in face_edges[current_face_index]:
            if edge not in edges_faces: continue
            checked_edge = {fi: edge for fi in edges_faces[edge]
                           if fi != current_face_index and fi not in done_faces_indices}
            possible_face_indices.update(checked_edge)
        for fi, edge in possible_face_indices.items():
            if not current_strip:
                next_face_index = fi; break
            elif edge == tuple(current_strip[-2:]) or edge == tuple(reversed(current_strip[-2:])):
                next_face_index = fi; break
            elif edge == (current_strip[-1], current_strip[-2]):
                if len(current_strip) % 2 != 0:
                    current_strip.append(current_strip[-2])
                next_face_index = fi
        if next_face_index is not None:
            faces_indices.remove(next_face_index)
            current_face_index = next_face_index
        else:
            strips.append(current_strip)
            current_strip = []
            try:
                current_face_index = faces_indices.popleft()
            except IndexError:
                process_faces = False
    prev_strip_len = 0
    for strip in strips:
        if not prev_strip_len:
            joined_strips.extend(strip)
            prev_strip_len = len(strip)
        elif prev_strip_len % 2 == 0:
            joined_strips.extend((joined_strips[-1], strip[0]))
            joined_strips.extend(strip)
            prev_strip_len = len(strip)
        else:
            joined_strips.extend((joined_strips[-1], strip[0], strip[0]))
            joined_strips.extend(strip)
            prev_strip_len = len(strip)
    strip_len = len(joined_strips)
    padding = int((strip_len + 3) / 4) * 4 - strip_len
    last_idx = joined_strips[-1] if joined_strips else 0
    for n in range(padding):
        joined_strips.append(last_idx)
    return joined_strips


def parse_faces(vertex_start_index, raw_faces):
    raw = array.array('H', raw_faces)
    reverse = True
    faces = []
    if len(raw) < 2: return faces
    f1 = raw.pop(0)
    f2 = raw.pop(0)
    while len(raw) > 0:
        f3 = raw.pop(0)
        if f3 == 0xffff:
            if len(raw) >= 2:
                f1 = raw.pop(0)
                f2 = raw.pop(0)
                reverse = True
        else:
            reverse = not reverse
            if f1 != f2 and f2 != f3 and f3 != f1:
                if reverse:
                    faces.append([f1 - vertex_start_index, f3 - vertex_start_index, f2 - vertex_start_index])
                else:
                    faces.append([f1 - vertex_start_index, f2 - vertex_start_index, f3 - vertex_start_index])
            f1, f2 = f2, f3
    return faces


# ── Vertex utilities ────────────────────────────────────────────────

def parse_vertex(raw_vertex, vert_size=36):
    """Parse mobile vertex with variable size. Fields beyond available bytes get defaults."""
    vs = len(raw_vertex)
    # Position (always present, first 12 bytes)
    if vs >= 12:
        vertex = array.array('f', raw_vertex[:12])
        y = vertex[1]; z = vertex[2]
        vertex[1] = -z; vertex[2] = y
    else:
        vertex = array.array('f', [0, 0, 0])

    # Normal (bytes 12-15: 4 signed bytes)
    if vs >= 16:
        n = array.array('b', raw_vertex[12:16])
        normal = [n[0] / 127.0, -n[2] / 127.0, n[1] / 127.0]
    else:
        normal = [0.0, 0.0, 1.0]

    # UV (bytes 16-23: 2 floats)
    if vs >= 24:
        uv = array.array('f', raw_vertex[16:24])
    else:
        uv = array.array('f', [0.0, 0.0])

    # Bone indices 0,1 (bytes 24-25)
    # Weights 0,1 (bytes 26-27)
    # Tangent (bytes 28-30: 3 signed bytes)
    if vs >= 31:
        t = array.array('b', raw_vertex[28:31])
        tangent = [t[0] / 127.0, -t[2] / 127.0, t[1] / 127.0]
    else:
        tangent = [1.0, 0.0, 0.0]

    # Bone indices 2,3 (bytes 32-33)
    # Weights 2,3 (bytes 34-35)
    if vs >= 36:
        bones = list(raw_vertex[24:26] + raw_vertex[32:34])
        weights = [x / 255.0 for x in raw_vertex[26:28] + raw_vertex[34:36]]
    elif vs >= 28:
        bones = list(raw_vertex[24:26] + b'\x00\x00')
        weights = [x / 255.0 for x in raw_vertex[26:28] + b'\x00\x00']
    elif vs >= 26:
        bones = list(raw_vertex[24:26] + b'\x00\x00')
        weights = [x / 255.0 for x in raw_vertex[26:28] + b'\x00\x00']
    else:
        bones = [0, 0, 0, 0]
        weights = [0.0, 0.0, 0.0, 0.0]

    return vertex, uv, bones, weights, normal, tangent


# ── Skeleton ─────────────────────────────────────────────────────────

def create_skeleton(Bones, ParentIndices, BoneMatrices):
    armature = bpy.data.armatures.new("Armature")
    obj = bpy.data.objects.new("skeleton", armature)
    bpy.context.scene.collection.objects.link(obj)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.mode_set(mode="EDIT")
    for i, b in enumerate(Bones):
        bone = armature.edit_bones.new(b)
        if ParentIndices[i] != 255:
            bone.parent = armature.edit_bones[ParentIndices[i]]
        bone.tail = Vector([0, 0.0, 0.1])
        bone.matrix = BoneMatrices[i]
    for b in armature.edit_bones:
        if len(b.children) == 1:
            if b.children[0].head != Vector([0.0, 0.0, 0.0]):
                b.tail = b.children[0].head
    bpy.ops.object.mode_set(mode='OBJECT')
    return obj


# ── IMPORT ───────────────────────────────────────────────────────────

def import_mobile_mod(filepath, context):
    """Import a mobile-format .mod file (0xe5/0xe6)."""
    try:
        bpy.context.scene['MT_LastImportPath'] = filepath
    except:
        pass
    print(f"Importing mobile MOD: {filepath}")
    with open(filepath, 'rb') as f:
        data = f.read()

    hdr = struct.unpack('4s4H13I', data[:64])
    if hdr[0] != b'MOD\x00' or hdr[1] not in (0xe5, 0xe6):
        print(f"ERROR: Not a mobile MOD format (got 0x{hdr[1]:04x})")
        return {'CANCELLED'}

    bone_cnt = hdr[2]
    mesh_cnt = hdr[3]
    used_bone_count = hdr[11]
    bone_offset = hdr[12]
    mat_off = hdr[14]
    mesh_off = hdr[15]
    vert_off = hdr[16]
    face_off = hdr[17]

    # Read skeleton bones
    bones = []
    bone_parents = []
    pos = bone_offset
    for i in range(bone_cnt):
        bi = struct.unpack('4B5f', data[pos:pos + 24])
        bones.append(f"b_{i}")
        bone_parents.append(bi[1])
        pos += 24

    # Bone matrices
    pos = bone_offset + bone_cnt * 24 + 64
    bone_matrices = []
    for i in range(bone_cnt):
        c = struct.unpack('16f', data[pos:pos + 64])
        tfm = Matrix([(c[0], c[4], c[8], c[12]),
                      (c[1], c[5], c[9], c[13]),
                      (c[2], c[6], c[10], -c[14]),
                      (c[3], c[7], c[11], c[15])])
        bone_matrices.append(tfm.inverted())
        pos += 64

    armature = create_skeleton(bones, bone_parents, bone_matrices)

    # Bone maps
    pos = bone_offset + bone_cnt * (24 + 64 + 64) + 0x100
    BoneMapArray = []
    for uc in range(used_bone_count):
        bma = []
        bm_cnt = struct.unpack('I', data[pos:pos + 4])[0]; pos += 4
        for j in range(bm_cnt):
            bma.append(struct.unpack('B', data[pos:pos + 1])[0]); pos += 1
        pos += (24 - bm_cnt)
        BoneMapArray.append(bma)

    # Read meshes
    for i in range(mesh_cnt):
        mi = struct.unpack('HHIHBB6I3B', data[mesh_off + i * 48: mesh_off + i * 48 + 39])
        # mi: meshInfo -> unk,vertCnt,unk,unk,vertSize,vtype,
        #     vstart,unk,unk,facePos,faceCnt,Null,NullB,MeshId,UBN
        vert_count = mi[1]
        vert_size = mi[4]
        vtype = mi[5]
        vstart = mi[6]
        vert_base = mi[7]
        face_pos = mi[9]
        face_cnt = mi[10]
        mesh_id = mi[13]

        # Read vertices
        vert_data_off = vert_off + vstart * vert_size + vert_base
        vertices = []
        uvs = []
        boneIdxWeight = []
        normals = []
        tangents = []

        for j in range(vert_count):
            voff = vert_data_off + j * vert_size
            v, uv, bi, w, n, t = parse_vertex(data[voff:voff + vert_size], vert_size)
            normals.append(n)
            vertices.append(v)
            tangents.append(t)
            if uv:
                uvs.append(uv)
            boneIdxWeight.append(list(zip(bi, w)))

        # Read faces (triangle strips)
        face_data_off = face_off + face_pos * 2
        faces = parse_faces(vstart, data[face_data_off:face_data_off + face_cnt * 2 + 2])

        # Create mesh
        b_mesh = bpy.data.meshes.new(f'mesh_{i}')
        b_object = bpy.data.objects.new(f'Mesh_{i}', b_mesh)
        b_mesh.from_pydata(vertices, [], faces)
        b_mesh.update(calc_edges=True)
        b_mesh.use_auto_smooth = True
        b_mesh.normals_split_custom_set_from_vertices(normals)
        bpy.context.scene.collection.objects.link(b_object)

        if uvs:
            bm = bmesh.new()
            bm.from_mesh(b_mesh)
            uv_layer = bm.loops.layers.uv.new("UVMap")
            for face in bm.faces:
                for loop in face.loops:
                    loop[uv_layer].uv = uvs[loop.vert.index]
            bm.to_mesh(b_mesh)
            bm.free()
            b_mesh.update()

        # Vertex groups
        for bone_name in bones:
            b_object.vertex_groups.new(name=bone_name)
        b_object.modifiers.new(name='Skeleton', type='ARMATURE')
        b_object.modifiers['Skeleton'].object = armature
        b_object.parent = armature

        bonemap = BoneMapArray[mesh_id] if mesh_id < len(BoneMapArray) else BoneMapArray[0]
        for v_idx in range(vert_count):
            for bi_idx, bw in boneIdxWeight[v_idx]:
                if bw > 0.0:
                    if bi_idx < len(bonemap):
                        bn = f"b_{bonemap[bi_idx]}"
                        b_object.vertex_groups[bn].add([v_idx], bw, 'ADD')

        b_mesh.update()

    print(f"Imported {mesh_cnt} meshes from {filepath}")
    return {'FINISHED'}


# ── EXPORT ───────────────────────────────────────────────────────────

def _bone_idx_from_group(obj, group_idx):
    """Extract bone number from vertex group name (b_N -> N)."""
    if group_idx < len(obj.vertex_groups):
        name = obj.vertex_groups[group_idx].name
        if name.startswith('b_'):
            try: return int(name[2:])
            except: pass
    return group_idx


def _write_mobile_vertex(v, uv, normal, tangent, flip, vsize, obj=None, bonemap=None):
    """Write one mobile vertex with optional bone weights (from vertex groups)."""
    x = v.co[0]; z = -v.co[1]; y = v.co[2]
    bone_cnt = 2 if vsize == 28 else 4

    # Collect bone weights from vertex groups
    weights = {}
    if obj and bonemap and v.groups:
        for vg in v.groups:
            if vg.weight > 0:
                bn = _bone_idx_from_group(obj, vg.group)
                if bn in bonemap:
                    slot = bonemap.index(bn)
                    weights[slot] = weights.get(slot, 0) + vg.weight
    # Normalize to bone_cnt slots
    bm = [0] * bone_cnt
    wm = [0] * bone_cnt
    if weights:
        sorted_w = sorted(weights.items(), key=lambda x: -x[1])
        total = sum(w for _, w in sorted_w[:bone_cnt])
        if total > 0:
            for i, (slot, w) in enumerate(sorted_w[:bone_cnt]):
                bm[i] = slot
                wm[i] = w / total
    else:
        bm[0] = 0; wm[0] = 1.0  # default: all to bone 0

    if vsize == 28:
        raw = bytearray(28)
        raw[0:12] = struct.pack("3f", x, y, z)
        raw[12:16] = struct.pack("bbbb",
            round(normal[0]*127), round(normal[2]*127), round(-normal[1]*127), 0x7F)
        raw[16:24] = struct.pack("2f", uv[0], uv[1])
        raw[24] = bm[0]; raw[25] = bm[1]
        raw[26] = round(wm[0]*255); raw[27] = round(wm[1]*255)
    else:
        raw = bytearray(36)
        raw[0:12] = struct.pack("3f", x, y, z)
        raw[12:16] = struct.pack("bbbb",
            round(normal[0]*127), round(normal[2]*127), round(-normal[1]*127), 0x7F)
        raw[16:24] = struct.pack("2f", uv[0], uv[1])
        raw[24] = bm[0]; raw[25] = bm[1]
        raw[26] = round(wm[0]*255); raw[27] = round(wm[1]*255)
        raw[28:32] = struct.pack("bbbb",
            round(tangent[0]*127), round(tangent[2]*127), round(-tangent[1]*127), round(flip*127))
        raw[32] = bm[2]; raw[33] = bm[3]
        raw[34] = round(wm[2]*255); raw[35] = round(wm[3]*255)
    return raw


def export_mobile_mod(filepath, context=None, src=None):
    """Export SELECTED meshes to mobile-format .mod. Unselected = original data."""
    template = src if src else filepath
    if not os.path.exists(template):
        print(f"ERROR: Original file not found: {template}")
        return False

    with open(template, 'rb') as f:
        data = bytearray(f.read())

    hdr = struct.unpack('4s4H13I', data[:64])
    if hdr[0] != b'MOD\x00' or hdr[1] not in (0xe5, 0xe6):
        print(f"ERROR: Not a mobile MOD format (got 0x{hdr[1]:04x})")
        return False

    mesh_cnt = hdr[3]
    mesh_off = hdr[15]
    vert_off = hdr[16]

    # Read original mesh info
    orig_info = []
    for m in range(mesh_cnt):
        mi = struct.unpack('HHIHBB6I3B', data[mesh_off + m*48: mesh_off + m*48 + 39])
        orig_info.append(mi)

    # Read bone map (needed for weight mapping)
    bone_cnt = hdr[2]
    used_bone_count = hdr[11]
    bone_offset = hdr[12]
    pos = bone_offset + bone_cnt * (24 + 64 + 64) + 0x100
    BoneMapArray = []
    for uc in range(used_bone_count):
        bma = []
        bm_cnt = struct.unpack('I', data[pos:pos + 4])[0]; pos += 4
        for j in range(bm_cnt):
            bma.append(struct.unpack('B', data[pos:pos + 1])[0]); pos += 1
        pos += (24 - bm_cnt)
        BoneMapArray.append(bma)

    # Only re-encode meshes that differ from original (vertex count changed)
    sel_objs = context.selected_objects if context else []
    active = {}
    for obj in sel_objs:
        if obj.type != 'MESH': continue
        mch = re.match(r'^Mesh_(\d+)', obj.name)
        if not mch: continue
        idx = int(mch.group(1))
        if idx < len(orig_info):
            orig_vcnt = orig_info[idx][1]
            if len(obj.data.vertices) != orig_vcnt:
                active[idx] = obj
    # Debug
    print(f"  Selected: {[o.name for o in sel_objs]}")
    print(f"  Re-encoding meshes: {list(active.keys())}")

    from io import BytesIO
    all_faces = []
    v_new_data = {}  # m -> new vertex bytes
    v_new_cnt = {}   # m -> new vertex count
    f_new_data = {}  # m -> new face indices
    f_new_cnt = {}   # m -> new face count
    max_vert_byte = 0  # track where vertex data ends

    for m in range(mesh_cnt):
        mi = orig_info[m]
        vsize = mi[4]; ovs = mi[6]; ovb = mi[7]; ov = mi[1]

        if m in active:
            obj = active[m]; md = obj.data
            bm = bmesh.new()
            bm.from_mesh(md)
            bm.faces.ensure_lookup_table()
            bmesh.ops.triangulate(bm, faces=bm.faces)
            bm.to_mesh(md)
            bm.free()
            md.update()
            UVs = [(0.0, 0.0)] * len(md.vertices)
            if md.uv_layers:
                ul = md.uv_layers.active.data
                for loop in md.loops:
                    UVs[loop.vertex_index] = [ul[loop.index].uv.x, ul[loop.index].uv.y]
            NTB = [((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), 0.0)] * len(md.vertices)
            md.calc_normals_split()
            if vsize == 36:
                try: md.loops.data.calc_tangents()
                except: pass
            for l in md.loops:
                n = l.normal
                t = l.tangent if vsize == 36 else (1,0,0)
                bs = l.bitangent_sign if vsize == 36 else 0
                NTB[l.vertex_index] = (n, t, bs)
            vbuf = BytesIO()
            for iv, v in enumerate(md.vertices):
                vbuf.write(_write_mobile_vertex(v, UVs[iv], NTB[iv][0], NTB[iv][1], NTB[iv][2], vsize, obj, BoneMapArray[0]))
            v_new_data[m] = vbuf.getvalue()
            if len(md.vertices) > 0:
                v0 = md.vertices[0].co
                print(f"  Mesh{m} first vertex in Blender: ({v0[0]:.4f}, {v0[1]:.4f}, {v0[2]:.4f})")
            v_new_cnt[m] = len(md.vertices)
            tri_strip = triangles_list_to_triangles_strip(md)
            f_new_data[m] = tri_strip
            f_new_cnt[m] = len(tri_strip)
        else:
            # Use original values (headers kept unchanged)
            v_new_cnt[m] = ov
            f_new_cnt[m] = mi[10]
        # Track vertex data end byte
        end_byte = vert_off + ovs * vsize + ovb + v_new_cnt[m] * vsize
        max_vert_byte = max(max_vert_byte, end_byte)

    # Build output: start with original, replace vertex/face data
    output = bytearray(data)

    if active:
        # Build new face data block (all meshes)
        new_face_data = bytearray()
        new_face_pos = []
        for m in range(mesh_cnt):
            new_face_pos.append(len(new_face_data) // 2)  # position in 16-bit indices
            if m in f_new_data:
                for idx in f_new_data[m]:
                    new_face_data += struct.pack('<H', idx + orig_info[m][6])
            else:
                mi = orig_info[m]
                foff = hdr[17] + mi[9] * 2
                new_face_data += data[foff:foff + mi[10] * 2]
        new_face_off = max_vert_byte
        needed = new_face_off + len(new_face_data)
        if needed > len(output):
            output += b'\x00' * (needed - len(output))

        # Write vertex data in-place at original positions
        for m in range(mesh_cnt):
            if m in v_new_data:
                mi = orig_info[m]
                byte_off = vert_off + mi[6] * mi[4] + mi[7]
                output[byte_off:byte_off + len(v_new_data[m])] = v_new_data[m]

        # Write face data at end of vertex region
        output[new_face_off:new_face_off + len(new_face_data)] = new_face_data

        # Update ALL mesh headers
        for m in range(mesh_cnt):
            off = mesh_off + m * 48
            struct.pack_into('<H', output, off+2, v_new_cnt[m])
            struct.pack_into('<I', output, off+24, new_face_pos[m])
            struct.pack_into('<I', output, off+28, f_new_cnt[m])
        
        # Update global header
        total_verts = sum(v_new_cnt[m] for m in range(mesh_cnt))
        total_faces = sum(f_new_cnt[m] for m in range(mesh_cnt))
        struct.pack_into('<I', output, 12, total_verts)               # total verts
        struct.pack_into('<I', output, 16, total_faces)               # total faces
        struct.pack_into('<I', output, 24, max_vert_byte - vert_off)  # vertex data size
        struct.pack_into('<I', output, 60, new_face_off)              # face offset

    with open(filepath, 'wb') as f:
        f.write(output)
    print(f"Mobile MOD export complete: {filepath}")
    return True


# ── Blender Operators ──────────────────────────────────────────────

class IMPORT_OT_mobile_mod(bpy.types.Operator):
    bl_idname = "import_scene.mobile_mod"
    bl_label = "Import MT Framework Mobile Model (.mod)"
    bl_description = "Import MH3U/MH4U/MHStories/MHGen .mod file"
    bl_options = {'REGISTER', 'UNDO'}
    filepath: bpy.props.StringProperty(subtype='FILE_PATH')
    filename_ext = ".mod"
    filter_glob: bpy.props.StringProperty(default="*.mod", options={'HIDDEN'})

    def execute(self, context):
        result = import_mobile_mod(self.filepath, context)
        return result

    def invoke(self, context, event):
        context.window_manager.fileselect_add(self)
        return {'RUNNING_MODAL'}


class EXPORT_OT_mobile_mod(bpy.types.Operator):
    bl_idname = "export_scene.mobile_mod"
    bl_label = "Export MT Framework Mobile Model (.mod)"
    bl_description = "Export selected meshes to MH3U/MH4U/MHStories/MHGen .mod"
    bl_options = {'REGISTER', 'UNDO'}
    filepath: bpy.props.StringProperty(subtype='FILE_PATH')
    filename_ext = ".mod"
    filter_glob: bpy.props.StringProperty(default="*.mod", options={'HIDDEN'})

    def execute(self, context):
        success = export_mobile_mod(self.filepath, context=context)
        return {'FINISHED'} if success else {'CANCELLED'}

    def invoke(self, context, event):
        context.window_manager.fileselect_add(self)
        return {'RUNNING_MODAL'}


# ── Registration helpers ───────────────────────────────────────────

def menu_func_import(self, context):
    self.layout.operator(IMPORT_OT_mobile_mod.bl_idname,
                         text="MT Framework Mobile Model (.mod)")

def menu_func_export(self, context):
    self.layout.operator(EXPORT_OT_mobile_mod.bl_idname,
                         text="MT Framework Mobile Model (.mod)")

_classes = [
    IMPORT_OT_mobile_mod,
    EXPORT_OT_mobile_mod,
]

def register():
    for cls in _classes:
        bpy.utils.register_class(cls)

def unregister():
    for cls in _classes:
        bpy.utils.unregister_class(cls)
