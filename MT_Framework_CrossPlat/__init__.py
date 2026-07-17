# -*- coding: utf-8 -*-
"""
MT Framework Model Importer/Exporter for Blender
================================================

支持 MT Framework 引擎的 .mod 文件格式

游戏支持 (PC/Console):
- Monster Hunter Generations Ultimate (Switch)
- Devil May Cry 4 Special Edition
- Lost Planet 2
- Dragon's Dogma
- Resident Evil 0/1/2/6/7
- RE Revelations 1/2

游戏支持 (Mobile/3DS):
- Monster Hunter 3 Ultimate (3DS/Wii U)
- Monster Hunter 4 Ultimate (3DS)
- Monster Hunter Stories (3DS)
- Monster Hunter Generations (3DS)

Blender 版本要求: 2.80+
"""

bl_info = {
    "name": "MT Framework CrossPlat",
    "author": "Seth VanHeulen, Aman, 3ds Max script author",
    "version": (2, 0, 0),
    "blender": (2, 80, 0),
    "location": "View3D > Sidebar > MT Framework",
    "description": "Import/Export .mod (MH3G/MH4G/MHXX/GU + more)",
    "warning": "",
    "doc_url": "",
    "category": "Import-Export",
}


def register():
    """注册插件"""
    from . import mh_common
    mh_common.register()
    from . import mh_mobile
    mh_mobile.register()


def unregister():
    """注销插件"""
    from . import mh_mobile
    mh_mobile.unregister()
    from . import mh_common
    mh_common.unregister()


if __name__ == "__main__":
    register()
