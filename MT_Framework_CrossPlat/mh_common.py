# -*- coding: utf-8 -*-
"""
MT Framework MHGU Model Importer/Exporter for Blender
=====================================================
从 3ds Max 2010 脚本 mh_common.ms 转换而来
支持 MT Framework 引擎的 .mod, .sbc, .adr, .ems 文件格式
游戏支持: MHGU(Switch), DMC4SE, Lost Planet 2, Dragon's Dogma,
          Resident Evil 0/1/2/6/7, RE Revelations 1/2

Blender 版本要求: 2.80+
"""

import bpy
import struct
import math
import os
import re
from mathutils import Vector, Matrix, Quaternion, Euler
from bpy_extras.io_utils import ImportHelper, ExportHelper
from bpy.props import (
    StringProperty, BoolProperty, IntProperty, FloatProperty,
    EnumProperty, CollectionProperty
)
from bpy.types import Operator, Panel, AddonPreferences

# ============================================================
# 全局变量
# ============================================================
mod_ver = 0
hidedege = False
hidelod0 = False

SCRIPT_VERSION = "MHGU MT_Framework Blender"

# ============================================================
# 数据结构体 (使用 dataclasses 或简单类)
# ============================================================
class Header:
    """MOD 文件头结构 (52 bytes)"""
    def __init__(self):
        self.BoneCount = 0
        self.MeshCount = 0
        self.MatCount = 0
        self.VertCount = 0
        self.TriangleCount = 0
        self.VertexIds = 0
        self.VertexBufferSize = 0
        self.Padding = 0
        self.BoneMapCount = 0
        self.ptr_Bone = 0
        self.ptr_BoneMap = 0
        self.ptr_MatID = 0
        self.ptr_Mesh = 0
        self.ptr_vertex = 0
        self.ptr_triangle = 0
        self.EndSize = 0


class BoneInfo:
    """骨骼信息结构 (16 bytes)"""
    def __init__(self):
        self.ID = 0
        self.Parent = 0
        self.Child = 0
        self.uk1 = 0
        self.Trans = [0.0, 0.0, 0.0]
        self.uk2 = 0.0
        self.uk3 = 0.0


class MeshHeader:
    """网格头结构 (48 bytes)"""
    def __init__(self):
        self.meshtype = 0
        self.vertCount = 0
        self.unk01 = 0
        self.MatId = 0
        self.lodLevel = 0
        self.unk04 = 0
        self.vertFlag = 0
        self.vertStride = 0
        self.unk05 = 0
        self.vertStart = 0
        self.vertBase = 0
        self.fvfInfo = 0
        self.faceStart = 0
        self.faceCount = 0
        self.faceBase = 0
        self.bonemapindex = 0
        self.weightmaps = 0
        self.unk07 = 0
        self.unk08 = 0
        self.min_index = 0
        self.max_index = 0
        self.unk09 = 0


class EMSEntryA:
    """EMS 条目 A 部分"""
    def __init__(self):
        self.name = ""
        self.offset = 0
        self.IDA = 0
        self.SlotID = 0
        self.IDB = 0
        self.IDC = 0
        self.onea = 0
        self.IDD = 0
        self.oneb = 0
        self.ttCount = 0
        self.onec = 0
        self.idcount = 0
        self.IDE = 0
        self.IDF = 0
        self.CID = 0
        self.FFA = 0
        self.FFB = 0
        self.FFC = 0


class EMSEntryB:
    """EMS 条目 B 部分"""
    def __init__(self):
        self.name = ""
        self.offset = 0
        self.IDA = 0
        self.IDB = 0
        self.IDC = 0
        self.IDD = 0
        self.onea = 0
        self.px = 0.0
        self.py = 0.0
        self.pz = 0.0
        self.pw = 0.0
        self.oneb = 0
        self.rx = 0.0
        self.ry = 0.0
        self.rz = 0.0
        self.rw = 0.0
        self.onec = 0
        self.bdta = 0
        self.oned = 0
        self.bdtb = 0
        self.onee = 0
        self.bdtc = 0
        self.onef = 0
        self.bidtag = 0
        self.oneg = 0
        self.IDE = 0
        self.IDF = 0
        self.oneh = 0
        self.IDG = 0
        self.onei = 0
        self.IDH = 0
        self.onej = 0
        self.bingame = 0


class BoneEntry:
    """骨骼条目"""
    def __init__(self):
        self.name = ""
        self.offsetpos = []
        self.offsetmatl = []
        self.offsetmatr = []
        self.px = []
        self.py = []
        self.pz = []
        self.mata = []
        self.matb = []


# ============================================================
# 二进制读取工具函数
# ============================================================

def read_byte(f):
    """读取 1 字节 (unsigned)"""
    data = f.read(1)
    if not data:
        return 0
    return struct.unpack('<B', data)[0]


def read_short(f):
    """读取 2 字节 (unsigned short, little-endian)"""
    data = f.read(2)
    if not data or len(data) < 2:
        return 0
    return struct.unpack('<H', data)[0]


def read_short_signed(f):
    """读取 2 字节 (signed short, little-endian)"""
    data = f.read(2)
    if not data or len(data) < 2:
        return 0
    return struct.unpack('<h', data)[0]


def read_long(f):
    """读取 4 字节 (unsigned int, little-endian)"""
    data = f.read(4)
    if not data or len(data) < 4:
        return 0
    return struct.unpack('<I', data)[0]


def read_long_signed(f):
    """读取 4 字节 (signed int, little-endian)"""
    data = f.read(4)
    if not data or len(data) < 4:
        return 0
    return struct.unpack('<i', data)[0]


def read_float(f):
    """读取 4 字节 (float, little-endian)"""
    data = f.read(4)
    if not data or len(data) < 4:
        return 0.0
    return struct.unpack('<f', data)[0]


def write_byte(f, val):
    """写入 1 字节"""
    f.write(struct.pack('<B', val & 0xFF))


def write_short(f, val):
    """写入 2 字节 (unsigned short)"""
    f.write(struct.pack('<H', val & 0xFFFF))


def write_long(f, val):
    """写入 4 字节 (unsigned int)"""
    f.write(struct.pack('<I', val & 0xFFFFFFFF))


def write_float(f, val):
    """写入 4 字节 (float)"""
    f.write(struct.pack('<f', val))


def write_string(f, s):
    """写入字符串 (带 null 终止符)"""
    f.write(s.encode('ascii') + b'\x00')


# ============================================================
# 大端读取/写入函数
# ============================================================

def read_be_long(f):
    """读取 4 字节 (unsigned int, big-endian)"""
    data = f.read(4)
    if not data or len(data) < 4:
        return 0
    return struct.unpack('>I', data)[0]


def read_be_short(f):
    """读取 2 字节 (unsigned short, big-endian)"""
    data = f.read(2)
    if not data or len(data) < 2:
        return 0
    return struct.unpack('>H', data)[0]


def read_be_float(f):
    """读取 4 字节 (float, big-endian)"""
    data = f.read(4)
    if not data or len(data) < 4:
        return 0.0
    return struct.unpack('>f', data)[0]


def write_be_float(f, flt):
    """写入 4 字节 (float, big-endian)"""
    f.write(struct.pack('>f', flt))


def write_be_short(f, num):
    """写入 2 字节 (unsigned short, big-endian)"""
    f.write(struct.pack('>H', num & 0xFFFF))


def write_be_long(f, num):
    """写入 4 字节 (unsigned int, big-endian)"""
    f.write(struct.pack('>I', num & 0xFFFFFFFF))


def write_short_float(f, bscale, flt):
    """写入带缩放的 short float (big-endian)"""
    flt = flt * (2 ** bscale)
    if flt >= (0xFFFF / 2):
        flt += 0xFFFF
    write_be_short(f, int(flt))


def calc_coord(f, bscale):
    """读取 big-endian short 并转换为坐标"""
    fl = float(read_be_short(f))
    if fl >= (0xFFFF / 2):
        fl -= 0xFFFF
    return fl / (2 ** bscale)


def calc_tcoord(f):
    """读取 big-endian short 并转换为纹理坐标"""
    fl = float(read_be_short(f)) / 32767.5
    if fl >= 1.0:
        fl -= 2.0
    return fl


# ============================================================
# 半精度浮点数 (float16) 转换
# ============================================================

def read_float16(f):
    """读取 2 字节半精度浮点数并转换为 float32"""
    hf = read_short(f)
    sign = (hf >> 15) & 1
    exponent = ((hf >> 10) & 0x1F) - 15
    fraction = hf & 0x03FF

    if exponent == -15:
        if fraction == 0:
            return 0.0
        output = fraction / 1024.0 * (2 ** (-14))
    elif exponent == 16:
        return 0.0  # NaN/Inf → 0
    else:
        output = (1.0 + fraction / 1024.0) * (2 ** exponent)

    if sign:
        output = -output
    return output * 2.0


def float_to_short(fValue):
    """将 float32 转换为半精度浮点数 (uint16)"""
    import struct as _struct

    # 将 float 打包为 uint32
    Src = _struct.unpack('<I', _struct.pack('<f', fValue))[0]

    Sign = (Src >> 31) & 1
    exponent = ((Src >> 23) & 0xFF) - 127 + 15
    Mantissa = Src & 0x007FFFFF

    if 0 <= exponent <= 30:
        Result = (Sign << 15) | (exponent << 10) | ((Mantissa + 0x00001000) >> 13)
    else:
        if Src == 0:
            Result = 0
        else:
            if exponent <= 0:
                if exponent <= -10:
                    Result = 0
                else:
                    Mantissa = (Mantissa | 0x00800000) >> (1 - exponent)
                    if (Mantissa & 0x00001000):
                        Mantissa = Mantissa + 0x00002000
                        Result = (Sign << 15) | (Mantissa >> 13)
                    else:
                        Result = 0
            else:
                if exponent == 255 - 127 + 15:
                    if Mantissa == 0:
                        Result = (Sign << 15) | 0x7C00
                    else:
                        Result = (Sign << 15) | 0x7C00 | (Mantissa >> 13)
                else:
                    if (Mantissa & 0x00001000):
                        Mantissa = Mantissa + 0x00002000
                        if (Mantissa & 0x00800000):
                            Mantissa = 0
                            exponent = exponent + 1
                    if exponent >= 30:
                        Result = (Sign << 15) | 0x7C00
                    else:
                        Result = (Sign << 15) | (exponent << 10) | (Mantissa >> 13)
    return Result


def FShort(fValue):
    """float32 -> half-float (uint16) 的别名"""
    return float_to_short(fValue)


# ============================================================
# 权重比较函数 (用于排序)
# ============================================================
def w_comp(a, b):
    """按权重值降序比较"""
    if a[0] > b[0]:
        return -1
    elif a[0] < b[0]:
        return 1
    return 0


# ============================================================
# 字符串工具函数
# ============================================================

def read_fixed_string(f, fixed_len):
    """读取固定长度的 null-terminated 字符串"""
    s = b''
    length = 0
    finished = False
    for i in range(fixed_len):
        c = read_byte(f)
        if c == 0:
            finished = True
        if finished:
            continue
        s += bytes([c])
        if c != 32:
            length = i + 1
    return s[:length].decode('ascii', errors='replace')


def paddstring(length, instring):
    """用 0 填充字符串到指定长度"""
    s = str(instring)
    if len(s) <= length:
        return '0' * (length - len(s)) + s
    else:
        return s[:length]


# ============================================================
# 坐标/UV/顶点读取函数
# ============================================================

def read_vec3_pos(f):
    """读取 float3 位置 (坐标转换: x, z, -y)"""
    x = read_float(f)
    z = read_float(f)
    y = -read_float(f)
    return [x, y, z]


def read_vertex_pos(f):
    """读取 short3 位置 (归一化到 32767)"""
    x = read_short_signed(f) / 32767.0
    z = read_short_signed(f) / 32767.0
    y = -read_short_signed(f) / 32767.0
    return [x, y, z]


def read_uv_half(f):
    """读取半精度 UV (y 翻转)"""
    u = read_float16(f)
    v = read_float16(f) * -1.0 + 1.0
    return [u, v, 0.0]


def read_bone_id(f):
    """读取 4 字节骨骼 ID (+1 转为 1-indexed)"""
    return [read_byte(f) + 1, read_byte(f) + 1, read_byte(f) + 1, read_byte(f) + 1]


def read_bone_weight(f):
    """读取 4 字节骨骼权重"""
    return [read_byte(f), read_byte(f), read_byte(f), read_byte(f)]


def read_matrix(f):
    """读取 4x3 变换矩阵 (16 floats)，返回 Blender 矩阵"""
    row1 = [read_float(f), read_float(f), read_float(f), read_float(f)]
    row2 = [read_float(f), read_float(f), read_float(f), read_float(f)]
    row3 = [read_float(f), read_float(f), read_float(f), read_float(f)]
    # MaxScript: tYZ = [-(f12), -(f13), f14]; row4 = [tYZ.x, tYZ.z, tYZ.y, f15] = [-(f12), f14, -(f13), f15]
    x = -read_float(f)   # -(f12)
    z = -read_float(f)   # -(f13)
    y = read_float(f)    # f14
    tw = read_float(f)   # f15
    mat = Matrix((
        (row1[0], row1[1], row1[2], row1[3]),
        (row2[0], row2[1], row2[2], row2[3]),
        (row3[0], row3[1], row3[2], row3[3]),
        (x, y, z, tw),
    ))
    return mat


def read_face(f):
    """读取 3 个 short 索引"""
    return [read_short(f), read_short(f), read_short(f)]


def get_bound(f):
    """读取 4 个 float 边界"""
    return [read_float(f), read_float(f), read_float(f), read_float(f)]


def floattosshort(Var):
    """float 转 signed short"""
    if Var < 32768.0:
        return Var
    else:
        return -(65536.0 - Var)


# ============================================================
# 读取 Header
# ============================================================

def read_header(f):
    """读取 MOD 文件头 (52 bytes)"""
    h = Header()
    h.BoneCount = read_short(f)
    h.MeshCount = read_short(f)
    h.MatCount = read_short(f)
    h.VertCount = read_long(f)
    h.TriangleCount = read_long(f)
    h.VertexIds = read_long(f)
    h.VertexBufferSize = read_long(f)
    h.Padding = read_long(f)
    h.BoneMapCount = read_long(f)
    h.ptr_Bone = read_long(f)
    h.ptr_BoneMap = read_long(f)
    h.ptr_MatID = read_long(f)
    h.ptr_Mesh = read_long(f)
    h.ptr_vertex = read_long(f)
    h.ptr_triangle = read_long(f)
    h.EndSize = read_long(f)
    return h


# ============================================================
# 读取 BoneInfo
# ============================================================

def read_bone_info(f):
    """读取骨骼信息 (16 bytes)"""
    info = BoneInfo()
    info.ID = read_byte(f)
    info.Parent = read_byte(f)
    info.Child = read_byte(f)
    info.uk1 = read_byte(f)
    info.Trans = [read_float(f), read_float(f), read_float(f)]
    info.uk2 = read_float(f)
    info.uk3 = read_float(f)
    return info


# ============================================================
# 读取 MeshHeader
# ============================================================

def read_mesh_header(f):
    """读取网格头 (48 bytes)"""
    m = MeshHeader()
    m.meshtype = read_short(f)
    m.vertCount = read_short(f)
    m.unk01 = read_byte(f)
    m.MatId = read_short(f)
    m.lodLevel = read_byte(f)
    m.unk04 = read_byte(f)
    m.vertFlag = read_byte(f)
    m.vertStride = read_byte(f)
    m.unk05 = read_byte(f)
    m.vertStart = read_long(f)
    m.vertBase = read_long(f)
    m.fvfInfo = read_long(f)
    m.faceStart = read_long(f)
    m.faceCount = read_long(f)
    m.faceBase = read_long(f)
    m.bonemapindex = read_byte(f)
    m.weightmaps = read_byte(f)
    m.unk07 = read_byte(f)
    m.unk08 = read_byte(f)
    m.min_index = read_short(f)
    m.max_index = read_short(f)
    m.unk09 = read_long(f)
    return m


def get_skin_weights(obj, vertex_index):
    """Get skin weights for a vertex from Blender vertex groups.
    Returns (bone_indices_list, weights_list) where bone_indices are 0-based.
    """
    bones = []
    weights = []
    
    if obj.vertex_groups:
        for vg in obj.vertex_groups:
            try:
                weight = vg.weight(vertex_index)
                if weight > 0.001:
                    bones.append(vg.index)
                    weights.append(weight)
            except:
                pass
    
    combined = list(zip(bones, weights))
    combined.sort(key=lambda x: -x[1])
    
    if combined:
        bones = [b for b, w in combined]
        weights = [w for b, w in combined]
    else:
        bones = [0]
        weights = [1.0]
    
    return bones, weights


# ============================================================
# 注册 / 注销
# ============================================================

def register():
    """注册所有 MT Framework 模块"""
    # 注册 UI 模块
    from . import mh_ui
    mh_ui.register()


def unregister():
    """注销所有 MT Framework 模块"""
    from . import mh_ui
    mh_ui.unregister()


if __name__ == "__main__":
    register()
