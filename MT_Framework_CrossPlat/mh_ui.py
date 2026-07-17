# -*- coding: utf-8 -*-
"""
MT Framework MHGU - Blender UI 面板
====================================
对应原始 3ds Max 脚本的 ReHDModTool rollout (lines 405-6025)

包含:
- 导入/导出操作符 (MOD, SBC, ADR, EMS)
- 网格过滤工具 (LOD, MatID, FVF 过滤)
- 网格重命名工具
- 游戏修复选项
"""

import bpy
import os
from bpy.props import (
    StringProperty, BoolProperty, IntProperty, FloatProperty,
    EnumProperty, CollectionProperty
)
from bpy.types import Operator, Panel, AddonPreferences


# ============================================================
# 全局状态变量 (对应原始脚本的全局变量)
# ============================================================
# 这些变量在 mh_common.py 中定义
# 我们在这里通过场景自定义属性来存储 UI 状态


def get_mod_ver():
    """获取 MOD 版本号"""
    from .mh_common import mod_ver
    return mod_ver


def update_mesh_filter(self, context):
    """
    更新网格过滤 (隐藏/显示)
    对应原始脚本 chkhl, chkh, ddMat, ddFVF, ddlod 的回调
    """
    scene = context.scene
    props = scene.MT_Framework_Props
    
    hidelod0 = props.hide_lod0
    hidedege = props.hide_degen
    
    # 遍历所有 Mesh_* 开头的对象
    for obj in bpy.data.objects:
        if obj.name.startswith("Mesh_") and obj.type == 'MESH':
            sName = obj.name.split("_")
            if len(sName) < 8:
                continue
            
            try:
                # 解析名称组件
                # Mesh_<index>_<FVF>_LODx<lod>_MatID:<mat>_Group:<grp>_DisplayMode:<mode>_Type:<type>
                mtype = int(sName[7].split(":")[1]) if ":" in sName[7] else 0
                mlod_str = sName[3].split("x")[1] if "x" in sName[3] else "0"
                mlod = mlod_str
                
                # 提取 MatID
                mmat_str = sName[4].split(":")[1] if ":" in sName[4] else "0"
                mmat = str(int(mmat_str) // 16)
                
                # 提取 FVF
                mfvf = sName[2]
                
                hide_obj = False
                
                # LOD 0 隐藏
                if hidelod0 and mlod == "0":
                    hide_obj = True
                
                # 退化线隐藏 (type == 4128)
                if hidedege and mtype == 4128:
                    hide_obj = True
                
                # LOD 过滤
                if props.filter_lod != "All":
                    if mlod != props.filter_lod:
                        hide_obj = True
                
                # MatID 过滤
                if props.filter_mat != "All":
                    if mmat != props.filter_mat:
                        hide_obj = True
                
                # FVF 过滤
                if props.filter_fvf != "All":
                    if mfvf != props.filter_fvf:
                        hide_obj = True
                
                obj.hide_set(hide_obj)
                obj.hide_viewport = hide_obj
                
            except (IndexError, ValueError):
                continue


def update_lod_dropdown(self, context):
    """更新 LOD 下拉列表"""
    update_mesh_filter(self, context)


def update_mat_dropdown(self, context):
    """更新 MatID 下拉列表"""
    update_mesh_filter(self, context)


def update_fvf_dropdown(self, context):
    """更新 FVF 下拉列表"""
    update_mesh_filter(self, context)


def refresh_filter_lists(self, context):
    """
    刷新过滤下拉列表 (从场景中所有 Mesh_* 对象收集)
    对应原始脚本中加载网格后更新下拉列表的逻辑
    """
    scene = context.scene
    props = scene.MT_Framework_Props
    
    lods = set()
    mats = set()
    fvfs = set()
    
    for obj in bpy.data.objects:
        if obj.name.startswith("Mesh_") and obj.type == 'MESH':
            sName = obj.name.split("_")
            if len(sName) < 8:
                continue
            try:
                # LOD
                mlod = sName[3].split("x")[1] if "x" in sName[3] else "0"
                lods.add(mlod)
                
                # MatID
                mmat = str(int(sName[4].split(":")[1]) // 16) if ":" in sName[4] else "0"
                mats.add(mmat)
                
                # FVF
                mfvf = sName[2]
                fvfs.add(mfvf)
            except (IndexError, ValueError):
                continue
    
    # 转换为排序列表
    lod_items = [("All", "All", "显示所有 LOD")]
    for lod in sorted(lods, key=lambda x: int(x) if x.isdigit() else 0):
        lod_items.append((lod, "LOD " + lod, "LOD 级别 " + lod))
    
    mat_items = [("All", "All", "显示所有材质")]
    for mat in sorted(mats, key=lambda x: int(x) if x.isdigit() else 0):
        mat_items.append((mat, "Mat " + mat, "材质 ID " + mat))
    
    fvf_items = [("All", "All", "显示所有 FVF")]
    for fvf in sorted(fvfs):
        fvf_items.append((fvf, fvf, "FVF 格式 " + fvf))
    
    # 更新 EnumProperty (通过注册时定义)
    # 由于 EnumProperty 在注册时固定，我们使用自定义方法更新
    props.lod_items_enum = lod_items
    props.mat_items_enum = mat_items
    props.fvf_items_enum = fvf_items


# ============================================================
# 场景属性组
# ============================================================

class MTFrameworkProperties(bpy.types.PropertyGroup):
    """MT Framework 工具的场景属性"""
    
    # 游戏修复选项
    game_fix: EnumProperty(
        name="游戏修复",
        description="选择游戏修复模式",
        items=[
            ('mhgu', 'MHGU (Switch)', 'Monster Hunter Generations Ultimate'),
            ('dmc4se', 'DMC4SE', 'Devil May Cry 4 Special Edition'),
            ('lp2', 'Lost Planet 2', 'Lost Planet 2'),
            ('dd', 'Dragon\'s Dogma', 'Dragon\'s Dogma'),
            ('re0', 'Re0 HD', 'Resident Evil 0 HD'),
            ('re2', 'Re2', 'Resident Evil 2'),
        ],
        default='mhgu',
    )
    
    # 过滤选项
    hide_lod0: BoolProperty(
        name="隐藏 LOD 0",
        description="隐藏 LOD 0 级别的网格",
        default=False,
        update=update_mesh_filter,
    )
    
    hide_degen: BoolProperty(
        name="隐藏退化线",
        description="隐藏退化线模型 (Type 4128)",
        default=False,
        update=update_mesh_filter,
    )
    
    # 过滤下拉列表 (使用字符串存储当前选择)
    filter_lod: EnumProperty(
        name="LOD 级别",
        description="按 LOD 级别过滤网格",
        items=[('All', 'All', '显示所有 LOD')],
        update=update_lod_dropdown,
    )
    
    filter_mat: EnumProperty(
        name="材质 ID",
        description="按材质 ID 过滤网格",
        items=[('All', 'All', '显示所有材质')],
        update=update_mat_dropdown,
    )
    
    filter_fvf: EnumProperty(
        name="顶点格式",
        description="按 FVF 顶点格式过滤网格",
        items=[('All', 'All', '显示所有 FVF')],
        update=update_fvf_dropdown,
    )
    
    # 重命名工具
    rename_mode: EnumProperty(
        name="替换模式",
        description="选择要替换的网格名称组件",
        items=[
            ('LOD', 'LOD', '替换 LOD 级别'),
            ('MAT', 'MAT', '替换材质 ID'),
            ('Group', 'Group', '替换组 ID'),
            ('Display', 'Display', '替换显示模式'),
        ],
        default='LOD',
    )
    
    rename_value: StringProperty(
        name="新值",
        description="输入新的值",
        default="0",
    )
    
    # UV 倍率
    uv_mul: FloatProperty(
        name="UV 倍率",
        description="UV 缩放倍数 (0.5=÷2, 1=不变, 2=×2)",
        default=0.5, min=0.1, max=4.0, step=10,
    )
    use_orig_vert: BoolProperty(
        name="使用原版顶点数据",
        description="测试用: 不改顶点数据, 只改面",
        default=False,
    )

# ============================================================
# 操作符 (Operators)
# ============================================================

class MT_OT_ImportMod(Operator):
    """导入 .mod 文件 (自动识别 MHGU / Mobile 格式)"""
    bl_idname = "mt_framework.import_mod"
    bl_label = "导入 MOD"
    bl_description = "导入 .mod (自动识别 MHGU/Mobile 格式)"
    
    filepath: StringProperty(subtype='FILE_PATH')
    
    def execute(self, context):
        if not self.filepath:
            return {'CANCELLED'}
        
        from .mh_export import _detect_mod_format
        fmt = _detect_mod_format(self.filepath)
        if fmt == 'mobile':
            from .mh_mobile import import_mobile_mod
            import_mobile_mod(self.filepath, context)
        else:
            from .mh_import import import_mod_file
            props = context.scene.MT_Framework_Props
            import_mod_file(self.filepath, props.game_fix)
            refresh_filter_lists(self, context)
        
        return {'FINISHED'}
    
    def invoke(self, context, event):
        context.window_manager.fileselect_add(self)
        return {'RUNNING_MODAL'}


class MT_OT_ExportMod(Operator):
    """导出 .mod 文件 (从模板自动识别 MHGU / Mobile 格式)"""
    bl_idname = "mt_framework.export_mod"
    bl_label = "导出 MOD"
    bl_description = "导出 .mod (自动识别格式，默认使用上次导入的文件为模板)"
    
    filepath: StringProperty(subtype='FILE_PATH')
    
    def execute(self, context):
        if not self.filepath:
            return {'CANCELLED'}
        
        from .mh_export import export_mod_file
        props = context.scene.MT_Framework_Props
        success = export_mod_file(self.filepath, props.game_fix)
        if not success:
            self.report({'ERROR'}, "导出失败: 找不到模板文件 (请先导入一个 .mod)")
            return {'CANCELLED'}
        return {'FINISHED'}
    
    def invoke(self, context, event):
        context.window_manager.fileselect_add(self)
        return {'RUNNING_MODAL'}


# 剪贴板存储顶点组名称
_clipboard_vgroups = []


class MT_OT_CopyVGroups(Operator):
    """复制当前模型的顶点组名称到剪贴板"""
    bl_idname = "mt_framework.copy_vgroups"
    bl_label = "复制顶点组"
    bl_description = "复制当前选中模型的顶点组名称"

    def execute(self, context):
        global _clipboard_vgroups
        obj = context.active_object
        if not obj or obj.type != 'MESH':
            self.report({'ERROR'}, "请先选中一个网格模型")
            return {'CANCELLED'}
        _clipboard_vgroups = [vg.name for vg in obj.vertex_groups]
        self.report({'INFO'}, f"已复制 {len(_clipboard_vgroups)} 个顶点组: {', '.join(_clipboard_vgroups[:5])}{'...' if len(_clipboard_vgroups)>5 else ''}")
        return {'FINISHED'}


class MT_OT_PasteVGroups(Operator):
    """粘贴顶点组到选中的模型（不改变已有的顶点组）"""
    bl_idname = "mt_framework.paste_vgroups"
    bl_label = "粘贴顶点组"
    bl_description = "将剪贴板中的顶点组名称添加到选中的网格模型"

    def execute(self, context):
        global _clipboard_vgroups
        if not _clipboard_vgroups:
            self.report({'ERROR'}, "剪贴板为空，请先复制顶点组")
            return {'CANCELLED'}
        targets = [o for o in context.selected_objects if o.type == 'MESH']
        if not targets:
            self.report({'ERROR'}, "请先选中要粘贴的网格模型")
            return {'CANCELLED'}
        for obj in targets:
            existing = {vg.name for vg in obj.vertex_groups}
            for name in _clipboard_vgroups:
                if name not in existing:
                    obj.vertex_groups.new(name=name)
        self.report({'INFO'}, f"已粘贴到 {len(targets)} 个模型")
        return {'FINISHED'}


class MT_OT_ImportSBC(Operator):
    """导入 .sbc 碰撞文件"""
    bl_idname = "mt_framework.import_sbc"
    bl_label = "导入 SBC"
    bl_description = "导入 REHD Stage Base Collision (.sbc) 文件"
    
    filepath: StringProperty(subtype='FILE_PATH')
    
    def execute(self, context):
        if not self.filepath:
            return {'CANCELLED'}
        
        from .mh_import import import_sbc_file
        import_sbc_file(self.filepath)
        
        return {'FINISHED'}
    
    def invoke(self, context, event):
        context.window_manager.fileselect_add(self)
        return {'RUNNING_MODAL'}


class MT_OT_ImportADR(Operator):
    """导入 .adr 门数据文件"""
    bl_idname = "mt_framework.import_adr"
    bl_label = "导入 ADR"
    bl_description = "导入 REHD door data (.adr) 文件"
    
    filepath: StringProperty(subtype='FILE_PATH')
    
    def execute(self, context):
        if not self.filepath:
            return {'CANCELLED'}
        
        from .mh_import import import_adr_file
        import_adr_file(self.filepath)
        
        return {'FINISHED'}
    
    def invoke(self, context, event):
        context.window_manager.fileselect_add(self)
        return {'RUNNING_MODAL'}


class MT_OT_ImportEMS(Operator):
    """导入 .ems 敌人出生数据文件"""
    bl_idname = "mt_framework.import_ems"
    bl_label = "导入 EMS"
    bl_description = "导入 REHD enemy spawn (.ems) 文件"
    
    filepath: StringProperty(subtype='FILE_PATH')
    
    def execute(self, context):
        if not self.filepath:
            return {'CANCELLED'}
        
        from .mh_import import import_ems_file
        import_ems_file(self.filepath)
        
        return {'FINISHED'}
    
    def invoke(self, context, event):
        context.window_manager.fileselect_add(self)
        return {'RUNNING_MODAL'}


class MT_OT_RenameSelected(Operator):
    """
    重命名选中的网格
    对应原始脚本 btn7 (lines 5997-6024)
    """
    bl_idname = "mt_framework.rename_selected"
    bl_label = "重命名选中"
    bl_description = "批量修改选中网格的名称组件 (LOD/MatID/Group/DisplayMode)"
    
    def execute(self, context):
        props = context.scene.MT_Framework_Props
        new_value = props.rename_value
        
        if not new_value:
            self.report({'WARNING'}, "请输入新值")
            return {'CANCELLED'}
        
        count = 0
        for obj in context.selected_objects:
            if obj.name.startswith("Mesh_") and obj.type == 'MESH':
                sName = obj.name.split("_")
                if len(sName) < 8:
                    continue
                
                try:
                    # 解析现有组件
                    mshHdr_lod = int(sName[3].split("x")[1]) if "x" in sName[3] else 0
                    mshHdr_matid = int(sName[4].split(":")[1]) if ":" in sName[4] else 0
                    mshHdr_grp = int(sName[5].split(":")[1]) if ":" in sName[5] else 0
                    mshHdr_mde = int(sName[6].split(":")[1]) if ":" in sName[6] else 0
                    mshHdr_type = int(sName[7].split(":")[1]) if ":" in sName[7] else 0
                    
                    # 根据模式替换
                    new_val = int(new_value)
                    if props.rename_mode == 'LOD':
                        mshHdr_lod = new_val
                    elif props.rename_mode == 'MAT':
                        mshHdr_matid = new_val
                    elif props.rename_mode == 'Group':
                        mshHdr_grp = new_val
                    elif props.rename_mode == 'Display':
                        mshHdr_mde = new_val
                    
                    # 构建新名称
                    obj.name = "Mesh_{}_{}_LODx{}_MatID:{}_Group:{}_DisplayMode:{}_Type:{}".format(
                        sName[1], sName[2],
                        mshHdr_lod, mshHdr_matid,
                        mshHdr_grp, mshHdr_mde, mshHdr_type
                    )
                    count += 1
                    
                except (IndexError, ValueError):
                    continue
        
        self.report({'INFO'}, "已重命名 {} 个网格".format(count))
        
        # 刷新过滤列表
        refresh_filter_lists(self, context)
        
        return {'FINISHED'}


class MT_OT_RefreshFilterLists(Operator):
    """刷新过滤下拉列表"""
    bl_idname = "mt_framework.refresh_filters"
    bl_label = "刷新过滤列表"
    bl_description = "从场景中所有 Mesh_* 对象重新收集过滤选项"
    
    def execute(self, context):
        refresh_filter_lists(self, context)
        self.report({'INFO'}, "过滤列表已刷新")
        return {'FINISHED'}


class MT_OT_Diagnostic(Operator):
    """诊断 - 打印场景信息到控制台"""
    bl_idname = "mt_framework.diagnostic"
    bl_label = "诊断"
    bl_description = "打印当前场景的模型/骨骼/顶点信息到控制台 (Window > Toggle System Console)"
    
    def execute(self, context):
        print("\n" + "=" * 60)
        print("MT Framework MHGU - 诊断信息")
        print("=" * 60)
        
        # 场景中的网格对象
        mesh_objs = [obj for obj in bpy.data.objects if obj.type == 'MESH' and obj.name.startswith('Mesh_')]
        print(f"\n网格对象数: {len(mesh_objs)}")
        for obj in mesh_objs:
            mesh = obj.data
            print(f"  {obj.name}:")
            print(f"    顶点: {len(mesh.vertices)}, 面: {len(mesh.polygons)}, UV层: {len(mesh.uv_layers)}")
            # 从名称中解析 FVF
            parts = obj.name.split('_')
            if len(parts) >= 3:
                print(f"    FVF: {parts[2]}")
            # 顶点组
            if obj.vertex_groups:
                print(f"    顶点组: {[vg.name for vg in obj.vertex_groups]}")
            # 自定义属性
            custom = {k: v for k, v in mesh.items() if not k.startswith('_')}
            if custom:
                print(f"    属性: {custom}")
        
        # 骨骼
        bone_empties = [obj for obj in bpy.data.objects if obj.type == 'EMPTY' and obj.name.startswith('b_')]
        print(f"\n骨骼 (b_* 空对象): {len(bone_empties)}")
        for obj in bone_empties[:10]:
            print(f"  {obj.name}: loc={obj.location}")
        if len(bone_empties) > 10:
            print(f"  ... 还有 {len(bone_empties) - 10} 个")
        
        # 顶点坐标范围检测
        print(f"\n顶点坐标范围检测:")
        for obj in mesh_objs:
            mesh = obj.data
            if len(mesh.vertices) == 0:
                continue
            xs = [v.co.x for v in mesh.vertices]
            ys = [v.co.y for v in mesh.vertices]
            zs = [v.co.z for v in mesh.vertices]
            print(f"  {obj.name}:")
            print(f"    X: [{min(xs):.4f}, {max(xs):.4f}] 跨度={max(xs)-min(xs):.4f}")
            print(f"    Y: [{min(ys):.4f}, {max(ys):.4f}] 跨度={max(ys)-min(ys):.4f}")
            print(f"    Z: [{min(zs):.4f}, {max(zs):.4f}] 跨度={max(zs)-min(zs):.4f}")
            print(f"    对象缩放: {obj.scale}")
            extreme = [v for v in mesh.vertices if any(abs(c) > 1000 for c in v.co)]
            if extreme:
                print(f"    ⚠ {len(extreme)} 个顶点坐标绝对值 > 1000")
        
        # 面异常检测
        print(f"\n面异常检测:")
        for obj in mesh_objs:
            mesh = obj.data
            for poly in mesh.polygons:
                for v in poly.vertices:
                    if v >= len(mesh.vertices):
                        print(f"  {obj.name}: 面引用了不存在的顶点 {v}")
                        break
        
        # UV 检测
        print(f"\nUV 检测:")
        for obj in mesh_objs:
            mesh = obj.data
            for uv_layer in mesh.uv_layers:
                invalid_uvs = 0
                for uv in uv_layer.data:
                    u, v = uv.uv
                    if u < -10 or u > 10 or v < -10 or v > 10 or (u == 0 and v == 0):
                        invalid_uvs += 1
                if invalid_uvs > len(mesh.loops) * 0.5:
                    print(f"  {obj.name}: UV层 '{uv_layer.name}' 大量异常 ({invalid_uvs}/{len(mesh.loops)})")
        
        print("\n" + "=" * 60)
        print("诊断完成，请复制上方信息")
        print("=" * 60 + "\n")
        
        self.report({'INFO'}, "诊断信息已打印到控制台 (Window > Toggle System Console)")
        return {'FINISHED'}


# ============================================================
# UI 面板
# ============================================================

class MT_PT_MainPanel(Panel):
    """MT Framework 工具主面板"""
    bl_label = "MT Framework (MHGU + Mobile)"
    bl_idname = "MT_PT_MainPanel"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "MT Framework"
    
    def draw(self, context):
        layout = self.layout
        props = context.scene.MT_Framework_Props
        
        # ---- 模型文件 ----
        box = layout.box()
        box.label(text="模型文件", icon='MESH_DATA')
        row = box.row(align=True)
        row.operator("mt_framework.import_mod", text="导入 MOD (自动识别)", icon='IMPORT')
        row.operator("mt_framework.export_mod", text="导出 MOD (自动识别)", icon='EXPORT')
        
        # ---- 游戏修复选项 ----
        box = layout.box()
        box.label(text="游戏修复", icon='SETTINGS')
        box.prop(props, "game_fix", text="")
        
        # ---- 导出选项 ----
        box = layout.box()
        box.label(text="导出选项", icon='EXPORT')
        box.prop(props, "uv_mul", text="UV倍率")
        box.prop(props, "use_orig_vert", text="使用原版顶点")
        box.label(text="勾选后不改顶点只改面(测试用)", icon='INFO')
        
        # ---- 顶点组工具 ----
        box = layout.box()
        box.label(text="顶点组", icon='GROUP_BONE')
        row = box.row(align=True)
        row.operator("mt_framework.copy_vgroups", text="复制顶点组", icon='COPYDOWN')
        row.operator("mt_framework.paste_vgroups", text="粘贴顶点组", icon='PASTEDOWN')
        box.label(text="先选源模型→复制→再选目标模型→粘贴", icon='INFO')

        # ---- 权重信息 ----
        box = layout.box()
        box.label(text="权重信息 (选中网格)", icon='GROUP_BONE')
        sel = bpy.context.active_object
        if sel and sel.type == 'MESH' and sel.vertex_groups:
            vg = sel.vertex_groups
            vcount = len(sel.data.vertices)
            row = box.row(align=True)
            row.label(text=f"顶点组数量: {len(vg)}")
            row.label(text=f"顶点数: {vcount}")
            # Count vertices per group (single pass)
            from collections import defaultdict
            gcount = defaultdict(int)
            for v in sel.data.vertices:
                seen = set()
                for vge in v.groups:
                    if vge.weight > 0 and vge.group not in seen:
                        gcount[vge.group] += 1
                        seen.add(vge.group)
            for g in vg:
                cnt = gcount.get(g.index, 0)
                if cnt > 0:
                    pct = cnt * 100 // vcount
                    box.label(text=f"  {g.name}: {cnt}/{vcount} ({pct}%)", icon='BLANK1')
        else:
            box.label(text="未选中网格或无顶点组", icon='INFO')

        # ---- UV 信息 ----
        box = layout.box()
        box.label(text="UV 信息 (选中网格)", icon='UV')
        sel = bpy.context.active_object
        if sel and sel.type == 'MESH' and sel.data.uv_layers:
            uv = sel.data.uv_layers.active.data
            if uv:
                uvs = [(d.uv.x, d.uv.y) for d in uv]
                u_min = min(u[0] for u in uvs)
                u_max = max(u[0] for u in uvs)
                v_min = min(u[1] for u in uvs)
                v_max = max(u[1] for u in uvs)
                box.label(text=f"U: [{u_min:.3f}, {u_max:.3f}]", icon='BLANK1')
                box.label(text=f"V: [{v_min:.3f}, {v_max:.3f}]", icon='BLANK1')
                if abs(v_max) > 1.0 or abs(v_min) > 1.0 or v_min < 0:
                    box.label(text="⚠ V 超出0-1范围, 请调整", icon='ERROR')
                    box.label(text="在UV编辑器中缩放V到0-1", icon='INFO')
                else:
                    box.label(text="✓ UV在正常范围", icon='CHECKBOX_HLT')
        else:
            box.label(text="未选中网格或无UV", icon='INFO')
        
        # ---- 诊断 ----
        box = layout.box()
        box.label(text="诊断", icon='INFO')
        box.operator("mt_framework.diagnostic", text="打印诊断信息", icon='CONSOLE')


# ============================================================
# 注册
# ============================================================

classes = [
    MTFrameworkProperties,
    MT_OT_ImportMod,
    MT_OT_ExportMod,
    MT_OT_CopyVGroups,
    MT_OT_PasteVGroups,
    MT_OT_ImportSBC,
    MT_OT_ImportADR,
    MT_OT_ImportEMS,
    MT_OT_RenameSelected,
    MT_OT_RefreshFilterLists,
    MT_OT_Diagnostic,
    MT_PT_MainPanel,
]


def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    bpy.types.Scene.MT_Framework_Props = bpy.props.PointerProperty(type=MTFrameworkProperties)


def unregister():
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
    del bpy.types.Scene.MT_Framework_Props


if __name__ == "__main__":
    register()
