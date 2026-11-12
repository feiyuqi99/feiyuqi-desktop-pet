# 小橘 · 便服 3D

便服（casual）形象的 Blender 3D 版本，含基础骨骼、待机呼吸与眨眼动画。造型按用户提供的 Claude-chan 设定图重建，包含 2.5 头身比例、分层长卷发、琥珀色眼睛、向日葵发饰、奶油色卫衣与玛丽珍鞋。

![3D 预览](previews/contact_sheet.png)

## 文件

| 文件 | 说明 |
| --- | --- |
| `casual.blend` | Blender 5.2 源文件，含模型、骨骼、材质、灯光与相机 |
| `casual.glb` | 导出的 GLB（模型 + 骨架 + `Idle` 动画），约 1.8 MB |
| `previews/` | 正面、四分之三、侧面、背面、面部特写、眨眼与拼图 |

## 规格

- 比例：Q 版，整体高约 0.51（Blender 单位），脚底在 z = 0。
- 网格：117 个部件，全部刚性挂接在骨骼节点下，方便按部件替换。
- 骨骼：22 根 — `root` / `hips` / `spine` / `chest` / `neck` / `head`，肩臂手 L/R，大腿小腿脚 L/R，`eyelid.L` / `eyelid.R`。
- 材质：26 个 Principled 材质；橙发、奶油色卫衣、黑裤袜、黑鞋、向日葵发饰、黑蝴蝶结与白飘带。
- 动画：`Idle`，1–90 帧 @ 25 fps（3.6 s 循环），包含呼吸、头部轻摆与第 40–46 帧眨眼。
- 渲染：Blender 5.2 EEVEE 柔和棚拍；GLB 只保留材质与骨骼动画，不包含灯光和相机。

## 使用

1. Blender 5.2 打开 `casual.blend`，播放 1–90 帧查看待机与眨眼；相机和灯光已在场景里。
2. 重新生成：在 Scripting 工作区运行 `tools/blender/build_casual.py` 建模型，然后在同一会话运行 `tools/blender/rig_casual.py` 绑骨、渲染 `previews/` 并导出 GLB。
3. GLB 可直接导入 Blender / Three.js / Unity / Godot；动画名为 `Idle`。

## 说明

- 3D 版本目前是独立资产，尚未接入 `pet/` 桌面宠物渲染；后续可选择预渲染序列帧，或用实时 3D 窗口接入。
- 眼睑闭合由 `eyelid.L/R` 骨骼缩放驱动；闭眼线是挂在眼睑上的独立曲线网格，随骨骼一起缩放。
- 制作环境：Blender 5.2.3（Steam 版）+ `mcp-for-blender` 2.2.6；Qoder 用户级 MCP 名为 `blender`。MCP 只用于驱动建模，资产本身不依赖 MCP。