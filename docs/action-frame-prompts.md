# 小橘桌宠 · 整身动作帧生成提示词

版本：1.0  
适用：`assets/sprites/<outfit>/actions/<action>/` 整身帧素材  
目标：用生图模型生成连续整身帧，替代分层 rig 的“分块运动”，同时符合现有运行时加载方式。

## 1. 与运行时的契约

当前 `pet/actionframes.py` 的加载规则：

- 目录：`assets/sprites/<outfit>/actions/<action>/`
- 文件：按文件名中的数字排序读取 `*.png`
- 画布：`512×512`
- 脚底锚点：`(256, 499)`，与 `idle.png` 一致
- 格式：RGBA PNG，透明背景；不要带地面阴影、文字、水印、边框
- 播放：`ActionFrames.pixmap(progress)` 按动作进度取一帧
- 优先级：有整身帧时优先于 rig；没有时自动回退 rig
- 道具：**帧内不要画道具**，交给 `painting._draw_prop` 矢量绘制；手部只摆出“握住”的姿势

> 新素材文件名必须零填充：`frame_01.png`、`frame_02.png`……  
> 现有 witch 的 `1.png` 是旧命名，超过 9 帧会排序错乱；新动作不要沿用。加载器已按数字排序，但零填充仍然更利于人工检查。

每个动作目录建议同时放一份生成记录：

```json
{
  "action": "wave",
  "outfit": "maid",
  "fps": 8,
  "loop": false,
  "frames": 8,
  "canvas": [512, 512],
  "feet": [256, 499],
  "reference": ["../../idle.png", "../../happy.png"],
  "model": "seedream-5.5",
  "prompt_version": "1.0"
}
```

运行时不依赖 `meta.json`，它只用于复现和后续接入 `fps`/`loop`。

## 2. 通用参考图

每个装扮生成前准备：

1. `assets/sprites/<outfit>/idle.png`（主参考，脸、发型、服装、比例）
2. `assets/sprites/<outfit>/happy.png`（表情/张嘴参考）
3. 当前动作的 1 张手部/姿态草图（可选）
4. 同一装扮的 3/4 侧面图（可选，帮助模型理解体积）

参考图优先级：`idle.png` > `happy.png` > 其他。所有帧使用同一组参考图、同一 seed（模型支持时）。

## 3. 通用主提示词

```text
同一角色，<outfit 描述>，Q版二次元，2.5 头身，正面全身，双脚并拢站在画面底部中央。
严格保持参考图中的脸型、五官、瞳色、发型、发色、发饰、服装颜色和所有细节。
纯绿背景 #00FF00，无地面、无阴影、无道具、无文字、无水印、无边框。
人物完整入镜，头顶留约 40px 空间，脚底在画面底部 y≈499，512×512。
平涂赛璐璐上色，清晰线稿，柔和阴影，和现有 idle 精灵完全同一画风。

动作：<动作描述>
当前帧：<第 i 帧 / 共 n 帧>，姿势阶段：<起始 / 过渡 / 最高点 / 回落 / 结束>
只改变身体姿势、手臂角度、头部朝向和衣摆/发梢动态；
不要改变角色身份、服装结构、配色和画布构图。
```

英文模型可替换为：

```text
Same character, <outfit>, chibi anime, 2.5 heads tall, full body front view,
feet together at the bottom center, 512x512, solid green background #00FF00,
no floor, no shadow, no props, no text, no watermark, no border.
Keep the exact same face, eyes, hairstyle, hair color, accessories, outfit colors
and details as the reference image. Cel-shaded flat colors, clean line art.
Pose: <pose>. Frame <i>/<n>: <phase>. Change only the pose, arm angles, head
direction and cloth/hair follow-through.
```

## 4. 装扮描述

- `maid`：黑白女仆长裙、白色围裙、白色蕾丝头饰、黑色小皮鞋
- `casual`：奶油色连帽卫衣、深色短裙/短裤、长发、向日葵发饰
- `jk`：深色水手服、百褶裙、领结、制服鞋
- `pajama`：宽松居家睡衣、软底拖鞋、放松姿态
- `sport`：运动外套、运动短裤、运动鞋、利落马尾/短发
- `sweater`：宽松大毛衣、短裙、长袜
- `yukata`：浴衣、腰带、木屐、盘发
- `qipao`：修身旗袍、盘扣、开衩、低跟鞋
- `santa`：圣诞红白套装、短披肩、圣诞帽、靴子
- `raincoat`：透明/黄色雨衣、雨靴、连帽
- `trench`：卡其色风衣、围巾、长靴
- `witch`：紫色魔女帽、斗篷、长裙、魔法感配饰

> 以参考图为准，不要让模型自行改配色、改裙型、加配饰。

## 5. 动作帧规划

帧数建议：

- 循环动作（walk/march/dance/hum）：16–24 帧，首尾姿势连续。
- 1.6–2.2 秒短动作：16 帧。
- 2.4–3.2 秒动作：16–24 帧。
- 3.4–4.0 秒长动作：24–48 帧，或继续用 rig。
- 目标播放帧率 16 fps（`meta.json` 的 `fps`）；帧数按「一圈几秒 × fps」算，再用相邻帧作参考补中间帧，否则 8 帧硬切一眼就是幻灯片。
- 中间帧的提示词固定成「以图 A 为底图做最小修改，只动手臂，其余逐像素保持」，别让模型重画整只。

- `stretch`（10，否）：双臂上举、身体后仰、回落
- `look`（8，否）：头向左转、回正、向右转、回正
- `wave`（8，否）：抬手、手掌左右摆、放下
- `yawn`（8，否）：捂嘴、闭眼、抬头、回落
- `drink`（10，否）：手抬到嘴边、停顿、放下（不画杯子）
- `eat`（10，否）：手拿点心到嘴边、咀嚼、放下
- `umbrella`（12，否）：双手举伞、稳住、轻微晃动（不画伞）
- `comb`（8，否）：抬手梳头、停顿、放下
- `wash_face`（8，否）：双手捧水洗脸、左右搓、放下
- `brush_teeth`（10，否）：手持牙刷、上下刷、漱口
- `tidy_collar`（8，否）：双手整理衣领、拉平
- `pat_dust`（8，否）：拍衣摆、拍裙摆、回正
- `look_around`（8，否）：左看、右看、回正
- `tiptoe`（6，否）：踮脚、保持、落下
- `march`（8，是）：原地抬腿踏步循环
- `walk`（8，是）：正面/微侧行走循环，脚交替落地
- `wave_both`（8，否）：双手举起、交替挥动、放下
- `heart_hands`（8，否）：双手在胸前比心、保持、放下
- `thumbs_up`（6，否）：竖大拇指、保持、收回
- `v_sign`（6，否）：比耶、微笑、收回
- `head_pat`（8，否）：双手摸头、轻拍
- `clap`（8，否）：抬手、合掌、分开、再合掌
- `point`（6，否）：抬手指向前方、保持、收回
- `read`（12，否）：双手捧书、低头阅读、翻页（不画书）
- `sing`（10，否）：抬头、张嘴、身体轻摆
- `dance`（10，是）：左右摆胯、抬手、脚步循环
- `draw`（10，否）：一手拿笔、一手扶纸、绘画
- `write`（10，否）：低头写字、手部移动
- `type`（10，否）：双手在键盘上敲击、肩膀轻动
- `phone`（10，否）：双手捧手机、低头看
- `hum`（8，是）：闭眼、轻摆、哼歌循环
- `think`（8，否）：托腮、看上方、眨眼
- `sigh`（8，否）：低头、肩膀下沉、呼气
- `giggle`（8，否）：捂嘴、肩膀抖动、笑
- `shy`（8，否）：双手在胸前、脸红、低头
- `pout`（6，否）：鼓嘴、扭头、抱臂
- `surprise`（6，否）：后仰、双手抬起、睁大眼
- `sleepy_nod`（10，否）：点头、闭眼、惊醒、再点头
- `wish`（10，否）：双手合十、闭眼、抬头许愿

## 6. 负面提示词

```text
多余手指，六根手指，畸形手，断肢，手臂融合，手臂穿过身体，头发穿过手臂，
服装变化，配色变化，换脸，换发型，成年比例，写实照片，3D 渲染，厚涂，
背景杂物，地面，投影，文字，水印，logo，边框，裁切脚底，裁切头顶，
运动模糊，重影，低分辨率，锯齿，色块，绿色衣服，绿色配饰
```

英文：

```text
extra fingers, six fingers, deformed hands, fused arms, missing limbs, arms
through body, hair through arms, changed outfit, changed colors, different face,
different hairstyle, adult proportions, photorealistic, 3D render, painterly,
busy background, floor, shadow, text, watermark, logo, frame, cropped feet,
cropped head, motion blur, ghosting, low resolution, jpeg artifacts, green clothes
```

## 7. 模型配方

### 7.1 LibTV / Seedream 5.5（现有素材用过的路线）

- 模式：image2image / 多参考图
- 参考图：`idle.png` + `happy.png` + 当前动作草图
- 强度：0.55–0.70；太高会换脸，太低姿势不变
- 尺寸：1:1，先 1024 再缩到 512
- 每帧固定同一 seed；先生成关键姿势，再补中间帧
- 生成后删除水印、裁到主体、按脚底归一化

### 7.2 Nano Banana Pro / Gemini 3 Pro Image

- 输入 2–4 张参考图，明确说“只改姿势，不改角色”
- 1:1，输出 1024，再统一缩放
- 适合快速做 8 帧关键姿势和表情变体
- 每帧用同一段主提示词，只替换 `动作/当前帧/阶段`

### 7.3 Qwen-Image-Edit / FLUX.1 Kontext（ComfyUI）

- 参考图 + ControlNet OpenPose/DWPose 锁定骨架
- IP-Adapter 或角色 LoRA 锁身份
- guidance 3.5–5，steps 25–30
- 同一 seed 生成整段；关键帧人工修手
- 适合批量、可控性最高

### 7.4 Kling / Veo / Runway（图生视频）

- 参考 idle 图 + “固定机位、正面全身、纯绿背景、原地动作”提示
- 生成 3–5 秒视频，抽 8–12fps 帧
- 裁掉首尾不稳定帧；循环动作让首尾姿势接近
- 优点：时序最顺；缺点：角色容易漂移、手部需修

## 8. 后处理规范

1. 纯绿背景抠图；如果服装含绿色，改用洋红背景。
2. 去绿边/白边：先预乘 alpha，再缩放，再还原。
3. 统一缩放到 512×512，按角色高度约 460px 归一化。
4. 脚底对齐到 `(256, 499)`；水平按身体中线居中。
5. 删除水印、文字、边框、地面阴影。
6. 输出 RGBA PNG，文件名 `frame_01.png` 起。
7. 生成 contact sheet 人工检查：
   - 首尾循环是否接得上
   - 手部是否畸形
   - 发饰/裙摆是否漂移
   - 脚底是否上下跳
   - 调色板是否与 idle 一致

## 9. 生成顺序建议

不要一次做 39 动作 × 12 装扮。建议：

1. **试点**：maid 的 `idle` 呼吸、`wave`、`clap`，每段 8 帧。
2. 验收通过后做 `walk`、`dance`、`march` 三个循环。
3. 再按使用频率做 `drink`、`read`、`phone`、`think`。
4. 其余动作继续走 rig，缺帧自动回退，不必强行全量替换。

## 10. 单帧生成检查表

- [ ] 512×512 RGBA
- [ ] 脚底 y≈499，人物居中
- [ ] 无道具、无文字、无水印、无阴影
- [ ] 脸/发型/服装与 idle 一致
- [ ] 手部手指数量正确
- [ ] 动作阶段与帧序号匹配
- [ ] 循环动作首尾姿势连续
- [ ] 与上一帧的位移/旋转连续，没有突然跳变
