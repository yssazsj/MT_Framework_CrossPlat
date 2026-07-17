# -*- coding: utf-8 -*-

"""

MT Framework MHGU - MOD 文件导入逻辑

"""

import bpy

import os

import math

from mathutils import Vector, Matrix, Quaternion

from .mh_common import *





# Track last imported file path for export template

_last_import_path = None





def import_mod_file(filepath, game_fix="mhgu"):

    """

    导入 .mod 文件�?Blender

    

    参数:

        filepath: .mod 文件路径

        game_fix: 游戏修复模式 ("mhgu", "dmc4se", "lp2", "dd", "re0", "re2")

    """

    global mod_ver, hidedege, hidelod0, _last_import_path

    _last_import_path = filepath

    # 保存到场景以便跨会话使用

    try:

        bpy.context.scene['MT_LastImportPath'] = filepath

    except:

        pass

    

    is_mhgu = (game_fix == "mhgu")

    is_dmc4se = (game_fix == "dmc4se")

    is_lp2 = (game_fix == "lp2")

    is_dd = (game_fix == "dd")

    is_re0 = (game_fix == "re0")

    is_re2 = (game_fix == "re2")

    

    # 确保�?OBJECT 模式�?

    if bpy.context.mode != 'OBJECT':

        try:

            bpy.ops.object.mode_set(mode='OBJECT')

        except:

            pass

    

    f = open(filepath, 'rb')

    if f is None:

        return {'CANCELLED'}

    

    # 读取 "MOD" 魔数

    magic = read_fixed_string(f, 4)

    if magic != "MOD":

        f.close()

        raise ValueError("不是有效�?MOD 文件")

    

    mod_ver = read_short(f)

    

    # 读取文件�?

    hdr = read_header(f)

    bCount = hdr.BoneCount

    

    MeshScale = [1.0, 1.0, 1.0]

    

    # 边界球体和边界盒

    BoundingSphere = get_bound(f)

    BoundingBoxMin = get_bound(f)

    BoundingBoxMax = get_bound(f)

    

    # 创建边界球体 (Empty) - 使用直接 API 避免 bpy.ops 崩溃

    bound_sphere = bpy.data.objects.new("BoundSphere", None)

    bound_sphere.empty_display_type = 'SPHERE'

    bound_sphere.location = (BoundingSphere[0], BoundingSphere[1], BoundingSphere[2])

    bound_sphere.empty_display_size = BoundingSphere[3]

    bpy.context.collection.objects.link(bound_sphere)

    bound_sphere.hide_set(True)

    

    # 创建边界盒最小点

    bound_box_min = bpy.data.objects.new("BoundBoxMin", None)

    bound_box_min.empty_display_type = 'SPHERE'

    bound_box_min.location = (BoundingBoxMin[0], BoundingBoxMin[1], BoundingBoxMin[2])

    bound_box_min.empty_display_size = 10.0

    bpy.context.collection.objects.link(bound_box_min)

    bound_box_min.hide_set(True)

    

    # 创建边界盒最大点

    bound_box_max = bpy.data.objects.new("BoundBoxMax", None)

    bound_box_max.empty_display_type = 'SPHERE'

    bound_box_max.location = (BoundingBoxMax[0], BoundingBoxMax[1], BoundingBoxMax[2])

    bound_box_max.empty_display_size = 10.0

    bpy.context.collection.objects.link(bound_box_max)

    bound_box_max.hide_set(True)

    

    # 读取 LOD 数据

    lodzero = read_long(f)

    lodone = read_long(f)

    LDC = read_long(f)

    pad = read_long(f)

    entrycount = read_long(f)

    

    # ---- 读取骨骼 ----

    f.seek(hdr.ptr_Bone, os.SEEK_SET)

    

    BoneArray = []

    if bCount != 0:

        for i in range(bCount):

            bInfo = read_bone_info(f)

            # 使用 bpy.data.objects.new 而非 bpy.ops.object.empty_add 来避免上下文问题

            cBone = bpy.data.objects.new("b_{}_{}".format(bInfo.Parent + 1, i + 1), None)

            cBone.empty_display_size = 1.5

            cBone.empty_display_type = 'ARROWS'

            bpy.context.collection.objects.link(cBone)

            BoneArray.append(cBone)

        

        # 读取局部矩�?

        BoneLocalMatrices = []

        for i in range(bCount):

            mat = read_matrix(f)

            BoneLocalMatrices.append(mat)

        

        # 读取世界矩阵并应�?

        for i in range(bCount):

            mat = read_matrix(f)

            BoneArray[i].matrix_world = mat

        

        if bCount > 0:

            MeshScale = BoneArray[0].scale

        

        # 设置父子关系

        for i in range(1, bCount):

            name_parts = BoneArray[i].name.split('_')

            if len(name_parts) >= 2:

                try:

                    pID = int(name_parts[1])

                    if pID > 0 and pID <= len(BoneArray):

                        BoneArray[i].parent = BoneArray[pID - 1]

                except ValueError:

                    pass

    

    # 读取骨骼矩阵调色�?(256 bytes)

    Mtp = []

    for i in range(256):

        Mtp.append(read_byte(f) + 1)

    

    if bCount == 0:

        MeshScale = [1.0, 1.0, 1.0]

    

    # ---- 构建 LOD/FVF/MAT ID 列表 ----

    LODIDS = []

    LODNAMES = []

    

    f.seek(hdr.ptr_Mesh, os.SEEK_SET)

    mc = hdr.MeshCount

    

    for i in range(mc):

        f.seek(7, os.SEEK_CUR)

        lvl = read_byte(f)

        

        if is_dmc4se:

            lvl = lvl - 1

        if is_lp2:

            lvl = lvl + 7

        

        f.seek(40, os.SEEK_CUR)

        

        if lvl != 0:

            if i == 0:

                LODIDS.append(lvl)

                LODNAMES.append(str(lvl))

            else:

                if lvl not in LODIDS:

                    LODIDS.append(lvl)

                    LODNAMES.append(str(lvl))

    

    LODNAMES.append("All")

    

    # 构建 FVF ID 列表

    FVFIDS = []

    FVFNAMES = []

    f.seek(hdr.ptr_Mesh, os.SEEK_SET)

    

    for i in range(mc):

        f.seek(20, os.SEEK_CUR)

        lvl = read_long(f)

        f.seek(24, os.SEEK_CUR)

        

        if i == 0:

            FVFIDS.append(lvl)

            FVFNAMES.append(hex(lvl))

        else:

            if lvl not in FVFIDS:

                FVFIDS.append(lvl)

                FVFNAMES.append(hex(lvl))

    

    FVFNAMES.append("All")

    

    # 构建材质 ID 列表

    MATIDS = []

    MATNAMES = []

    f.seek(hdr.ptr_Mesh, os.SEEK_SET)

    

    for i in range(mc):

        f.seek(5, os.SEEK_CUR)

        lvl = read_short(f) // 16

        f.seek(41, os.SEEK_CUR)

        

        if i == 0:

            MATIDS.append(lvl)

            MATNAMES.append(str(lvl))

        else:

            if lvl not in MATIDS:

                MATIDS.append(lvl)

                MATNAMES.append(str(lvl))

    

    MATNAMES.append("All")

    

    # ---- 读取网格信息 ----

    f.seek(hdr.ptr_Mesh, os.SEEK_SET)

    mc = hdr.MeshCount

    

    MeshInfo_array = []

    for i in range(mc):

        mhdr = read_mesh_header(f)

        MeshInfo_array.append([

            mhdr.vertCount, mhdr.vertStride, mhdr.vertStart,

            mhdr.vertBase, mhdr.faceStart, mhdr.faceCount,

            mhdr.faceBase, mhdr.lodLevel, mhdr.fvfInfo,

            mhdr.MatId, mhdr.unk01, mhdr.unk05, mhdr.meshtype

        ])

    

    # ---- 读取顶点数据 ----

    MeshVertex_array = [None] * mc

    MeshUV_array = [None] * mc

    MeshUV_arrayb = [None] * mc

    MeshBoneID_array = [None] * mc

    MeshBoneWeight_array = [None] * mc

    MeshBoneLimit = [0] * mc

    

    for i in range(mc):

        f.seek(hdr.ptr_vertex + MeshInfo_array[i][3], os.SEEK_SET)

        f.seek(MeshInfo_array[i][1] * MeshInfo_array[i][2], os.SEEK_CUR)

        

        vc = MeshInfo_array[i][0]

        VertexPos_array = [None] * vc

        UV_array = [None] * vc

        UV_arrayb = [None] * vc

        BoneID_array = [None] * vc

        BoneWeight_array = [None] * vc

        

        b1 = b2 = b3 = b4 = b5 = b6 = b7 = b8 = 0

        w1 = w2 = w3 = w4 = w5 = w6 = w7 = w8 = wa = 0.0

        

        # LP2/DMC4SE FVF 修复

        if is_lp2:

            MeshInfo_array[i][8] = MeshInfo_array[i][8] + 7

        if is_dmc4se:

            MeshInfo_array[i][8] = MeshInfo_array[i][8] - 1

        

        fvf = MeshInfo_array[i][8]

        

        # ---- 根据 FVF 格式读取顶点 ----

        if fvf == 0x9399C037:

            # 24 bytes: short3 pos, 4 bytes normal, 4 bytes ?, half2 uv, half2 uv2, 4 bytes color

            for c in range(vc):

                VertexPos_array[c] = read_vertex_pos(f)

                f.seek(4, os.SEEK_CUR)  # normal

                f.seek(4, os.SEEK_CUR)  # ?

                UV_array[c] = read_uv_half(f)

                UV_arrayb[c] = read_uv_half(f)

                f.seek(4, os.SEEK_CUR)  # color

        

        elif fvf == 0xAFA63031:

            # 20 bytes: short3 pos, 4 bytes normal, 4 bytes ?, half2 uv, half2 uv2

            for c in range(vc):

                VertexPos_array[c] = read_vertex_pos(f)

                f.seek(4, os.SEEK_CUR)  # normal

                f.seek(4, os.SEEK_CUR)  # ?

                UV_array[c] = read_uv_half(f)

                UV_arrayb[c] = read_uv_half(f)

        

        elif fvf == 0xC66FA03E:

            # 16 bytes: short3 pos, 4 bytes ?, half2 uv, half2 uv2

            for c in range(vc):

                VertexPos_array[c] = read_vertex_pos(f)

                f.seek(4, os.SEEK_CUR)

                UV_array[c] = read_uv_half(f)

                UV_arrayb[c] = read_uv_half(f)

        

        elif fvf == 0xB3921020:

            # 24 bytes: short3 pos, short w, 4 bytes normal, 4 bytes ?, half2 bone, half2 uv, half2 uv2, 8 bytes ?

            for c in range(vc):

                VertexPos_array[c] = read_vertex_pos(f)

                w1 = read_short_signed(f) / 32767.0

                w2 = 1.0 - w1

                f.seek(4, os.SEEK_CUR)  # normal

                f.seek(4, os.SEEK_CUR)  # ?

                v = read_float16(f); b1 = int(v) + 1 if not math.isnan(v) else 0 

                v = read_float16(f); b2 = int(v) + 1 if not math.isnan(v) else 0 

                

                if b1 == b2:

                    BoneID_array[c] = [b1, b1]

                    BoneWeight_array[c] = [w1, w1]

                else:

                    BoneID_array[c] = [b1, b2]

                    BoneWeight_array[c] = [w1, w2]

                

                UV_array[c] = read_uv_half(f)

                UV_arrayb[c] = read_uv_half(f)

                f.seek(8, os.SEEK_CUR)

            MeshBoneLimit[i] = 2

        

        elif fvf == 0x64593025:

            # 40 bytes: short3 pos, short w, 8 bytes normal/tangent, 4 bytes bone ids, half2 uv, half2 w2/w3, 4 bytes ?, half2 uv2, 4 bytes ?

            for c in range(vc):

                VertexPos_array[c] = read_vertex_pos(f)

                w1 = read_short_signed(f) / 32767.0

                f.seek(8, os.SEEK_CUR)  # normal + tangent

                b1 = read_byte(f) + 1

                b2 = read_byte(f) + 1

                b3 = read_byte(f) + 1

                b4 = read_byte(f) + 1

                UV_array[c] = read_uv_half(f)

                UV_arrayb[c] = [0, 0, 0]

                w2 = read_float16(f)

                w3 = read_float16(f)

                w4 = 1.0 - (w1 + w2 + w3)

                

                f.seek(4, os.SEEK_CUR)  # zeros

                UV_arrayb[c] = read_uv_half(f)  # UV2

                f.seek(4, os.SEEK_CUR)  # zeros

                

                # 重新分配权重

                wt = w1 + w2 + w3 + w4

                if wt > 0:

                    w1 /= wt

                    w2 /= wt

                    w3 /= wt

                    w4 /= wt

                

                b = [b1]

                w = [w1]

                

                if b2 not in b:

                    b.append(b2)

                    w.append(w2)

                if b3 not in b:

                    b.append(b3)

                    w.append(w3)

                if b4 not in b:

                    b.append(b4)

                    w.append(w4)

                

                wa = sum(w)

                if wa != 1.0:

                    w[0] += 1.0 - wa

                

                # 3ds Max 兼容性修�?- 填充�?4 个骨�?

                if len(b) == 1:

                    BoneID_array[c] = [b1, b1, b1, b1]

                    BoneWeight_array[c] = [w1, w1, w1, w1]

                elif len(b) == 2:

                    BoneID_array[c] = [b1, b[1], b1, b1]

                    BoneWeight_array[c] = [w1, w[1], w1, w1]

                elif len(b) == 3:

                    BoneID_array[c] = [b1, b[1], b[2], b1]

                    BoneWeight_array[c] = [w1, w[1], w[2], w1]

                else:

                    BoneID_array[c] = [b1, b[1], b[2], b[3]]

                    BoneWeight_array[c] = [w1, w[1], w[2], w[3]]

            MeshBoneLimit[i] = 4

        

        elif fvf == 0xB0983013 or fvf == 0xB0983014:

            # 12 bytes: short3 pos, byte bone, byte weight, UNORM16 uv

            for c in range(vc):

                VertexPos_array[c] = read_vertex_pos(f)

                b1 = read_byte(f) + 1

                w1 = read_byte(f) / 255.0

                BoneID_array[c] = [b1]

                BoneWeight_array[c] = [1.0]

                u = read_short(f) / 65535.0

                v = read_short(f) / 65535.0

                UV_array[c] = [u, v * -1.0 + 1.0, 0.0]

                UV_arrayb[c] = [0, 0, 0]

            MeshBoneLimit[i] = 1
        

        elif fvf == 0xDB7DA014 or fvf == 0xDB7DA015:

            # 16 bytes: short3 pos, 6 bytes ?, half2 uv

            for c in range(vc):

                VertexPos_array[c] = read_vertex_pos(f)

                f.seek(6, os.SEEK_CUR)

                UV_array[c] = read_uv_half(f)

                UV_arrayb[c] = [0, 0, 0]

        

        elif fvf == 0xB6681034:

            # 16 bytes: short3 pos, 6 bytes ?, half2 uv

            for c in range(vc):

                VertexPos_array[c] = read_vertex_pos(f)

                f.seek(6, os.SEEK_CUR)

                UV_array[c] = read_uv_half(f)

                UV_arrayb[c] = [0, 0, 0]

        

        elif fvf == 0x0CB6800E:

            # 20 bytes: short3 pos, 2 bytes bone/weight, 4 bytes normal, 4 bytes tangent, half2 uv

            for c in range(vc):

                VertexPos_array[c] = read_vertex_pos(f)

                f.seek(2, os.SEEK_CUR)  # bone id + weight

                f.seek(4, os.SEEK_CUR)  # normal

                f.seek(4, os.SEEK_CUR)  # tangent

                UV_array[c] = read_uv_half(f)

                UV_arrayb[c] = [0, 0, 0]

        

        elif fvf == 0x0CB68015 or fvf == 0x0CB68016:

            # 20 bytes: short3 pos, byte bone, byte weight, 4 bytes normal, 4 bytes tangent, half2 uv

            for c in range(vc):

                VertexPos_array[c] = read_vertex_pos(f)

                b1 = read_byte(f) + 1

                w1 = read_byte(f) / 255.0

                BoneID_array[c] = [b1]

                BoneWeight_array[c] = [1.0]

                f.seek(4, os.SEEK_CUR)  # normal

                f.seek(4, os.SEEK_CUR)  # tangent

                UV_array[c] = read_uv_half(f)

                UV_arrayb[c] = [0, 0, 0]

            MeshBoneLimit[i] = 1

        

        elif fvf == 0xA8FAB018 or fvf == 0xA8FAB019:

            # 20 bytes: short3 pos, byte bone, byte weight, 8 bytes normal/tangent, half2 uv

            for c in range(vc):

                VertexPos_array[c] = read_vertex_pos(f)

                b1 = read_byte(f) + 1

                w1 = read_byte(f) / 255.0

                BoneID_array[c] = [b1]

                BoneWeight_array[c] = [1.0]

                f.seek(8, os.SEEK_CUR)  # normal + tangent

                UV_array[c] = read_uv_half(f)

                UV_arrayb[c] = [0, 0, 0]

            MeshBoneLimit[i] = 1

        

        elif fvf == 0xA7D7D036:

            # 20 bytes: float3 pos, 4 bytes normal, 2 shorts uv

            for c in range(vc):

                VertexPos_array[c] = read_vec3_pos(f)

                f.seek(4, os.SEEK_CUR)  # normal

                w6 = read_short(f) / 65535.0

                w7 = read_short(f) / 65535.0

                UV_array[c] = [w6, w7, 0]

                UV_arrayb[c] = [0, 0, 0]

            MeshBoneLimit[i] = 0

        

        elif fvf == 0xC31F201C or fvf == 0xC31F201D:

            # 24 bytes: short3 pos, short w, 8 bytes normal/tangent, half2 uv, half2 bone ids

            for c in range(vc):

                VertexPos_array[c] = read_vertex_pos(f)

                w1 = read_short_signed(f) / 32767.0

                w2 = 1.0 - w1

                f.seek(8, os.SEEK_CUR)  # normal + tangent

                UV_array[c] = read_uv_half(f)

                UV_arrayb[c] = [0, 0, 0]

                

                v = read_float16(f); b1 = int(v) + 1 if not math.isnan(v) else 0 

                v = read_float16(f); b2 = int(v) + 1 if not math.isnan(v) else 0 

                

                if b1 == b2:

                    BoneID_array[c] = [b1, b1]

                    BoneWeight_array[c] = [w1, w1]

                else:

                    BoneID_array[c] = [b1, b2]

                    BoneWeight_array[c] = [w1, w2]

            MeshBoneLimit[i] = 2

        

        elif fvf == 0xCBF6C01A:

            # 24 bytes: short3 pos, byte weight, byte bone, 4 bytes normal, 4 bytes tangent, half2 uv, 4 bytes color

            for c in range(vc):

                VertexPos_array[c] = read_vertex_pos(f)

                w1 = read_byte(f) / 255.0

                b1 = read_byte(f) + 1

                BoneID_array[c] = [b1]

                BoneWeight_array[c] = [1.0]

                f.seek(4, os.SEEK_CUR)  # normal

                f.seek(4, os.SEEK_CUR)  # tangent

                UV_array[c] = read_uv_half(f)

                UV_arrayb[c] = [0, 0, 0]

                f.seek(4, os.SEEK_CUR)  # color

            MeshBoneLimit[i] = 1

        

        elif fvf == 0x207D6037:

            # 24 bytes: float3 pos, 4 bytes normal, half2 uv, 4 bytes color

            for c in range(vc):

                VertexPos_array[c] = read_vec3_pos(f)

                f.seek(4, os.SEEK_CUR)  # normal

                UV_array[c] = read_uv_half(f)

                UV_arrayb[c] = [0, 0, 0]

                f.seek(4, os.SEEK_CUR)  # color

            MeshBoneLimit[i] = 0

        

        elif fvf == 0xD1A47038:

            # 24 bytes: float3 pos, 4 bytes normal, half2 uv, half2 uv2

            for c in range(vc):

                VertexPos_array[c] = read_vec3_pos(f)

                f.seek(4, os.SEEK_CUR)  # normal

                UV_array[c] = read_uv_half(f)

                UV_arrayb[c] = read_uv_half(f)  # uv2 LM

            MeshBoneLimit[i] = 0

        

        elif fvf == 0xD8297028:

            # 24 bytes: float3 pos, 4 bytes normal, 4 bytes color, half2 uv

            for c in range(vc):

                VertexPos_array[c] = read_vec3_pos(f)

                f.seek(4, os.SEEK_CUR)  # normal

                f.seek(4, os.SEEK_CUR)  # color

                UV_array[c] = read_uv_half(f)

                UV_arrayb[c] = [0, 0, 0]

            MeshBoneLimit[i] = 0

        

        elif fvf == 0xC66FA03A:

            # 24 bytes: float3 pos, 4 bytes normal, half2 uv, half2 uv2

            for c in range(vc):

                VertexPos_array[c] = read_vec3_pos(f)

                f.seek(4, os.SEEK_CUR)  # normal

                UV_array[c] = read_uv_half(f)

                UV_arrayb[c] = [0, 0, 0]

                UV_arrayb[c] = read_uv_half(f)  # uv2 LM

            MeshBoneLimit[i] = 0

        

        elif fvf == 0x667B1019:

            # 28 bytes: short3 pos, 10 bytes ?, half2 uv, half2 uv2

            for c in range(vc):

                VertexPos_array[c] = read_vertex_pos(f)

                f.seek(10, os.SEEK_CUR)

                UV_array[c] = read_uv_half(f)

                UV_arrayb[c] = [0, 0, 0]

                UV_arrayb[c] = read_uv_half(f)  # uv2 LM

            MeshBoneLimit[i] = 1

        

        elif fvf in (0x14D40019, 0x14D40020, 0x14D40021, 0x14D40022):

            # 28 bytes: short3 pos, short w, 8 bytes normal/tangent, 4 bytes bone ids, half2 uv, half2 w2/w3

            for c in range(vc):

                VertexPos_array[c] = read_vertex_pos(f)

                w1 = read_short_signed(f) / 32767.0

                f.seek(8, os.SEEK_CUR)  # normal + tangent

                b1 = read_byte(f) + 1

                b2 = read_byte(f) + 1

                b3 = read_byte(f) + 1

                b4 = read_byte(f) + 1

                

                UV_array[c] = read_uv_half(f)

                UV_arrayb[c] = [0, 0, 0]

                w2 = read_float16(f)

                w3 = read_float16(f)

                w4 = 1.0 - (w1 + w2 + w3)

                

                wt = w1 + w2 + w3 + w4

                if wt > 0:

                    w1 /= wt

                    w2 /= wt

                    w3 /= wt

                    w4 /= wt

                

                b = [b1]

                w = [w1]

                

                if b2 not in b:

                    b.append(b2)

                    w.append(w2)

                if b3 not in b:

                    b.append(b3)

                    w.append(w3)

                if b4 not in b:

                    b.append(b4)

                    w.append(w4)

                

                if len(b) == 1:

                    BoneID_array[c] = [b1, b1, b1, b1]

                    BoneWeight_array[c] = [w1, w1, w1, w1]

                elif len(b) == 2:

                    BoneID_array[c] = [b1, b[1], b1, b1]

                    BoneWeight_array[c] = [w1, w[1], w1, w1]

                elif len(b) == 3:

                    BoneID_array[c] = [b1, b[1], b[2], b1]

                    BoneWeight_array[c] = [w1, w[1], w[2], w1]

                else:

                    BoneID_array[c] = [b1, b[1], b[2], b[3]]

                    BoneWeight_array[c] = [w1, w[1], w[2], w[3]]

            MeshBoneLimit[i] = 4

        

        elif fvf == 0x5E7F202C:

            # 28 bytes: float3 pos, 4 bytes normal, 4 bytes tangent, half2 uv, half2 uv2

            for c in range(vc):

                VertexPos_array[c] = read_vec3_pos(f)

                f.seek(4, os.SEEK_CUR)  # normal

                f.seek(4, os.SEEK_CUR)  # tangent

                UV_array[c] = read_uv_half(f)

                UV_arrayb[c] = read_uv_half(f)  # lightmap uv

            MeshBoneLimit[i] = 0

        

        elif fvf in (0x2BE814D4, 0x7CD414D4):

            # 28 bytes: short3 pos, 22 bytes ?

            for c in range(vc):

                VertexPos_array[c] = read_vertex_pos(f)

                f.seek(22, os.SEEK_CUR)

                UV_array[c] = [0, 0, 0]

                UV_arrayb[c] = [0, 0, 0]

        

        elif fvf in (0xA320C016, 0xA320C017):

            # 28 bytes: short3 pos, 2 bytes ?, 4 bytes normal, 4 bytes tangent, 4 bytes binormal, half2 uv, half2 uv2

            for c in range(vc):

                VertexPos_array[c] = read_vertex_pos(f)

                f.seek(2, os.SEEK_CUR)

                f.seek(4, os.SEEK_CUR)  # normal

                f.seek(4, os.SEEK_CUR)  # tangent

                f.seek(4, os.SEEK_CUR)  # binormal

                UV_array[c] = read_uv_half(f)

                UV_arrayb[c] = read_uv_half(f)

        

        elif fvf == 0x49B4F029:

            # 28 bytes: float3 pos, 4 bytes normal, 4 bytes tangent, half2 uv, half2 uv2

            for c in range(vc):

                VertexPos_array[c] = read_vec3_pos(f)

                f.seek(4, os.SEEK_CUR)  # normal

                f.seek(4, os.SEEK_CUR)  # tangent

                UV_array[c] = read_uv_half(f)

                UV_arrayb[c] = read_uv_half(f)

        

        elif fvf == 0x0D9E801D:

            # 28 bytes: short3 pos, 22 bytes ?

            for c in range(vc):

                VertexPos_array[c] = read_vertex_pos(f)

                f.seek(22, os.SEEK_CUR)

                UV_array[c] = [0, 0, 0]

                UV_arrayb[c] = [0, 0, 0]

            MeshBoneLimit[i] = 2

        

        elif fvf == 0xA013501E:

            # 28 bytes: short3 pos, short w, 4 bytes normal, 4 bytes tangent, half2 uv, half2 bone ids, 4 bytes color

            for c in range(vc):

                VertexPos_array[c] = read_vertex_pos(f)

                w1 = read_short_signed(f) / 32767.0

                f.seek(4, os.SEEK_CUR)  # normal

                f.seek(4, os.SEEK_CUR)  # tangent

                UV_array[c] = read_uv_half(f)

                UV_arrayb[c] = [0, 0, 0]

                v = read_float16(f); b1 = int(v) + 1 if not math.isnan(v) else 0 

                v = read_float16(f); b2 = int(v) + 1 if not math.isnan(v) else 0 

                w2 = 1.0 - w1

                f.seek(4, os.SEEK_CUR)  # color

                

                BoneID_array[c] = [b1, b2]

                BoneWeight_array[c] = [w1, w2]

            MeshBoneLimit[i] = 2

        

        elif fvf == 0xD877801B:

            # 32 bytes: short3 pos, byte weight, byte bone, 4 bytes normal, 4 bytes tangent, half2 uv, 4 bytes zero, half2 uv2, 4 bytes zero

            for c in range(vc):

                VertexPos_array[c] = read_vertex_pos(f)

                w1 = read_byte(f) / 255.0

                b1 = read_byte(f) + 1

                BoneID_array[c] = [b1]

                BoneWeight_array[c] = [1.0]

                f.seek(4, os.SEEK_CUR)  # normal

                f.seek(4, os.SEEK_CUR)  # tangent

                UV_array[c] = read_uv_half(f)

                f.seek(4, os.SEEK_CUR)  # zero

                UV_arrayb[c] = read_uv_half(f)  # UV2

                f.seek(4, os.SEEK_CUR)  # zero

            MeshBoneLimit[i] = 1

        

        elif fvf in (0x747D1031, 0x9399C033, 0xB86DE02A, 0x12553032, 0x926FD02E):

            # 32 bytes: float3 pos, 4 bytes normal, 4 bytes tangent, half2 uv, half2 uv2, 4 bytes color/uv3

            for c in range(vc):

                VertexPos_array[c] = read_vec3_pos(f)

                f.seek(4, os.SEEK_CUR)  # normal

                f.seek(4, os.SEEK_CUR)  # tangent

                UV_array[c] = read_uv_half(f)

                UV_arrayb[c] = read_uv_half(f)  # uv2 LM

                f.seek(4, os.SEEK_CUR)  # color/uv3

        

        elif fvf == 0xA14E003C:

            # 32 bytes: short3 pos, 26 bytes ?

            for c in range(vc):

                VertexPos_array[c] = read_vertex_pos(f)

                f.seek(26, os.SEEK_CUR)

                UV_array[c] = [0, 0, 0]

                UV_arrayb[c] = [0, 0, 0]

        

        elif fvf == 0xDA55A021:

            # 36 bytes: short3 pos, 2 bytes ?, 4 bytes normal, 4 bytes tangent, 4 bytes bone ids, half2 uv, 4 bytes weights, half2 uv2

            for c in range(vc):

                VertexPos_array[c] = read_vertex_pos(f)

                f.seek(2, os.SEEK_CUR)

                f.seek(4, os.SEEK_CUR)  # normal

                f.seek(4, os.SEEK_CUR)  # tangent

                b1 = read_byte(f) + 1

                b2 = read_byte(f) + 1

                b3 = read_byte(f) + 1

                b4 = read_byte(f) + 1

                UV_array[c] = read_uv_half(f)

                w1 = read_byte(f) / 255.0

                w2 = read_byte(f) / 255.0

                w3 = read_byte(f) / 255.0

                w4 = read_byte(f) / 255.0

                UV_arrayb[c] = [0, 0, 0]

                UV_arrayb[c] = read_uv_half(f)  # UV2

                BoneID_array[c] = [b1, b2, b3, b4]

                BoneWeight_array[c] = [w1, w2, w3, w4]

            MeshBoneLimit[i] = 4

        

        elif fvf == 0xB392101F:

            # 36 bytes: short3 pos, 2 bytes ?, 4 bytes normal, 4 bytes tangent, half2 uv, half2 uv2, 4 bytes uv3, 4 bytes ?, 4 bytes ?

            for c in range(vc):

                VertexPos_array[c] = read_vertex_pos(f)

                f.seek(2, os.SEEK_CUR)

                f.seek(4, os.SEEK_CUR)  # normal

                f.seek(4, os.SEEK_CUR)  # tangent/weights/bone ids

                UV_array[c] = read_uv_half(f)

                UV_arrayb[c] = [0, 0, 0]

                UV_arrayb[c] = read_uv_half(f)  # UV2

                f.seek(4, os.SEEK_CUR)  # uv3

                f.seek(4, os.SEEK_CUR)  #

                f.seek(4, os.SEEK_CUR)  #

        

        elif fvf == 0xBB424024 or fvf == 0xBB424025:

            # 36 bytes: 8-bone skin for facial animation

            # short3 pos, short w1, 4 bytes normal, 4 bytes w2-w5 (bytes), 8 bytes bone ids (b1-b8), half2 uv, 2 half-floats w6/w7, 4 bytes tangent

            for c in range(vc):

                VertexPos_array[c] = read_vertex_pos(f)

                w1 = read_short_signed(f) / 32767.0

                f.seek(4, os.SEEK_CUR)  # normal

                w2 = read_byte(f) / 255.0

                w3 = read_byte(f) / 255.0

                w4 = read_byte(f) / 255.0

                w5 = read_byte(f) / 255.0

                

                b1 = read_byte(f) + 1

                b2 = read_byte(f) + 1

                b3 = read_byte(f) + 1

                b4 = read_byte(f) + 1

                b5 = read_byte(f) + 1

                b6 = read_byte(f) + 1

                b7 = read_byte(f) + 1

                b8 = read_byte(f) + 1

                

                UV_array[c] = read_uv_half(f)

                UV_arrayb[c] = [0, 0, 0]

                

                w6 = read_float16(f)

                w7 = read_float16(f)

                w8 = 1.0 - (w1 + w2 + w3 + w4 + w5 + w6 + w7)

                

                f.seek(4, os.SEEK_CUR)  # tangent

                

                # 8 bones, sort by weight, keep top 4

                b_list = [b1, b2, b3, b4, b5, b6, b7, b8]

                w_list = [w1, w2, w3, w4, w5, w6, w7, w8]

                

                # Pair and sort by weight (descending)

                pairs = list(zip(w_list, b_list))

                pairs.sort(key=lambda x: x[0], reverse=True)

                

                # Take top 4

                top4 = pairs[:4]

                top4_b = [p[1] for p in top4]

                top4_w = [p[0] for p in top4]

                

                # Re-distribute weights

                wt = sum(top4_w)

                if wt > 0:

                    top4_w = [w / wt for w in top4_w]

                

                # Deduplicate bones (Blender vertex groups)

                b = [top4_b[0]]

                w = [top4_w[0]]

                for j in range(1, 4):

                    if top4_b[j] not in b:

                        b.append(top4_b[j])

                        w.append(top4_w[j])

                

                wa = sum(w)

                if wa != 1.0:

                    w[0] += 1.0 - wa

                

                # Pad to 4 bones

                if len(b) == 1:

                    BoneID_array[c] = [b[0], b[0], b[0], b[0]]

                    BoneWeight_array[c] = [w[0], w[0], w[0], w[0]]

                elif len(b) == 2:

                    BoneID_array[c] = [b[0], b[1], b[0], b[0]]

                    BoneWeight_array[c] = [w[0], w[1], w[0], w[0]]

                elif len(b) == 3:

                    BoneID_array[c] = [b[0], b[1], b[2], b[0]]

                    BoneWeight_array[c] = [w[0], w[1], w[2], w[0]]

                else:

                    BoneID_array[c] = [b[0], b[1], b[2], b[3]]

                    BoneWeight_array[c] = [w[0], w[1], w[2], w[3]]

            MeshBoneLimit[i] = 4

        

        elif fvf == 0x63B6C02F:

            # 36 bytes: float3 pos, half2 uv2, 4 bytes normal, half2 uv, 4 bytes uv3, 4 bytes uv4, 4 bytes bone id=255

            for c in range(vc):

                VertexPos_array[c] = read_vec3_pos(f)

                UV_arrayb[c] = [0, 0, 0]

                UV_arrayb[c] = read_uv_half(f)  # UV2

                f.seek(4, os.SEEK_CUR)  # normal

                UV_array[c] = read_uv_half(f)

                f.seek(4, os.SEEK_CUR)  # UV3 ?

                f.seek(4, os.SEEK_CUR)  # UV4 ?

                f.seek(4, os.SEEK_CUR)  # bone id = 255 ?

        

        elif fvf == 0x64593023:

            # 40 bytes: short3 pos, short w1, 8 bytes normal/tangent, 4 bytes bone ids, half2 uv, half2 w2/w3, 4 bytes zeros, half2 uv2, 4 bytes zeros

            for c in range(vc):

                VertexPos_array[c] = read_vertex_pos(f)

                w1 = read_short_signed(f) / 32767.0

                f.seek(8, os.SEEK_CUR)  # normal + tangent

                b1 = read_byte(f) + 1

                b2 = read_byte(f) + 1

                b3 = read_byte(f) + 1

                b4 = read_byte(f) + 1

                UV_array[c] = read_uv_half(f)

                UV_arrayb[c] = [0, 0, 0]

                w2 = read_float16(f)

                w3 = read_float16(f)

                w4 = 1.0 - (w1 + w2 + w3)

                

                f.seek(4, os.SEEK_CUR)  # zeros

                UV_arrayb[c] = [0, 0, 0]

                UV_arrayb[c] = read_uv_half(f)  # UV2

                f.seek(4, os.SEEK_CUR)  # zeros

                

                wt = w1 + w2 + w3 + w4

                if wt > 0:

                    w1 /= wt

                    w2 /= wt

                    w3 /= wt

                    w4 /= wt

                

                b = [b1]

                w = [w1]

                if b2 not in b:

                    b.append(b2)

                    w.append(w2)

                if b3 not in b:

                    b.append(b3)

                    w.append(w3)

                if b4 not in b:

                    b.append(b4)

                    w.append(w4)

                

                wa = sum(w)

                if wa != 1.0:

                    w[0] += 1.0 - wa

                

                if len(b) == 1:

                    BoneID_array[c] = [b1, b1, b1, b1]

                    BoneWeight_array[c] = [w1, w1, w1, w1]

                elif len(b) == 2:

                    BoneID_array[c] = [b1, b[1], b1, b1]

                    BoneWeight_array[c] = [w1, w[1], w1, w1]

                elif len(b) == 3:

                    BoneID_array[c] = [b1, b[1], b[2], b1]

                    BoneWeight_array[c] = [w1, w[1], w[2], w1]

                else:

                    BoneID_array[c] = [b1, b[1], b[2], b[3]]

                    BoneWeight_array[c] = [w1, w[1], w[2], w[3]]

            MeshBoneLimit[i] = 4

        

        elif fvf == 0x75C3E025:

            # 36 bytes: short3 pos, 14 bytes ?, half2 uv, 16 bytes ?

            for c in range(vc):

                VertexPos_array[c] = read_vertex_pos(f)

                f.seek(14, os.SEEK_CUR)

                UV_array[c] = read_uv_half(f)

                UV_arrayb[c] = [0, 0, 0]

                f.seek(16, os.SEEK_CUR)

        

        elif fvf == 0xD84E3026:

            # 36 bytes: short3 pos, 14 bytes ?, half2 uv, 16 bytes ?

            for c in range(vc):

                VertexPos_array[c] = read_vertex_pos(f)

                f.seek(14, os.SEEK_CUR)

                UV_array[c] = read_uv_half(f)

                UV_arrayb[c] = [0, 0, 0]

                f.seek(16, os.SEEK_CUR)

        

        elif fvf == 0xCBCF7027:

            # 48 bytes: 8-bone skin

            # short3 pos, short w1, 4 bytes normal, 4 bytes w2-w5 (bytes), 8 bytes bone ids (b1-b8), half2 uv, short w6, short w7, 4 bytes tangent, 4 bytes zero, half2 uv2, 4 bytes zero

            for c in range(vc):

                VertexPos_array[c] = read_vertex_pos(f)

                w1 = read_short_signed(f) / 32767.0

                f.seek(4, os.SEEK_CUR)  # normal

                w2 = read_byte(f) / 255.0

                w3 = read_byte(f) / 255.0

                w4 = read_byte(f) / 255.0

                w5 = read_byte(f) / 255.0

                

                b1 = read_byte(f) + 1

                b2 = read_byte(f) + 1

                b3 = read_byte(f) + 1

                b4 = read_byte(f) + 1

                b5 = read_byte(f) + 1

                b6 = read_byte(f) + 1

                b7 = read_byte(f) + 1

                b8 = read_byte(f) + 1

                

                UV_array[c] = read_uv_half(f)

                UV_arrayb[c] = [0, 0, 0]

                

                w6 = read_short(f) / 32767.0

                w7 = read_short(f) / 32767.0

                w8 = 1.0 - (w1 + w2 + w3 + w4 + w5 + w6 + w7)

                

                # 8 bones, sort by weight, keep top 4

                b_list = [b1, b2, b3, b4, b5, b6, b7, b8]

                w_list = [w1, w2, w3, w4, w5, w6, w7, w8]

                

                pairs = list(zip(w_list, b_list))

                pairs.sort(key=lambda x: x[0], reverse=True)

                

                top4 = pairs[:4]

                top4_b = [p[1] for p in top4]

                top4_w = [p[0] for p in top4]

                

                wt = sum(top4_w)

                if wt > 0:

                    top4_w = [w / wt for w in top4_w]

                

                b = [top4_b[0]]

                w = [top4_w[0]]

                for j in range(1, 4):

                    if top4_b[j] not in b:

                        b.append(top4_b[j])

                        w.append(top4_w[j])

                

                wa = sum(w)

                if wa != 1.0:

                    w[0] += 1.0 - wa

                

                if len(b) == 1:

                    BoneID_array[c] = [b[0], b[0], b[0], b[0]]

                    BoneWeight_array[c] = [w[0], w[0], w[0], w[0]]

                elif len(b) == 2:

                    BoneID_array[c] = [b[0], b[1], b[0], b[0]]

                    BoneWeight_array[c] = [w[0], w[1], w[0], w[0]]

                elif len(b) == 3:

                    BoneID_array[c] = [b[0], b[1], b[2], b[0]]

                    BoneWeight_array[c] = [w[0], w[1], w[2], w[0]]

                else:

                    BoneID_array[c] = [b[0], b[1], b[2], b[3]]

                    BoneWeight_array[c] = [w[0], w[1], w[2], w[3]]

                

                f.seek(4, os.SEEK_CUR)  # tangent

                f.seek(4, os.SEEK_CUR)  # zero

                UV_arrayb[c] = read_uv_half(f)  # UV2

                f.seek(4, os.SEEK_CUR)  # zero

            MeshBoneLimit[i] = 4

        

        elif fvf == 0x2F55C03D:

            # 64 bytes: short3 pos, short w1, 4 bytes normal (signed bytes), 4 bytes tangent (signed bytes), 4 bytes bone ids, half2 uv, half2 w2/w3, ... padding

            for c in range(vc):

                VertexPos_array[c] = read_vertex_pos(f)

                w1 = read_short_signed(f) / 32767.0

                f.seek(4, os.SEEK_CUR)  # normal as signed bytes *4

                f.seek(4, os.SEEK_CUR)  # tangent as signed bytes *4

                

                b1 = read_byte(f) + 1

                b2 = read_byte(f) + 1

                b3 = read_byte(f) + 1

                b4 = read_byte(f) + 1

                

                UV_array[c] = read_uv_half(f)

                UV_arrayb[c] = [0, 0, 0]

                

                w2 = read_float16(f)

                w3 = read_float16(f)

                wa = w1 + w2 + w3

                w4 = 1.0 - wa

                

                f.seek(4, os.SEEK_CUR)  # zero

                f.seek(4, os.SEEK_CUR)  # zero or 2 short

                f.seek(4, os.SEEK_CUR)  # zero or 2 short

                f.seek(4, os.SEEK_CUR)  # zero

                f.seek(4, os.SEEK_CUR)  # zero

                f.seek(4, os.SEEK_CUR)  # color ?

                f.seek(4, os.SEEK_CUR)  # ?

                f.seek(4, os.SEEK_CUR)  # ?

                

                b = [b1]

                w = [w1]

                if b2 not in b:

                    b.append(b2)

                    w.append(w2)

                if b3 not in b:

                    b.append(b3)

                    w.append(w3)

                if b4 not in b:

                    b.append(b4)

                    w.append(w4)

                

                wt = sum(w)

                if wt > 0:

                    w = [x / wt for x in w]

                

                wa = sum(w)

                if wa != 1.0:

                    w[0] += 1.0 - wa

                

                if len(b) == 1:

                    BoneID_array[c] = [b[0], b[0], b[0], b[0]]

                    BoneWeight_array[c] = [w[0], w[0], w[0], w[0]]

                elif len(b) == 2:

                    BoneID_array[c] = [b[0], b[1], b[0], b[0]]

                    BoneWeight_array[c] = [w[0], w[1], w[0], w[0]]

                elif len(b) == 3:

                    BoneID_array[c] = [b[0], b[1], b[2], b[0]]

                    BoneWeight_array[c] = [w[0], w[1], w[2], w[0]]

                else:

                    BoneID_array[c] = [b[0], b[1], b[2], b[3]]

                    BoneWeight_array[c] = [w[0], w[1], w[2], w[3]]

            MeshBoneLimit[i] = 4

        

        else:

            # 未知 FVF 格式 - 默认处理

            print("未知 FVF = {} 在偏�? {}".format(hex(fvf), f.tell()))

            stride = MeshInfo_array[i][1]

            for c in range(vc):

                VertexPos_array[c] = read_vertex_pos(f)

                f.seek(6, os.SEEK_CUR)

                f.seek(stride - 20, os.SEEK_CUR)

                UV_array[c] = read_uv_half(f)

                UV_arrayb[c] = [0, 0, 0]

                f.seek(4, os.SEEK_CUR)

        

        # 存储顶点数据

        MeshVertex_array[i] = VertexPos_array

        MeshUV_array[i] = UV_array

        MeshUV_arrayb[i] = UV_arrayb

        MeshBoneID_array[i] = BoneID_array

        MeshBoneWeight_array[i] = BoneWeight_array

    

    # ---- 读取面索�?----

    f.seek(hdr.ptr_triangle, os.SEEK_SET)

    MeshFace_array = [None] * mc

    

    vc_limits = [MeshInfo_array[i][0] for i in range(mc)]

    

    for i in range(mc):

        Face_array = []

        fc = MeshInfo_array[i][5]

        vstart = MeshInfo_array[i][2]

        vlimit = vc_limits[i]

        f.seek(hdr.ptr_triangle + MeshInfo_array[i][4] * 2, os.SEEK_SET)

        

        # 自动检�? 条带还是列表

        peek_shorts = [read_short(f) for _ in range(min(10, fc))]

        f.seek(hdr.ptr_triangle + MeshInfo_array[i][4] * 2, os.SEEK_SET)

        peek_a = peek_shorts[0] if len(peek_shorts) > 0 else 0

        peek_b = peek_shorts[1] if len(peek_shorts) > 1 else 0

        has_ffff = 0xFFFF in peek_shorts

        all_below_vstart = all(s < vstart for s in peek_shorts[:3]) if vstart > 0 else False

        if has_ffff:

            is_strip = True

        elif all_below_vstart and vstart > 0:

            is_strip = False

        elif fc % 3 == 0 and not has_ffff:

            is_strip = False

        else:

            is_strip = True

        

        if is_strip:

            # 三角条带

            f1t, f2t = peek_a, peek_b

            d = 2

            while d < fc:

                cf = read_short(f)

                if cf == 0xFFFF:

                    f1t = read_short(f)

                    f2t = read_short(f)

                    d += 3

                else:

                    if d % 2 == 1:

                        cfa = [cf, f2t, f1t]

                    else:

                        cfa = [f1t, f2t, cf]

                    v0 = cfa[0] - vstart

                    v1 = cfa[1] - vstart

                    v2 = cfa[2] - vstart

                    if 0 <= v0 < vlimit and 0 <= v1 < vlimit and 0 <= v2 < vlimit:

                        Face_array.append([int(v0), int(v1), int(v2)])

                    f1t = f2t

                    f2t = cf

                    d += 1

        else:

            # 三角列表

            face_count = fc // 3

            # 重新定位到起始位置（因为 peek 已经读了 2 �?short�?

            f.seek(hdr.ptr_triangle + MeshInfo_array[i][4] * 2, os.SEEK_SET)

            for c in range(face_count):

                fi = read_face(f)

                face = [fi[0] - vstart, fi[1] - vstart, fi[2] - vstart]

                if 0 <= face[0] < vlimit and 0 <= face[1] < vlimit and 0 <= face[2] < vlimit:

                    Face_array.append([int(face[0]), int(face[1]), int(face[2])])

        MeshFace_array[i] = Face_array

    

    # ---- 构建网格 ----

    # 创建 LOD 空对象组 - 使用直接 API 避免崩溃

    LodEmpties = {}

    lod_levels = [1, 2, 3, 4, 5, 6, 249, 252, 254, 255]

    for lod in lod_levels:

        empty = bpy.data.objects.new("LodGroup_{}".format(lod), None)

        empty.empty_display_type = 'PLAIN_AXES'

        empty.empty_display_size = 10.0

        bpy.context.collection.objects.link(empty)

        LodEmpties[lod] = empty

    

    other_mesh = bpy.data.objects.new("OtherMesh", None)

    other_mesh.empty_display_type = 'PLAIN_AXES'

    other_mesh.empty_display_size = 10.0

    bpy.context.collection.objects.link(other_mesh)

    

    # 创建网格

    for i in range(mc):

        verts = MeshVertex_array[i]

        faces = MeshFace_array[i]

        

        if verts is None or faces is None or len(verts) == 0 or len(faces) == 0:

            continue

        

        # 创建网格数据

        mesh_data = bpy.data.meshes.new("temp_mesh")

        mesh_data.from_pydata(verts, [], faces)

        mesh_data.update()

        

        # 创建网格对象

        mesh_obj = bpy.data.objects.new("Mesh", mesh_data)

        bpy.context.collection.objects.link(mesh_obj)

        

        # 命名

        fvf_hex = hex(MeshInfo_array[i][8])

        lod_lvl = MeshInfo_array[i][7]

        mat_id = MeshInfo_array[i][9]

        unk05 = MeshInfo_array[i][10]

        unk01 = MeshInfo_array[i][11]

        meshtype = MeshInfo_array[i][12]

        mesh_obj.name = "Mesh_{}_{}_LODx{}_MatID:{}_Group:{}_DisplayMode:{}_Type:{}".format(

            paddstring(3, str(i + 1)),

            paddstring(10, fvf_hex),

            lod_lvl, mat_id, unk05, unk01, meshtype

        )

        

        mesh_obj.scale = (MeshScale[0], MeshScale[1], MeshScale[2])

        

        vc = MeshInfo_array[i][0]

        

        # 构建 UV - 修复：按 loop �?vertex_index 映射，而非直接�?loop 索引

        uv_data = MeshUV_array[i]

        if uv_data and len(uv_data) > 0 and any(u is not None for u in uv_data):

            uv_layer = mesh_data.uv_layers.new(name="UVMap")

            if uv_layer:

                for loop_idx, loop_vert in enumerate(mesh_data.loops):

                    vi = loop_vert.vertex_index

                    if vi < len(uv_data) and uv_data[vi] is not None:

                        uv_layer.data[loop_idx].uv = (uv_data[vi][0], uv_data[vi][1])

        

        # 构建 UV2 (lightmap)

        uv2_data = MeshUV_arrayb[i]

        if uv2_data and len(uv2_data) > 0 and any(u is not None and u != [0, 0, 0] for u in uv2_data):

            uv2_layer = mesh_data.uv_layers.new(name="UVMap_Lightmap")

            if uv2_layer:

                for c in range(min(len(uv2_data), len(faces) * 3)):

                    if c < len(uv2_data) and uv2_data[c] is not None:

                        uv2_layer.data[c].uv = (uv2_data[c][0], uv2_data[c][1])

        

        # 蒙皮 (Vertex Groups)

        bone_ids = MeshBoneID_array[i]

        bone_weights = MeshBoneWeight_array[i]

        

        if bone_ids is not None and len(bone_ids) > 0 and bone_ids[0] is not None:

            # 创建顶点�?

            used_bones = set()

            for c in range(vc):

                if c < len(bone_ids) and bone_ids[c] is not None:

                    for bid in bone_ids[c]:

                        if bid > 0:

                            used_bones.add(bid)

            

            # 确保骨骼对象存在

            for bid in used_bones:

                if bid <= len(BoneArray):

                    bone_name = BoneArray[bid - 1].name

                    if bone_name not in mesh_obj.vertex_groups:

                        mesh_obj.vertex_groups.new(name=bone_name)

            

            # 分配权重

            for c in range(vc):

                if c < len(bone_ids) and bone_ids[c] is not None and c < len(bone_weights) and bone_weights[c] is not None:

                    for j in range(len(bone_ids[c])):

                        bid = bone_ids[c][j]

                        w = bone_weights[c][j]

                        if bid > 0 and bid <= len(BoneArray) and w > 0:

                            bone_name = BoneArray[bid - 1].name

                            if bone_name in mesh_obj.vertex_groups:

                                mesh_obj.vertex_groups[bone_name].add([c], w, 'REPLACE')

        

        # 设置 LOD 父子关系

        lod_lvl = MeshInfo_array[i][7]

        if bone_ids is not None and len(bone_ids) > 0 and bone_ids[0] is not None:

            # 有骨骼的网格

            if lod_lvl in LodEmpties:

                mesh_obj.parent = LodEmpties[lod_lvl]

            else:

                mesh_obj.parent = other_mesh

        else:

            # 无骨骼网�?

            mesh_obj.parent = other_mesh

    

    # 更新 UI 列表 (后续�?UI 面板处理)

    print("MOD 文件导入完成: {}".format(filepath))

    

    f.close()

    return {'FINISHED'}





def import_sbc_file(filepath):

    """

    导入 .sbc 碰撞文件�?Blender

    对应原始脚本 ImportsbcButton (lines 801-911)

    

    参数:

        filepath: .sbc 文件路径

    """

    fname = os.path.splitext(os.path.basename(filepath))[0]

    

    with open(filepath, "rb") as f:

        # "SBC" magic

        magic = read_fixed_string(f, 3)

        version = read_byte(f)

        if magic != "SBC":

            print("错误: 不是有效�?SBC 文件")

            return

        

        f.seek(16, 1)  # skip unknown

        

        unkcounta = read_long(f)

        ncounta = read_long(f)

        vtcount = read_long(f)

        

        f.seek(212, 0)  # seek_set

        fcountA = read_long(f)  # group1 face count

        f.seek(12, 1)  # seek_cur

        

        faceArray = []

        

        # 读取 group1 面数�?(112 bytes each)

        for i in range(fcountA):

            color_val = read_long(f)

            p1 = read_short(f) + 1

            p2 = read_short(f) + 1

            p3 = read_short(f) + 1

            p4 = read_short(f) + 1

            f.seek(100, 1)  # 0xCDCDCDCD then floats

        

        f.seek(8, 1)   # ???

        f.seek(40, 1)  # ???

        f.seek(32, 1)  # ???

        f.seek(96, 1)  # ???

        

        # 读取 group2 面数�?

        for i in range(ncounta):

            f.seek(12, 1)  # face normal?

            p1 = read_short(f) + 1

            p2 = read_short(f) + 1

            p3 = read_short(f) + 1

            p4 = read_short(f) + 1  # groupid?

            f.seek(12, 1)  # int zero, 4 bytes flags, int zero

            faceArray.append((p1, p2, p3))

        

        # 读取顶点

        vertArray = []

        for i in range(vtcount):

            vx = read_float(f)

            vy = read_float(f)

            vz = read_float(f)

            vw = read_float(f)

            # 坐标转换: [vx, -vz, vy] (�?.mod 导入)

            vertArray.append(Vector((vx, -vz, vy)))

        

        # 创建 Blender 网格

        mesh_data = bpy.data.meshes.new(name=fname)

        mesh_obj = bpy.data.objects.new(name=fname, object_data=mesh_data)

        

        # 添加到场�?

        bpy.context.collection.objects.link(mesh_obj)

        

        # 构建网格

        mesh_data.from_pydata(vertArray, [], faceArray)

        mesh_data.update()

        

        # 设置半透明材质颜色 (灰色, 半透明)

        mat = bpy.data.materials.new(name=fname + "_collision")

        mat.use_nodes = True

        bsdf = mat.node_tree.nodes.get("Principled BSDF")

        if bsdf:

            bsdf.inputs[0].default_value = (0.5, 0.5, 0.5, 1.0)  # 灰色

            bsdf.inputs[21].default_value = 0.5  # Alpha

        mat.blend_method = 'BLEND'

        if mesh_obj.data.materials:

            mesh_obj.data.materials[0] = mat

        else:

            mesh_obj.data.materials.append(mat)

        

        mesh_obj.show_wire = True

        

        print("SBC 碰撞文件导入完成: {}".format(filepath))





def import_adr_file(filepath):

    """

    导入 .adr 门数据文件到 Blender

    对应原始脚本 ImportadrButton (lines 501-647)

    

    参数:

        filepath: .adr 文件路径

    """

    fname = os.path.splitext(os.path.basename(filepath))[0]

    

    with open(filepath, "rb") as f:

        f.seek(536, 0)  # start of header

        

        f.seek(4, 1)  # seek_cur

        blocksize = read_long(f)

        

        f.seek(4, 1)  # seek_cur

        mAutodelete = read_byte(f)

        

        vtcount = read_long(f)

        

        for i in range(vtcount):  # 132 byte data per entry

            ida = read_short(f)

            idb = read_short(f)

            idc = read_short(f)

            idd = read_short(f)

            

            f.seek(4, 1)  # seek_cur

            ide = read_short(f)

            idf = read_short(f)

            idg = read_short(f)

            idh = read_short(f)

            

            f.seek(4, 1)  # seek_cur

            bdata = read_byte(f)

            

            f.seek(4, 1)  # seek_cur

            bdatb = read_byte(f)

            

            f.seek(4, 1)  # seek_cur

            bdatc = read_byte(f)

            

            f.seek(4, 1)  # seek_cur

            bdatd = read_byte(f)

            

            # Read mAreahitData (4 points)

            pointcount = read_long(f)  # always 4

            

            pxa = read_float(f)

            pza = read_float(f)

            

            pxb = read_float(f)

            pzb = read_float(f)

            

            pxc = read_float(f)

            pzc = read_float(f)

            

            pxd = read_float(f)

            pzd = read_float(f)

            

            # read mPos

            f.seek(4, 1)  # seek_cur

            x = read_float(f)

            y = read_float(f)

            z = read_float(f)

            w = read_float(f)

            

            # 构建碰撞平面顶点 (坐标转换: [x, -z, y])

            vertArray = [

                Vector((pxa, -pza, y)),

                Vector((pxb, -pzb, y)),

                Vector((pxc, -pzc, y)),

                Vector((pxd, -pzd, y)),

            ]

            

            faceArray = [(1, 2, 3), (1, 3, 4)]

            

            # read mStage

            f.seek(4, 1)

            mstage = read_byte(f)

            

            # read mRoom

            f.seek(4, 1)

            mroom = read_byte(f)

            

            # read mCut (door animation)

            f.seek(4, 1)

            mCut = read_byte(f)

            

            # read mKey (door key needed)

            f.seek(4, 1)

            mKey = read_byte(f)

            

            # read mPage

            f.seek(4, 1)

            mPage = read_long(f)

            

            # read mYAngle

            f.seek(4, 1)

            ry = read_float(f)

            

            # 计算宽度和深�?

            ppd = (pzb - pza)

            ppw = (pxd - pxa)

            

            # 计算中心

            ppcx = (pxa + pxd) / 2

            ppcz = (pza + pzb) / 2

            

            # 创建门碰撞盒 (Box)

            bpy.ops.mesh.primitive_box_add(

                size=1,

                location=(x, -z, y)

            )

            box_obj = bpy.context.active_object

            box_obj.scale = (10, 10, 100)

            box_obj.name = "DoorWrapPOS_{}".format(i + 1)

            

            # 应用旋转 (Y�?

            q1 = Quaternion((0, 0, ry, 0))

            box_obj.rotation_euler = q1.to_euler()

            

            # 设置线框颜色 (蓝色�?

            mat = bpy.data.materials.new(name="DoorWrapPOS_{}_mat".format(i + 1))

            mat.use_nodes = True

            bsdf = mat.node_tree.nodes.get("Principled BSDF")

            if bsdf:

                bsdf.inputs[0].default_value = (0.0, i * 0.1, 1.0, 1.0)

            if box_obj.data.materials:

                box_obj.data.materials[0] = mat

            else:

                box_obj.data.materials.append(mat)

            

            # 创建门区域网�?(DoorWrapZONE)

            mesh_data = bpy.data.meshes.new(name="DoorWrapZONE_{}".format(i + 1))

            mesh_obj = bpy.data.objects.new(name="DoorWrapZONE_{}".format(i + 1), object_data=mesh_data)

            bpy.context.collection.objects.link(mesh_obj)

            

            mesh_data.from_pydata(vertArray, [], faceArray)

            mesh_data.update()

            

            # 设置材质 (红色�?

            mat2 = bpy.data.materials.new(name="DoorWrapZONE_{}_mat".format(i + 1))

            mat2.use_nodes = True

            bsdf2 = mat2.node_tree.nodes.get("Principled BSDF")

            if bsdf2:

                bsdf2.inputs[0].default_value = (1.0, 0.0, i * 0.1, 1.0)

            if mesh_obj.data.materials:

                mesh_obj.data.materials[0] = mat2

            else:

                mesh_obj.data.materials.append(mat2)

            

            mesh_obj.show_wire = True

            

            # 打印元数�?

            print("Door {}: Stage={}, Room={}, Cut={}, Key={}, Page={}".format(

                i + 1, mstage, mroom, mCut, mKey, mPage))

        

        print("ADR 门数据文件导入完�? {}".format(filepath))





def import_ems_file(filepath):

    """

    导入 .ems 敌人出生数据文件�?Blender

    对应原始脚本 ImportemsButton (lines 649-786)

    

    参数:

        filepath: .ems 文件路径

    """

    fname = os.path.splitext(os.path.basename(filepath))[0]

    

    with open(filepath, "rb") as f:

        f.seek(949, 0)  # start of ems header

        

        # "SME" magic

        magic = read_fixed_string(f, 3)

        if magic != "SME":

            print("错误: 不是有效�?EMS 文件")

            return

        

        f.seek(18, 1)  # seek_cur

        vtcount = read_short(f)

        

        # skip xfs header

        f.seek(2104, 0)  # seek_set

        

        # objArrayB Part

        ncount = read_long(f)  # must be same as vtcount

        

        objArrayB_entries = []

        

        for i in range(vtcount):

            entry = EMSEntryB()

            entry.offset = f.tell()

            

            entry.IDA = read_short(f)  # 8

            entry.IDB = read_short(f)

            entry.IDC = read_short(f)

            entry.IDD = read_short(f)

            

            # read position

            entry.onea = read_long(f)  # 16

            entry.px = read_float(f)

            entry.py = read_float(f)

            entry.pz = read_float(f)

            entry.pw = read_float(f)

            

            # read rotation

            entry.oneb = read_long(f)  # 16

            entry.rx = read_float(f)

            entry.ry = read_float(f)

            entry.rz = read_float(f)

            entry.rw = read_float(f)

            

            # 四元数坐标转�? (rx, -rz, ry, rw)

            q1 = Quaternion((entry.rw, entry.rx, -entry.rz, entry.ry))

            

            entry.onec = read_long(f)  # 5

            entry.bdta = read_byte(f)

            

            entry.oned = read_long(f)  # 5

            entry.bdtb = read_byte(f)

            

            entry.onee = read_long(f)  # 5

            entry.bdtc = read_byte(f)

            

            entry.onef = read_long(f)  # 5

            entry.bidtag = read_byte(f)  # id tag: 03=jill, 0c=zombie

            

            entry.oneg = read_long(f)  # 8

            entry.IDE = read_short(f)

            entry.IDF = read_short(f)

            

            entry.oneh = read_long(f)  # 6

            entry.IDG = read_short(f)

            

            entry.onei = read_long(f)  # 6

            entry.IDH = read_short(f)

            

            entry.onej = read_long(f)  # 5

            entry.bingame = read_byte(f)  # cutscene flag=02, ingame=00

            

            objArrayB_entries.append(entry)

            

            # 创建金字塔对象表示敌人出生点

            bpy.ops.mesh.primitive_cone_add(

                vertices=4,

                radius1=10,

                radius2=0,

                depth=100,

                location=(entry.px, -entry.pz, entry.py)

            )

            pyramid_obj = bpy.context.active_object

            pyramid_obj.name = "EnemySpawn_{}".format(i + 1)

            

            # 应用旋转

            pyramid_obj.rotation_euler = q1.to_euler()

            

            # 设置材质 (绿色�?

            mat = bpy.data.materials.new(name="EnemySpawn_{}_mat".format(i + 1))

            mat.use_nodes = True

            bsdf = mat.node_tree.nodes.get("Principled BSDF")

            if bsdf:

                bsdf.inputs[0].default_value = (0.0, 1.0, (i + 1) * 0.1, 1.0)

            if pyramid_obj.data.materials:

                pyramid_obj.data.materials[0] = mat

            else:

                pyramid_obj.data.materials.append(mat)

            

            # 打印条目信息

            print("EnemySpawn {}: IDA={}, IDB={}, IDC={}, IDD={}, "

                  "Pos=({:.2f}, {:.2f}, {:.2f}), "

                  "Rot=({:.2f}, {:.2f}, {:.2f}, {:.2f}), "

                  "BoneIDTag={}, InGame={}".format(

                i + 1, entry.IDA, entry.IDB, entry.IDC, entry.IDD,

                entry.px, entry.py, entry.pz,

                entry.rx, entry.ry, entry.rz, entry.rw,

                entry.bidtag, entry.bingame))

        

        print("EMS 敌人出生数据文件导入完成: {}".format(filepath))

