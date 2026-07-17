# -*- coding: utf-8 -*-
"""
MT Framework MHGU .mod file model
Preserves original file layout, only replaces vertex/face data
"""
from collections import OrderedDict
from .Cstruct import PyCStruct
import struct
import io


class MODHeader(PyCStruct):
    """MOD file header — 58 bytes"""
    fields = OrderedDict([
        ("boneCount", "ushort"),
        ("meshCount", "ushort"),
        ("matCount", "ushort"),
        ("vertCount", "ulong"),
        ("triangleCount", "ulong"),
        ("vertexIds", "ulong"),
        ("vertexBufferSize", "ulong"),
        ("padding", "ulong"),
        ("boneMapCount", "ulong"),
        ("ptr_Bone", "ulong"),
        ("ptr_BoneMap", "ulong"),
        ("ptr_MatID", "ulong"),
        ("ptr_Mesh", "ulong"),
        ("ptr_vertex", "ulong"),
        ("ptr_triangle", "ulong"),
        ("endSize", "ulong"),
    ])


class MODBoneInfo(PyCStruct):
    """Bone info — 24 bytes"""
    fields = OrderedDict([
        ("ID", "ubyte"),
        ("Parent", "ubyte"),
        ("Child", "ubyte"),
        ("uk1", "ubyte"),
        ("TransX", "float"),
        ("TransY", "float"),
        ("TransZ", "float"),
        ("uk2", "float"),
        ("uk3", "float"),
    ])


class MeshHeaderStruct(PyCStruct):
    """Mesh header — 48 bytes"""
    fields = OrderedDict([
        ("meshtype", "ushort"),
        ("vertCount", "ushort"),
        ("unk01", "ubyte"),
        ("MatId", "ushort"),
        ("lodLevel", "ubyte"),
        ("unk04", "ubyte"),
        ("vertFlag", "ubyte"),
        ("vertStride", "ubyte"),
        ("unk05", "ubyte"),
        ("vertStart", "ulong"),
        ("vertBase", "ulong"),
        ("fvfInfo", "ulong"),
        ("faceStart", "ulong"),
        ("faceCount", "ulong"),
        ("faceBase", "ulong"),
        ("bonemapindex", "ubyte"),
        ("weightmaps", "ubyte"),
        ("unk07", "ubyte"),
        ("unk08", "ubyte"),
        ("min_index", "ushort"),
        ("max_index", "ushort"),
        ("unk09", "ulong"),
    ])


class MODFile:
    """
    Reads .mod file into sections, writes back preserving original structure.
    Only vertex and face data sections can be replaced.
    
    Section layout: header + bounding + lod + [preBone] + bones + bonemap +
                    matIDs + meshHeaders + [postMesh] + vertices + faces + [trailing]
    """
    def __init__(self):
        self.version = 0x00D2
        self.header = MODHeader()
        self.boundingSphere = [0.0] * 4
        self.boundingBoxMin = [0.0] * 4
        self.boundingBoxMax = [0.0] * 4
        self.lodzero = 0
        self.lodone = 0
        self.ldc = 0
        self.pad = 0
        self.entrycount = 0
        self.preBoneData = b''
        self.boneData = b''
        self.boneMapData = b''
        self.matIdData = b''
        self.meshHeaders = []
        self.postMeshData = b''
        self.vertexData = b''
        self.faceData = b''
        self.trailingData = b''
        # Full file content buffer for sections we don't parse individually
        self._fullBuf = None

    def read(self, f):
        data = f.read()
        self._fullBuf = data
        buf = io.BytesIO(data) if not hasattr(data, 'read') else data
        return self._parse(data if not hasattr(data, 'read') else data.getvalue())

    def _parse(self, data):
        pos = 0
        magic = data[0:4]
        self.version = struct.unpack('<H', data[4:6])[0] if len(data) >= 6 else 0
        pos = 6
        self.header = MODHeader()
        self.header.marshall(io.BytesIO(data[pos:pos+58]))
        pos += 58
        self.boundingSphere = [struct.unpack('<f', data[pos+i*4:pos+i*4+4])[0] for i in range(4)]
        pos += 16
        self.boundingBoxMin = [struct.unpack('<f', data[pos+i*4:pos+i*4+4])[0] for i in range(4)]
        pos += 16
        self.boundingBoxMax = [struct.unpack('<f', data[pos+i*4:pos+i*4+4])[0] for i in range(4)]
        pos += 16
        self.lodzero = struct.unpack('<I', data[pos:pos+4])[0]
        self.lodone = struct.unpack('<I', data[pos+4:pos+8])[0]
        self.ldc = struct.unpack('<I', data[pos+8:pos+12])[0]
        self.pad = struct.unpack('<I', data[pos+12:pos+16])[0]
        self.entrycount = struct.unpack('<I', data[pos+16:pos+20])[0]
        pos += 20

        h = self.header

        # Pre-bone data: everything from pos to ptr_Bone
        if h.ptr_Bone > 0 and h.ptr_Bone > pos:
            self.preBoneData = data[pos:h.ptr_Bone]
        elif h.ptr_Bone == 0 and len(data) > pos:
            self.preBoneData = data[pos:]

        # Bone section: from ptr_Bone to ptr_BoneMap
        if h.ptr_Bone > 0 and h.ptr_BoneMap > h.ptr_Bone:
            self.boneData = data[h.ptr_Bone:h.ptr_BoneMap]
        elif h.ptr_Bone > 0:
            self.boneData = data[h.ptr_Bone:]

        # Bone map: from ptr_BoneMap to ptr_MatID
        if h.ptr_BoneMap > 0 and h.ptr_MatID > h.ptr_BoneMap:
            self.boneMapData = data[h.ptr_BoneMap:h.ptr_MatID]
        elif h.ptr_BoneMap > 0:
            self.boneMapData = data[h.ptr_BoneMap:]

        # Material IDs: from ptr_MatID to ptr_Mesh
        if h.ptr_MatID > 0 and h.ptr_Mesh > h.ptr_MatID:
            self.matIdData = data[h.ptr_MatID:h.ptr_Mesh]
        elif h.ptr_MatID > 0:
            self.matIdData = data[h.ptr_MatID:]

        # Mesh headers: read headers + store raw remaining to ptr_vertex
        if h.ptr_Mesh > 0 and h.meshCount > 0:
            meshHeaderEnd = h.ptr_Mesh + h.meshCount * 48
            buf = io.BytesIO(data[h.ptr_Mesh:meshHeaderEnd])
            self.meshHeaders = [MeshHeaderStruct(buf) for _ in range(h.meshCount)]
            # Post-mesh data (between mesh headers and vertex data)
            if h.ptr_vertex > meshHeaderEnd:
                self.postMeshData = data[meshHeaderEnd:h.ptr_vertex]

        # Vertex data: from ptr_vertex with vertexBufferSize
        if h.ptr_vertex > 0 and h.vertexBufferSize > 0:
            self.vertexData = data[h.ptr_vertex:h.ptr_vertex + h.vertexBufferSize]

        # Face data: from ptr_triangle with triangleCount*2
        if h.ptr_triangle > 0 and h.triangleCount > 0:
            self.faceData = data[h.ptr_triangle:h.ptr_triangle + h.triangleCount * 2]

        # Trailing data: after faces to endSize
        faceEnd = h.ptr_triangle + h.triangleCount * 2 if h.ptr_triangle > 0 else 0
        endStart = max(faceEnd, 0)
        if h.endSize > endStart:
            self.trailingData = data[endStart:h.endSize]

        return self

    def write(self, f):
        """Write preserving original section order."""
        h = self.header
        sections = bytearray()

        # Header section (will be patched at end)
        sections += b'MOD\x00'
        sections += struct.pack('<H', self.version)
        sections += h.serialize()
        sections += b''.join(struct.pack('<f', v) for v in self.boundingSphere)
        sections += b''.join(struct.pack('<f', v) for v in self.boundingBoxMin)
        sections += b''.join(struct.pack('<f', v) for v in self.boundingBoxMax)
        sections += struct.pack('<IIIII', self.lodzero, self.lodone, self.ldc, self.pad, self.entrycount)

        # Pre-bone data
        if self.preBoneData:
            h.ptr_Bone = len(sections) + len(self.preBoneData)
        else:
            h.ptr_Bone = 0 if not self.boneData else len(sections)
        sections += self.preBoneData

        # Bone section
        boneStart = len(sections)
        if self.boneData:
            h.ptr_Bone = boneStart
            sections += self.boneData
        else:
            h.ptr_Bone = 0

        # Bone map
        bmStart = len(sections)
        if self.boneMapData:
            h.ptr_BoneMap = bmStart
            sections += self.boneMapData
        else:
            h.ptr_BoneMap = 0

        # Material IDs
        matStart = len(sections)
        if self.matIdData:
            h.ptr_MatID = matStart
            sections += self.matIdData
        else:
            h.ptr_MatID = 0

        # Mesh headers
        meshStart = len(sections)
        if self.meshHeaders:
            h.ptr_Mesh = meshStart
            for mh in self.meshHeaders:
                sections += mh.serialize()
            sections += self.postMeshData
        else:
            h.ptr_Mesh = 0

        # Vertex data
        h.ptr_vertex = len(sections)
        h.vertexBufferSize = len(self.vertexData)
        sections += self.vertexData

        # Face data
        h.ptr_triangle = len(sections)
        h.triangleCount = len(self.faceData) // 2
        sections += self.faceData

        # Trailing
        if self.trailingData:
            sections += self.trailingData

        # endSize 指向面数据结束位置（不含尾部填充）
        h.endSize = len(sections)

        # 4字节对齐填充
        while len(sections) % 4 != 0:
            sections += b'\x00'
        h.vertCount = sum(mh.vertCount for mh in self.meshHeaders) if self.meshHeaders else 0

        # Write header at position 6
        headerBytes = h.serialize()
        sections[6:6+len(headerBytes)] = headerBytes

        f.write(bytes(sections))

    def calc_vertex_size(self):
        return sum(mh.vertCount * mh.vertStride for mh in self.meshHeaders) if self.meshHeaders else 0

    def recalc_mesh_offsets(self):
        """Recalculate mesh header offset fields after replacing vertex/face data."""
        vert_offset = 0
        base_offset = 0
        face_offset = 0
        for mh in self.meshHeaders:
            mh.vertStart = vert_offset
            mh.vertBase = base_offset
            mh.faceStart = face_offset
            mh.faceBase = face_offset
            mh.min_index = vert_offset
            mh.max_index = vert_offset + mh.vertCount - 1 if mh.vertCount > 0 else 0
            vert_offset += mh.vertCount
            base_offset += mh.vertCount
            face_offset += mh.faceCount
