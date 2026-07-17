# -*- coding: utf-8 -*-
"""
MT Framework MHGU - MOD Export
Full vertex+face replacement using original 3ds Max encoder
"""
import bpy, os, struct
from mathutils import Vector
from io import BytesIO
from .Mod import MODHeader, MeshHeaderStruct
from .mh_common import get_skin_weights, float_to_short



def _build_bone_map(obj):
    bm = {}; es = {}
    for o in bpy.data.objects:
        if o.type == 'EMPTY' and o.name.startswith('b_'):
            try: es[o.name] = int(o.name.split('_')[2]) - 1
            except: pass
    if obj.vertex_groups:
        for vg in obj.vertex_groups:
            if vg.name in es: bm[vg.index] = es[vg.name]
            else:
                try: bm[vg.index] = int(vg.name.split('_')[2]) - 1
                except: bm[vg.index] = vg.index
    return bm

def _short_pos(p):
    return (max(-32767, min(32767, int(p.x*32767))),
            max(-32767, min(32767, int(p.y*32767))),
            max(-32767, min(32767, int(p.z*32767))))

def _norm_byte(v): return max(0, min(255, int(v*127+127)))
def _weight_byte(w): return max(0, min(255, int(w*255)))
def _weight_short(w): return max(-32767, min(32767, int(w*32767)))

def _pad4(b): return [b[0], b[1] if len(b)>1 else b[0], b[2] if len(b)>2 else b[0], b[3] if len(b)>3 else b[0]]
def _pad2w(w): return [w[0], w[1] if len(w)>1 else 0.0]
def _pad4w(w): return [w[0], w[1] if len(w)>1 else 0.0, w[2] if len(w)>2 else 0.0, w[3] if len(w)>3 else 0.0]

def _write_vbuf(fvf, vc, gp, gu, gn, gt, gsk, stride=24):
    """Vertex encoder for all MT Framework FVF types"""
    buf = bytearray(); h = float_to_short
    _is_short_pos = fvf not in (0xA7D7D036, 0x207D6037, 0xD1A47038, 0xD8297028,
                                0xC66FA03A, 0x5E7F202C, 0x49B4F029, 0x63B6C02F,
                                0x747D1031, 0x9399C033, 0xB86DE02A, 0x12553032, 0x926FD02E)
    for c in range(vc):
        p = gp(c); u = gu(c); n = gn(c); t = gt(c)
        nb = Vector((_norm_byte(n.x), _norm_byte(n.y), _norm_byte(n.z)))
        tb = Vector((_norm_byte(t.x), _norm_byte(t.y), _norm_byte(t.z)))
        b,w = gsk(c)
        start = len(buf)

        # --- short3 position helper ---
        if _is_short_pos:
            cx, cy, cz = _short_pos(p)
        else:
            fx, fy, fz = p.x, p.y, p.z

        # === GROUP 0: 12 bytes, 1 bone, no normals ===
        if fvf in (0xB0983013, 0xB0983014):
            cx,cy,cz = _short_pos(p)
            ux = max(0.0, min(1.0, u.x))
            uy = max(0.0, min(1.0, u.y))
            buf += struct.pack('<hhh', cx, cy, cz)
            buf += struct.pack('<BB', b[0], _weight_byte(w[0]))
            buf += struct.pack('<HH', int(ux*65535+0.5), int(uy*65535+0.5))

        # === GROUP 1: 16 bytes, no bones, short3 pos + 6B unknown + half2 uv ===
        elif fvf in (0xDB7DA014,0xDB7DA015):
            cx,cy,cz = _short_pos(p)
            buf += struct.pack('<hhh', cx, cy, cz)
            buf += struct.pack('<H',26470)
            buf += struct.pack('BBBB',_norm_byte(n.x),_norm_byte(n.y),_norm_byte(n.z),254)
            buf += struct.pack('<HH',h(u.x),h(u.y))
        elif fvf in (0xB6681034,):
            cx,cy,cz = _short_pos(p)
            buf += struct.pack('<hhh', cx, cy, cz)
            buf += b'\x00\x00\x00\x00\x00\x00'
            buf += struct.pack('<HH',h(u.x),h(u.y))

        # === GROUP 2: 16-18 bytes, no bones, short3 pos + ? + 1-2x half2 uv ===
        elif fvf in (0xC66FA03E,):
            cx,cy,cz = _short_pos(p)
            buf += struct.pack('<hhh', cx, cy, cz)
            buf += struct.pack('<I',0)
            buf += struct.pack('<HH',h(u.x),h(u.y))
            buf += struct.pack('<HH',h(u.x),h(u.y))

        # === GROUP 3: 20 bytes, 1 bone, short3 pos + normal+tangent + half2 uv ===
        elif fvf in (0xA8FAB018,0xA8FAB019,0x0CB6800E,0x0CB68015,0x0CB68016):
            cx,cy,cz = _short_pos(p)
            buf += struct.pack('<hhh', cx, cy, cz)
            buf += struct.pack('<BB', b[0], _weight_byte(w[0]))
            buf += struct.pack('BBBB',_norm_byte(n.x),_norm_byte(n.y),_norm_byte(n.z),127)
            buf += struct.pack('BBBB',_norm_byte(t.x),_norm_byte(t.y),_norm_byte(t.z),127)
            buf += struct.pack('<HH',h(u.x),h(u.y))

        # === GROUP 4: 20 bytes, float3 pos, normal, 1 UV ===
        elif fvf in (0xA7D7D036,):
            ux = max(0.0, min(1.0, u.x))
            uy = max(0.0, min(1.0, u.y))
            buf += struct.pack('<fff', fx, fy, fz)
            buf += struct.pack('BBBB',_norm_byte(n.x),_norm_byte(n.y),_norm_byte(n.z),0)
            buf += struct.pack('<HH', int(ux*65535+0.5), int(uy*65535+0.5))

        # === GROUP 5: 22 bytes, short3 pos, normal, ?, 2x half2 uv ===
        elif fvf in (0xAFA63031,):
            cx,cy,cz = _short_pos(p)
            buf += struct.pack('<hhh', cx, cy, cz)
            buf += struct.pack('BBBB',_norm_byte(n.x),_norm_byte(n.y),_norm_byte(n.z),0)
            buf += struct.pack('<I',0)
            buf += struct.pack('<HH',h(u.x),h(u.y))
            buf += struct.pack('<HH',h(u.x),h(u.y))

        # === GROUP 6: 24 bytes, 2 bones half-float, short3 pos, normal+tangent, half2 uv ===
        elif fvf in (0xC31F201C,0xC31F201D):
            cx,cy,cz = _short_pos(p)
            buf += struct.pack('<hhh', cx, cy, cz)
            buf += struct.pack('<h', _weight_short(w[0]))
            buf += struct.pack('BBBB',_norm_byte(n.x),_norm_byte(n.y),_norm_byte(n.z),127)
            buf += struct.pack('BBBB',_norm_byte(t.x),_norm_byte(t.y),_norm_byte(t.z),127)
            buf += struct.pack('<HH',h(u.x),h(u.y))
            buf += struct.pack('<HH',h(float(b[0])),h(float(b[1]) if len(b)>1 else float(b[0])))

        # === GROUP 7: 24 bytes, 1 bone byte, short3 pos, normal+tangent, half2 uv, color ===
        elif fvf in (0xCBF6C01A,):
            cx,cy,cz = _short_pos(p)
            buf += struct.pack('<hhh', cx, cy, cz)
            buf += struct.pack('<BB', _weight_byte(w[0]), b[0])
            buf += struct.pack('BBBB',_norm_byte(n.x),_norm_byte(n.y),_norm_byte(n.z),127)
            buf += struct.pack('BBBB',_norm_byte(t.x),_norm_byte(t.y),_norm_byte(t.z),127)
            buf += struct.pack('<HH',h(u.x),h(u.y))
            buf += struct.pack('<BBBB',255,255,255,255)

        # === GROUP 8: 24 bytes, float3 pos, normal, 1 UV + optional 2nd UV/color ===
        elif fvf in (0x207D6037,):
            buf += struct.pack('<fff', fx, fy, fz)
            buf += struct.pack('BBBB',_norm_byte(n.x),_norm_byte(n.y),_norm_byte(n.z),0)
            buf += struct.pack('<HH',h(u.x),h(u.y))
            buf += struct.pack('<BBBB',255,255,255,255)
        elif fvf in (0xD1A47038, 0xC66FA03A):
            buf += struct.pack('<fff', fx, fy, fz)
            buf += struct.pack('BBBB',_norm_byte(n.x),_norm_byte(n.y),_norm_byte(n.z),0)
            buf += struct.pack('<HH',h(u.x),h(u.y))
            buf += struct.pack('<HH',h(u.x),h(u.y))
        elif fvf in (0xD8297028,):
            buf += struct.pack('<fff', fx, fy, fz)
            buf += struct.pack('BBBB',_norm_byte(n.x),_norm_byte(n.y),_norm_byte(n.z),0)
            buf += struct.pack('<BBBB',255,255,255,255)
            buf += struct.pack('<HH',h(u.x),h(u.y))

        # === GROUP 9: 26 bytes, short3 pos, normal, ?, 2x half2 uv, color ===
        elif fvf in (0x9399C037,):
            cx,cy,cz = _short_pos(p)
            buf += struct.pack('<hhh', cx, cy, cz)
            buf += struct.pack('BBBB',_norm_byte(n.x),_norm_byte(n.y),_norm_byte(n.z),0)
            buf += struct.pack('<I',0)
            buf += struct.pack('<HH',h(u.x),h(u.y))
            buf += struct.pack('<HH',h(u.x),h(u.y))
            buf += struct.pack('<BBBB',255,255,255,255)

        # === GROUP 10: 28 bytes, float3 pos, normal+tangent, 2x half2 uv ===
        elif fvf in (0x5E7F202C, 0x49B4F029):
            buf += struct.pack('<fff', fx, fy, fz)
            buf += struct.pack('BBBB',_norm_byte(n.x),_norm_byte(n.y),_norm_byte(n.z),0)
            buf += struct.pack('BBBB',_norm_byte(t.x),_norm_byte(t.y),_norm_byte(t.z),0)
            buf += struct.pack('<HH',h(u.x),h(u.y))
            buf += struct.pack('<HH',h(u.x),h(u.y))

        # === GROUP 11: 28 bytes, 4 bones byte, short3 pos, normal+tangent, half2 uv + w2/w3 ===
        elif fvf in (0x14D40019,0x14D40020,0x14D40021,0x14D40022):
            cx,cy,cz = _short_pos(p)
            _b4 = _pad4(b); _w2 = _pad2w(w)
            buf += struct.pack('<hhh', cx, cy, cz)
            buf += struct.pack('<h', _weight_short(_w2[0]))
            buf += struct.pack('BBBB',_norm_byte(n.x),_norm_byte(n.y),_norm_byte(n.z),127)
            buf += struct.pack('BBBB',_norm_byte(t.x),_norm_byte(t.y),_norm_byte(t.z),127)
            buf += struct.pack('BBBB', _b4[0], _b4[1], _b4[2], _b4[3])
            buf += struct.pack('<HH',h(u.x),h(u.y))
            buf += struct.pack('<HH',h(float(_w2[1])),h(0.0))

        # === GROUP 12: 28 bytes, 2 bones half-float, short3 pos, normal+tangent, half2 uv, color ===
        elif fvf in (0xA013501E,):
            cx,cy,cz = _short_pos(p)
            buf += struct.pack('<hhh', cx, cy, cz)
            buf += struct.pack('<h', _weight_short(w[0]))
            buf += struct.pack('BBBB',_norm_byte(n.x),_norm_byte(n.y),_norm_byte(n.z),127)
            buf += struct.pack('BBBB',_norm_byte(t.x),_norm_byte(t.y),_norm_byte(t.z),127)
            buf += struct.pack('<HH',h(u.x),h(u.y))
            buf += struct.pack('<HH',h(float(b[0])),h(float(b[1]) if len(b)>1 else float(b[0])))
            buf += struct.pack('<BBBB',255,255,255,255)

        # === GROUP 13: 28 bytes, short3 pos + 22B unknown ===
        elif fvf in (0x2BE814D4,0x7CD414D4,0x0D9E801D):
            cx,cy,cz = _short_pos(p)
            buf += struct.pack('<hhh', cx, cy, cz)
            buf += b'\x00' * 22

        # === GROUP 14: 28 bytes, short3 pos + 2B + N+T+binormal + 2x half2 uv ===
        elif fvf in (0xA320C016,0xA320C017):
            cx,cy,cz = _short_pos(p)
            buf += struct.pack('<hhh', cx, cy, cz)
            buf += struct.pack('<H',0)
            buf += struct.pack('BBBB',_norm_byte(n.x),_norm_byte(n.y),_norm_byte(n.z),127)
            buf += struct.pack('BBBB',_norm_byte(t.x),_norm_byte(t.y),_norm_byte(t.z),127)
            _bn = t.cross(n); _bn.normalize()
            buf += struct.pack('BBBB',_norm_byte(_bn.x),_norm_byte(_bn.y),_norm_byte(_bn.z),127)
            buf += struct.pack('<HH',h(u.x),h(u.y))
            buf += struct.pack('<HH',h(u.x),h(u.y))

        # === GROUP 15: 32 bytes, 1 bone byte, short3 pos, normal+tangent, 2x half2 uv ===
        elif fvf in (0xD877801B,):
            cx,cy,cz = _short_pos(p)
            buf += struct.pack('<hhh', cx, cy, cz)
            buf += struct.pack('<BB', _weight_byte(w[0]), b[0])
            buf += struct.pack('BBBB',_norm_byte(n.x),_norm_byte(n.y),_norm_byte(n.z),127)
            buf += struct.pack('BBBB',_norm_byte(t.x),_norm_byte(t.y),_norm_byte(t.z),127)
            buf += struct.pack('<HH',h(u.x),h(u.y))
            buf += b'\x00\x00\x00\x00'
            buf += struct.pack('<HH',h(u.x),h(u.y))
            buf += b'\x00\x00\x00\x00'

        # === GROUP 16: 32 bytes, 4 bones byte, short3 pos, normal+tangent, 2x half2 uv ===
        elif fvf in (0xDA55A021,):
            cx,cy,cz = _short_pos(p)
            _b4 = _pad4(b); _w4 = _pad4w(w)
            buf += struct.pack('<hhh', cx, cy, cz)
            buf += struct.pack('<H',0)
            buf += struct.pack('BBBB',_norm_byte(n.x),_norm_byte(n.y),_norm_byte(n.z),127)
            buf += struct.pack('BBBB',_norm_byte(t.x),_norm_byte(t.y),_norm_byte(t.z),127)
            buf += struct.pack('BBBB', _b4[0], _b4[1], _b4[2], _b4[3])
            buf += struct.pack('<HH',h(u.x),h(u.y))
            buf += struct.pack('BBBB', _weight_byte(_w4[0]), _weight_byte(_w4[1]),
                                _weight_byte(_w4[2]), _weight_byte(_w4[3]))
            buf += struct.pack('<HH',h(u.x),h(u.y))

        # === GROUP 17: 32 bytes, float3 pos, normal+tangent, 2x half2 uv, color ===
        elif fvf in (0x747D1031,0x9399C033,0xB86DE02A,0x12553032,0x926FD02E):
            buf += struct.pack('<fff', fx, fy, fz)
            buf += struct.pack('BBBB',_norm_byte(n.x),_norm_byte(n.y),_norm_byte(n.z),0)
            buf += struct.pack('BBBB',_norm_byte(t.x),_norm_byte(t.y),_norm_byte(t.z),0)
            buf += struct.pack('<HH',h(u.x),h(u.y))
            buf += struct.pack('<HH',h(u.x),h(u.y))
            buf += struct.pack('<BBBB',255,255,255,255)

        # === GROUP 18: 32 bytes, short3 pos + 26B unknown ===
        elif fvf in (0xA14E003C,):
            cx,cy,cz = _short_pos(p)
            buf += struct.pack('<hhh', cx, cy, cz)
            buf += b'\x00' * 26

        # === GROUP 19: 36 bytes, 2 bones half-float, short3 pos, normal+tangent, 2x half2 uv ===
        elif fvf in (0xB3921020,):
            cx,cy,cz = _short_pos(p)
            buf += struct.pack('<hhh', cx, cy, cz)
            buf += struct.pack('<h', _weight_short(w[0]))
            buf += struct.pack('BBBB',_norm_byte(n.x),_norm_byte(n.y),_norm_byte(n.z),127)
            buf += struct.pack('<I',0)
            buf += struct.pack('<HH',h(float(b[0])),h(float(b[1]) if len(b)>1 else float(b[0])))
            buf += struct.pack('<HH',h(u.x),h(u.y))
            buf += struct.pack('<HH',h(u.x),h(u.y))
            buf += b'\x00' * 8

        # === GROUP 20: 36 bytes, 8 bones→4, short3 pos, normal+tangent, half2 uv ===
        elif fvf in (0xBB424024,0xBB424025):
            cx,cy,cz = _short_pos(p)
            _b8 = [b[i] if i<len(b) else b[0] for i in range(8)]
            _w8 = [w[i] if i<len(w) else 0.0 for i in range(8)]
            buf += struct.pack('<hhh', cx, cy, cz)
            buf += struct.pack('<h', _weight_short(_w8[0]))
            buf += struct.pack('BBBB',_norm_byte(n.x),_norm_byte(n.y),_norm_byte(n.z),127)
            buf += struct.pack('BBBB',_weight_byte(_w8[1]),_weight_byte(_w8[2]),_weight_byte(_w8[3]),_weight_byte(_w8[4]))
            buf += struct.pack('BBBBBBBB', _b8[0],_b8[1],_b8[2],_b8[3],_b8[4],_b8[5],_b8[6],_b8[7])
            buf += struct.pack('<HH',h(u.x),h(u.y))
            buf += struct.pack('<HH',h(float(_w8[5])),h(float(_w8[6])))
            buf += struct.pack('BBBB',_norm_byte(t.x),_norm_byte(t.y),_norm_byte(t.z),127)

        # === GROUP 21: 36 bytes, float3 pos, 2x half2 uv, normal, 2x uv ===
        elif fvf in (0x63B6C02F,):
            buf += struct.pack('<fff', fx, fy, fz)
            buf += struct.pack('<HH',h(u.x),h(u.y))
            buf += struct.pack('BBBB',_norm_byte(n.x),_norm_byte(n.y),_norm_byte(n.z),0)
            buf += struct.pack('<HH',h(u.x),h(u.y))
            buf += b'\x00' * 12

        # === GROUP 22: 36 bytes, short3 pos + unknown ===
        elif fvf in (0xB392101F,):
            cx,cy,cz = _short_pos(p)
            buf += struct.pack('<hhh', cx, cy, cz)
            buf += struct.pack('<H',0)
            buf += struct.pack('BBBB',_norm_byte(n.x),_norm_byte(n.y),_norm_byte(n.z),127)
            buf += struct.pack('BBBB',_norm_byte(t.x),_norm_byte(t.y),_norm_byte(t.z),127)
            buf += struct.pack('<HH',h(u.x),h(u.y))
            buf += struct.pack('<HH',h(u.x),h(u.y))
            buf += b'\x00' * 12

        # === GROUP 23: 40 bytes, 4 bones, short3 pos, normal+tangent, 2x half2 uv + w2/w3 ===
        elif fvf in (0x64593025, 0x64593023):
            cx,cy,cz = _short_pos(p)
            _b4 = _pad4(b); _w4 = _pad4w(w)
            buf += struct.pack('<hhh', cx, cy, cz)
            buf += struct.pack('<h', _weight_short(_w4[0]))
            buf += struct.pack('BBBB',_norm_byte(n.x),_norm_byte(n.y),_norm_byte(n.z),127)
            buf += struct.pack('BBBB',_norm_byte(t.x),_norm_byte(t.y),_norm_byte(t.z),127)
            buf += struct.pack('BBBB', _b4[0], _b4[1], _b4[2], _b4[3])
            buf += struct.pack('<HH',h(u.x),h(u.y))
            buf += struct.pack('<HH',h(float(_w4[1])),h(float(_w4[2])))
            buf += b'\x00\x00\x00\x00'
            buf += struct.pack('<HH',h(u.x),h(u.y))
            buf += b'\x00\x00\x00\x00'

        # === GROUP 24: 40 bytes, short3 pos + 14B + half2 uv + 16B ===
        elif fvf in (0x75C3E025, 0xD84E3026):
            cx,cy,cz = _short_pos(p)
            buf += struct.pack('<hhh', cx, cy, cz)
            buf += b'\x00' * 14
            buf += struct.pack('<HH',h(u.x),h(u.y))
            buf += b'\x00' * 16

        # === GROUP 25: 48 bytes, 8 bones→4, short3 pos, normal+tangent, 2x uv ===
        elif fvf in (0xCBCF7027,):
            cx,cy,cz = _short_pos(p)
            _b8 = [b[i] if i<len(b) else b[0] for i in range(8)]
            _w8 = [w[i] if i<len(w) else 0.0 for i in range(8)]
            buf += struct.pack('<hhh', cx, cy, cz)
            buf += struct.pack('<h', _weight_short(_w8[0]))
            buf += struct.pack('BBBB',_norm_byte(n.x),_norm_byte(n.y),_norm_byte(n.z),127)
            buf += struct.pack('BBBB',_weight_byte(_w8[1]),_weight_byte(_w8[2]),_weight_byte(_w8[3]),_weight_byte(_w8[4]))
            buf += struct.pack('BBBBBBBB', _b8[0],_b8[1],_b8[2],_b8[3],_b8[4],_b8[5],_b8[6],_b8[7])
            buf += struct.pack('<HH',h(u.x),h(u.y))
            buf += struct.pack('<HH',h(float(_w8[5])),h(float(_w8[6])))
            buf += struct.pack('BBBB',_norm_byte(t.x),_norm_byte(t.y),_norm_byte(t.z),127)
            buf += b'\x00\x00\x00\x00'
            buf += struct.pack('<HH',h(u.x),h(u.y))
            buf += b'\x00\x00\x00\x00'

        # === GROUP 26: 68 bytes, 4 bones, short3 pos, normal+tangent(signed byte), half2 uv ===
        elif fvf in (0x2F55C03D,):
            cx,cy,cz = _short_pos(p)
            _b4 = _pad4(b); _w4 = _pad4w(w)
            buf += struct.pack('<hhh', cx, cy, cz)
            buf += struct.pack('<h', _weight_short(_w4[0]))
            buf += struct.pack('BBBB',_norm_byte(n.x),_norm_byte(n.y),_norm_byte(n.z),0)
            buf += struct.pack('BBBB',_norm_byte(t.x),_norm_byte(t.y),_norm_byte(t.z),0)
            buf += struct.pack('BBBB', _b4[0], _b4[1], _b4[2], _b4[3])
            buf += struct.pack('<HH',h(u.x),h(u.y))
            buf += struct.pack('<HH',h(float(_w4[1])),h(float(_w4[2])))
            buf += b'\x00' * 40

        # === GROUP 27: 24 bytes, short3 pos + 10B + 2x half2 uv ===
        elif fvf in (0x667B1019,):
            cx,cy,cz = _short_pos(p)
            buf += struct.pack('<hhh', cx, cy, cz)
            buf += b'\x00' * 10
            buf += struct.pack('<HH',h(u.x),h(u.y))
            buf += struct.pack('<HH',h(u.x),h(u.y))

        else:
            buf += b'\x00' * stride

        pad = stride - (len(buf) - start)
        if pad > 0: buf += b'\x00' * pad
    return bytes(buf)

def _detect_mod_format(filepath):
    try:
        with open(filepath, 'rb') as f:
            magic = f.read(4)
            if magic != b'MOD\x00': return None
            ver = struct.unpack('<H', f.read(2))[0]
            if ver == 0x0101: return 'mhgu'
            if ver in (0xe5, 0xe6): return 'mobile'
            return None
    except: return None


def export_mod_file(filepath, game_fix="mhgu", template_path=None):
    from .mh_import import _last_import_path
    sv = bpy.context.scene.get('MT_LastImportPath', None)
    cand = [p for p in [template_path, _last_import_path, sv] if p and os.path.exists(p)]
    src = cand[0] if cand else (filepath if os.path.exists(filepath) else None)
    if not src: print("ERROR: No template"); return False

    # Auto-detect format from source template
    fmt = _detect_mod_format(src)
    if fmt == 'mobile':
        from .mh_mobile import export_mobile_mod
        return export_mobile_mod(filepath, context=bpy.context, src=src)

    # MHGU format (0x0101)
    with open(src, 'rb') as f: data = bytearray(f.read())
    hdr = MODHeader(); hdr.marshall(BytesIO(data[6:6+58]))
    
    headers = []
    for i in range(hdr.meshCount):
        off = hdr.ptr_Mesh + i*48
        mh = MeshHeaderStruct(); mh.marshall(BytesIO(data[off:off+48]))
        headers.append(mh)

    sel = [o for o in bpy.context.selected_objects if o.type == 'MESH']
    def sn(n):
        p = n.split('_')
        if len(p)>=2:
            try: return int(p[1])-1
            except: pass
        return -1
    sm = {sn(o.name): o for o in sel if sn(o.name)>=0 and len(o.data.vertices)>0}

    new_vert = bytearray()
    new_face = bytearray()
    rb = 0; rf = 0
    new_headers_list = []
    for i in sorted(sm.keys()):
        obj = sm[i]; md = obj.data; vc = len(md.vertices)
        vs = headers[i].vertStride; fvf = headers[i].fvfInfo

        # stride对齐：保证当前mesh从 vs 整数倍偏移开始
        pad = (vs - (rb % vs)) % vs
        if pad > 0:
            new_vert += b'\x00' * pad
            rb += pad
        vs_start = rb // vs

        # 使用原版顶点数据(勾选后或顶点数没变)
        _use_orig = False
        try: _use_orig = bpy.context.scene.MT_Framework_Props.use_orig_vert
        except: pass
        _known_fvfs = {0x9399C037,0xAFA63031,0xC66FA03E,0xB3921020,0x64593025,
                       0xB0983013,0xB0983014,0xDB7DA014,0xDB7DA015,0xB6681034,
                       0x0CB6800E,0x0CB68015,0x0CB68016,0xA8FAB018,0xA8FAB019,
                       0xA7D7D036,0xC31F201C,0xC31F201D,0xCBF6C01A,0x207D6037,
                       0xD1A47038,0xD8297028,0xC66FA03A,0x667B1019,
                       0x14D40019,0x14D40020,0x14D40021,0x14D40022,
                       0x5E7F202C,0x2BE814D4,0x7CD414D4,0xA320C016,0xA320C017,
                       0x49B4F029,0x0D9E801D,0xA013501E,0xD877801B,
                       0x747D1031,0x9399C033,0xB86DE02A,0x12553032,0x926FD02E,
                       0xA14E003C,0xDA55A021,0xB392101F,0xBB424024,0xBB424025,
                       0x63B6C02F,0x64593023,0x75C3E025,0xD84E3026,0xCBCF7027,
                       0x2F55C03D}
        if _use_orig or (i < len(headers) and vc == headers[i].vertCount) or fvf not in _known_fvfs:
            if fvf not in _known_fvfs and not (_use_orig or vc == headers[i].vertCount):
                print(f"WARNING: Mesh {i} FVF 0x{fvf:08x} 不支持重新编码，使用原始顶点")
            src_off = hdr.ptr_vertex + headers[i].vertStart * vs + headers[i].vertBase
            vert_data = bytes(data[src_off:src_off + headers[i].vertCount * vs])
            new_vert += vert_data
            rb += len(vert_data)
        else:
            # 顶点数变了且 FVF 支持：完整重新编码
            na = [Vector((v.normal.x, v.normal.z, -v.normal.y)) for v in md.vertices]
            ul = md.uv_layers.active.data if md.uv_layers else None
            vum = {}
            if ul and md.loops:
                for loop in md.loops:
                    vum.setdefault(loop.vertex_index, Vector((ul[loop.index].uv.x, 1.0-ul[loop.index].uv.y)))
            bm = _build_bone_map(obj)
            def gp(i): v = md.vertices[i].co; return Vector((v.x, v.z, -v.y))
            _uv_max = 0
            for _v in md.vertices:
                if _v.index in vum:
                    _uv_max = max(_uv_max, abs(vum[_v.index].x), abs(vum[_v.index].y))
            _needs_div2 = _uv_max > 1.5
            def gu(i):
                uv = vum.get(i, Vector((0.5,0.5)))
                _mul = 0.5 if _needs_div2 else 1.0
                return Vector((uv.x*_mul, uv.y*_mul))
            def gn(i): return na[i] if i<len(na) else Vector((0,0,0))
            def gt(i):
                n=gn(i)
                for ax in [Vector((1,0,0)), Vector((0,1,0)), Vector((0,0,1))]:
                    t = ax.cross(n)
                    if t.length > 0.001: t.normalize(); return t
                return Vector((1,0,0))
            def gsk(i):
                b,w = get_skin_weights(obj,i); b = [bm.get(x,x) for x in b]
                b=b[:2]; w=w[:2]
                if not b or sum(w)==0: b=[0,0]; w=[1.0,0.0]
                else: wt=sum(w); w=[x/wt for x in w]
                if len(b)<2: b.append(b[0])
                if len(w)<2: w.append(0.0)
                return (b,w)
            vert_data = _write_vbuf(fvf, vc, gp, gu, gn, gt, gsk, vs)
            new_vert += vert_data
            rb += len(vert_data)

        fc = 0
        for poly in md.polygons:
            for j in range(len(poly.vertices)-2):
                v0 = poly.vertices[0]+vs_start; v1 = poly.vertices[j+1]+vs_start; v2 = poly.vertices[j+2]+vs_start
                if fc > 0: new_face += struct.pack('<H',0xFFFF); fc += 1
                new_face += struct.pack('<HHH',v1,v0,v2); fc += 3

        mh = MeshHeaderStruct()
        for attr in ['meshtype','unk01','MatId','lodLevel','unk04','vertFlag',
                     'vertStride','unk05','fvfInfo','bonemapindex','weightmaps',
                     'unk07','unk08','unk09']:
            setattr(mh, attr, getattr(headers[i], attr))
        mh.vertCount=vc; mh.faceCount=fc
        mh.vertStart=vs_start; mh.vertBase=0
        mh.faceStart=rf; mh.faceBase=0
        mh.min_index=vs_start; mh.max_index=vs_start+vc-1 if vc>0 else 0
        new_headers_list.append(mh); rf+=fc

    # Replace vertex data
    if len(new_vert) <= hdr.vertexBufferSize:
        data[hdr.ptr_vertex:hdr.ptr_vertex+len(new_vert)] = new_vert
    else:
        tail = data[hdr.ptr_vertex+hdr.vertexBufferSize:]
        data[hdr.ptr_vertex:] = bytes(new_vert) + tail
    struct.pack_into('<I', data, 24, len(new_vert))

    # Append face data
    npt = len(data); ntc = len(new_face)//2
    data += bytes(new_face)
    while len(data)%4!=0: data += b'\x00'
    struct.pack_into('<I', data, 16, ntc)
    struct.pack_into('<I', data, 56, npt)
    struct.pack_into('<I', data, 60, len(data))

    # Overwrite mesh headers
    hdr_data = bytearray()
    total_vc = 0
    for mh in new_headers_list:
        hdr_data += mh.serialize()
        total_vc += mh.vertCount
    if hdr.ptr_Mesh > 0:
        data[hdr.ptr_Mesh:hdr.ptr_Mesh+len(hdr_data)] = bytes(hdr_data)
    struct.pack_into('<H', data, 8, len(new_headers_list))
    struct.pack_into('<I', data, 12, total_vc)

    with open(filepath, 'wb') as f: f.write(data)
    print(f"Export complete: {filepath}")
    return True
