# 小橘桌宠 · 按桌宠门禁评测与优化记录

评测日期：2026-12-07　　对照标准：`doubao-desktop-pet-builder` 的「核心门禁」

> 这个 Skill 的确定性脚本链（`pet-spec` / `scaffold_project.py` / `inspect:assets` / `audit_project.py`）是为 Electron v5 模板设计的，本项目是 PySide6 源码工程，无法直接跑那套脚手架。所以这里只把它的**质量门禁**当验收标准：能用代码/截图证明的，逐条判定；不适用于本项目架构的，明确写「不适用」，不假装通过。

## 结论

8 条可判定门禁：修复前 **1 通过 / 2 部分 / 3 不通过 / 2 不适用**，修复后 **5 通过 / 1 部分 / 2 不适用**。回归测试从 283 增至 **295 passed**。

最影响体验的两条已经改掉：默认体型 184px 且不能调（超出 130–170px 起步区间、没有四档），以及托盘图标只把路径丢给 `QIcon` 不做运行时校验。

## 门禁逐条对照

| # | 门禁 | 修复前 | 修复后 | 证据 |
|---|---|---|---|---|
| 1 | 资产存在 ≠ 功能完成；每个状态可达、每个互动有入口 | **不通过**：`breathe` 的 8 帧素材没有对应 `ActionSpec`，`ActionFrames` 只在 `state.action` 非空时生效，运行时永远播不到 | **通过**：新增「深呼吸」动作 `breathe`（小情绪组，3.0s），菜单自动出现入口 | 离屏渲染 `ActionFrames.available("maid","breathe") == True`，见 `docs/qa-evidence/action-states.png` |
| 2 | 待机 ≥4 帧，眨眼/反馈 ≥5 帧，首版互动 5–6 帧 | **部分**：不是逐帧桌宠，maid 走 7 层 rig + 程序化呼吸 | **部分**（口径不同，见下） | rig `layers=7`；`behavior.py` 呼吸 `1±0.004·sin(2πt/3.6)`；便服逐帧 idle 2 帧 / walk 4 帧；整身动作呼吸 48 帧、挥手/鼓掌各 16 帧，统一按 16fps 播放 |
| 3 | 面板无系统标题栏、无宿主底色框、角色色板、圆角卡片 | 通过 | 通过 | `bubble.py:43` `FramelessWindowHint` + `WA_TranslucentBackground`，`#F0EEE6 / #D97757 / #3D3929`，圆角 12；`review.py:157` 同款 |
| 4 | 托盘图标必须运行时验证非空 | **部分**：`QSystemTrayIcon(QIcon(str(TRAY_ICON)))`，路径错了就是托盘空白 | **通过**：`isNull()` 时依次回退 `pet.ico` → 自绘圆点，并写 warning 日志 | `app.py` 191–206；`QIcon(tray.png).isNull() == False` |
| 5 | 默认约 130–170px，提供迷你/小/标准/大四档，最小档不得接近 200px | **不通过**：`DISPLAY_SCALE=0.4` 写死，主体 184px，无档位 | **通过**：迷你 124 / 小 147 / 标准 169 / 大 211，默认标准 | `docs/qa-evidence/pet-sizes.png`（离屏 bbox 实测：124 / 147 / 169 / 211） |
| 6 | 右键菜单与托盘菜单使用克制且语义匹配的 emoji | **不通过**：全中文纯文字 | **通过**：17 项加语义 emoji（✋ 摸摸头 / 📏 体型 / ⚙ 设置 / 🙈 隐藏…） | `menu.py` `populate_menu` |
| 7 | 先预览再扩展，先 `dev` 再 `package` | 不适用 | 不适用 | 本项目是 `python main.py` 直跑，没有 Electron 打包链路；本轮全部验证都是离屏渲染 + 单测，**没有**生成任何安装包 |
| 8 | 模板确定性工具链（`pet-spec` / `scaffold` / `audit_project`） | 不适用 | 不适用 | 面向 Electron contract v5；本项目对应物是 `tests/` + `tools/*.py` |

关于第 2 条的口径：这条门禁是为了防止「2–3 帧糊过去」。本项目 maid 是分层 rig，呼吸、眨眼、头发弹簧都是连续的，不存在帧数不足的抖动；但**如果**要严格对齐字面要求，就得给 maid 做 4 帧以上的待机整身帧并接管 idle，代价是丢掉现在的程序化呼吸和视线跟随。这一步没有擅自做。

## 本轮改动

**1. 体型四档（主要改造）**

- 新增 `pet/sizes.py`（不依赖 Qt）：`mini 0.66 / small 0.78 / standard 0.90 / large 1.12`，按 460px 角色身高折算 124–211px。
- `painting.py`：窗口按 `k = ui_scale` 整体缩放绘制（阴影、位移、精灵、特效同一套变换），不再假设 248×256。
- `window.py`：`set_pet_scale()` 改窗口尺寸并**把脚底钉在屏幕原处**，只往上/往右长；`part_at_position()` 的命中换算同步乘 `k`，否则点小手会点到空气。
- `config.py`：`Settings.pet_size` + 读档白名单校验，脏值回退默认。
- `menu.py` / `app.py`：右键「📏 体型」互斥勾选，`sync_menu` 回填；切换后写回 `config.x/y`。
- `app.py` 的落地判定：`FEET_Y` 常量全部改成 `window.feet_y`，高 DPI 与体型叠加时脚底不会算错。

**2. 托盘图标兜底**：`isNull()` → `pet.ico` → 32×32 自绘圆点，并记录日志。

**3. 菜单 emoji + 体型子菜单**（与第 1 条同一处改动）。

**4. 接入 `breathe`**：`actions.py` 新增 `ActionSpec("breathe", "深呼吸", "mood", 3.0, "neutral", effect="cloud")`，并补齐 `actionclip.py` 关键帧与 6 条台词——项目里「每个动作都有 clip + 至少 6 句台词 + 特效」是硬约束（`test_action_catalog.py` 直接断言），少一样测试就红。动作总数 39 → 40。

**5. 修回被误删的便服走路帧**：工作区里 `walk_1..4.png`、`walk.gif` 处于已删除状态（`git status` 显示 D），导致 `frameanim` 相关 4 个测试直接挂。按 AGENTS.md 用 `tools/rebuild_casual_frames.py` 重新生成后放回，`git status` 已无差异 → 与 HEAD 字节一致。

**6. 测试**：新增 `tests/test_pet_size.py`（7 条：档位区间、脏值回退、缩放几何、脚底钉住、命中测试、渲染身高比例、菜单勾选同步）；`tests/test_flight_ground.py` 的 `FakeWindow` 补 `feet_y/ui_scale`。

## 验证

```powershell
# 回归
& .venv\Scripts\python.exe -m pytest tests -q      # 295 passed
# 体型对照图
python .build\render_sizes.py                      # -> .build/pet-sizes/size_sheet.png
# 状态可达性
python .build\render_states.py                     # -> .build/pet-states/state_sheet.png
```

离屏实测：窗口 164×169 / 193×200 / 223×230 / 278×287，主体 124 / 147 / 169 / 211px；idle、wave、clap、breathe 四种状态都能出图，整身帧确实盖在 rig 上。

真实 `PetApp` 离屏启动冒烟（临时数据目录）：窗口 223×230、`ui_scale=0.9`、托盘 `icon().isNull()==False`；`_set_pet_size("mini")` → 164×169 且 `settings.pet_size="mini"`，再切 `large` → 278×287，配置正常写回。

**行为变化**：默认体型从 184px 变成 169px（标准档），老配置没有 `pet_size` 字段时按标准档起。想回到原来的大小选「大」（211px）。

## 动作流畅度修复（追加）

整身动作播放时"一块一块"的根因不在素材，而在播放器：`ActionFrames.pixmap()` 用 `frames[int(progress * len(frames))]` 取帧，**完全忽略素材 meta 里的 `fps`**，把 8 帧按动作时长均分。结果挥手 2.0s → 4fps，呼吸 3.6s → 2.2fps（每帧 450ms），必然像幻灯片；帧与帧之间还是硬切，没有过渡；渲染 tick 又是 33ms（约 21fps，Windows 上实际更慢），台阶感被进一步放大。

四处一起改：

1. **按素材 fps 播放**（`pet/actionframes.py` 重写为 `sample()`）：`loop=true` 的呼吸按 `(elapsed × fps) % n` 循环；一次性动作（挥手/鼓掌）按 `elapsed × fps` 播**整数轮**（至少 1 轮，16 帧 @16fps 一圈 1 秒，2 秒动作正好两轮），跑完停在末帧，不会僵在半举手。
2. **帧尾交叉混合**：每帧最后 40% 时间里把下一帧以最多 35% 不透明度叠上来（当前帧保持不透明，避免半透明透底），循环动作末帧回混第 1 帧，8fps 的硬切就变成连续过渡。
3. **动作期间 60fps**（`pet/app.py`）：`_sync_tick_rate()` 在动作开始把 tick 从 33ms 降到 16ms，播完回落。
4. **呼吸素材重制**（`tools/make_breathe.py`）：同一准帧做亚像素形变；现在是 48 帧 @16fps，一圈 3 秒（约 20 次/分），原来是 8 帧播 3.6 秒，相当于 1 秒喘一次。

验证：`tests/test_actionframes.py` 从 2 条扩到 7 条（循环取模、一次性动作整数轮后停末帧、帧尾混合取下一帧、循环末帧回混、缺 meta 回退默认），全量 **295 passed**。窗口中连续采样 40 个呼吸进度点：相邻帧平均差 0.682、最大 1.627、**零静止帧**。

## 第二轮：补画中间帧

播放器改完之后还剩一层台阶：素材本身只有 8 帧，8fps 一圈，每 125ms 才换一张。这轮把素材加厚。

**挥手 / 鼓掌：8 → 16 帧。** 对着相邻两帧（A、B）让模型补画中间姿态，提示词固定成「以 A 为底图做最小修改，只动手臂/手腕，其余逐像素保持」，避免模型把脸、发梢、裙摆重新画一遍。生成的绿底图走老的 `tools/key_action_frames.py` 流程抠像、按 460px 身高归一化、脚底对齐，再与原 8 帧逐帧交错成 16 帧。`meta.json` 改为 `fps: 16`，一圈仍是 1 秒，所以 2 秒的动作刚好播两轮，收尾落在收手帧上。鼓掌时长从 2.2s 收到 2.0s，让两轮正好播完。

**呼吸：24 → 48 帧。** 呼吸不需要重画，`make_breathe.py --frames 48 --fps 16` 重新做形变，63ms 一帧，3 秒一圈。

代价是体积：wave / clap 各 16 张约 3.2MB，breathe 48 张约 9.2MB。桌面尺寸（主体 169px）下看不出画质损失，但帧多了一倍，观感是连续的。

验证：`wave` / `clap` 在 2 秒里采 41 个点，覆盖全部 16 个不同帧索引；`breathe` 覆盖 40 个不同索引（48 帧，采样点比帧少）；全量 295 passed。下面的 GIF 是按 30fps 抓真实窗口得到的播放效果。

## 第三轮：其他 11 套装扮也能做整身动作

上一轮只有女仆装有 `actions/`，其余装扮挥手时只有静态站姿加星星特效。这轮补齐。

**问题确认**：12 套装扮里只有 `maid` 带 `actions/{wave,clap,breathe}`；`witch/actions/wave_both` 是早期遗留、没被代码引用。实测 `window.uses_action_frames()` 在 santa / jk / casual 下都是 `False`。非女仆装扮的 `idle.png` 全是 512×512、主体 bbox 从 y=40 到脚底 500、体高 460，和女仆动作帧同一基准，所以能直接套后处理链。

**做法是不重画角色，只借姿态。** 以该装扮的 `idle.png` 当图 A，以女仆装对应帧当图 B，让模型「把图 A 的角色摆成图 B 的姿态」，提示词锁死脸、发型、服装、鞋、体型、画风，并声明「不要换成女仆装」「脚底位置不变」「纯绿背景，只画一个角色」。每套装扮生成 6 张挥手（wave_2…wave_7）+ 3 张鼓掌（张开 / 合掌 / 收低），第 1、8 帧直接复用 `idle.png`，循环接缝天然对齐。

鼓掌 8 帧按 `idle → 开 → 合 → 开 → 合 → 开 → 收低 → idle` 重复填充，节奏比女仆装 16 帧版快，但轻量版就是这么定的。

**呼吸不重画**：对 `idle.png` 跑 `tools/make_breathe.py` 的同一套亚像素形变，24 帧。

**存储尺寸**：非女仆装扮统一 384×384 画布（体高 345、脚底 (192,374)）。桌面标准档主体只有 169px，384 已经是 2 倍超采样；12 套动作素材合计 68.6MB，其中女仆装独占 15.5MB，其余每套 4.4–5.2MB。

**新增工具** `tools/build_outfit_actions.py <outfit|all>`：读 `.build/outfit_raw/<outfit>/` 的绿底原图 → 抠绿、裁边、按 460 体高归一化、脚底对齐 → 缩到 384 → 按帧序写 `assets/sprites/<outfit>/actions/{wave,clap,breathe}/frame_XX.png` 和 `meta.json`（`fps: 8`、`canvas: [384,384]`、`feet: [192,374]`，呼吸 `loop: true`）。素材可重跑重建。

**过程中修掉的坑**：雨衣第一版生成时模型把雨帽戴上了头，而 `idle.png` 的帽子是放下来垂在脑后的，逐帧看是帽子一闪一闪。重生成时把「雨帽像图 A 一样放下来垂在脑后、头发在雨衣外」写进提示词，9 张全部重做后闪烁消失。

验证：12 套装扮 × 3 个动作的 `meta.json` 与帧数全部对上（女仆 16/16/48 帧 @16fps @512，其余 8/8/24 帧 @8fps @384）；按真实窗口尺寸逐帧渲染的帧条确认姿态、比例、脚底一致；全量 **295 passed**。

## 第四轮：菜单只留真会动的动作

12 套都能播之后，菜单里还剩一个问题：`做点什么` 下有 40 个动作，但只有招手、鼓掌、深呼吸是整身逐帧，其余全走骨骼关键帧。

**量化一下**：把 40 个动作各在 5 个进度点渲染，和同一时刻的静止待机逐像素比对，取最大差异。三个帧动画是 7.1–7.7；其余 37 个全部落在 0.6–2.7，最差的「有点害羞 / 叹口气 / 偷着乐 / 伸个懒腰」连 1.0 都不到。26 个抓帧拼成总表后肉眼验证：除了偶尔冒出的星星、水滴、问号图标，身体姿势和数据基线几乎重合。原因也清楚——角色是 169px 的 Q 版，手臂大半被长发和袖子挡住，几像素的骨骼位移在这个尺寸下等于没动。

**处理**：菜单只列 `MENU_ACTIONS = ("wave", "clap", "breathe")`，分组自动收起空组，现在只剩「互动 → 招招手 / 鼓鼓掌」「小情绪 → 深呼吸」。提醒事件按你的要求一起改：只有 `pomo_end → 鼓掌`、`pomo_break_end → 招手` 还播动作，喝水、吃饭、久坐、整点这些回到只说话不播动作。

**为什么没把代码删干净**：那 37 个 spec 和关键帧还被待机小动作（伸懒腰、打哈欠、看手机这类随机小动作）和专注时的看书循环用着，`rig._target_pose()` 里 `CLIPS.get("read")` 直接取看书姿态。删掉它们会让待机变得完全静止，属于另一种退化，所以只从菜单和提醒里摘掉，姿态库保留。`test_menu_groups_only_list_animated_actions` 现在会盯着这个边界：菜单里的动作必须等于那三个，且不能出现空分组。

验证：全量 **295 passed**。

被删掉的 37 个动作在同进度点的样子（8 列，顺序同 `ALL_ACTIONS`；除了零星特效图标，身体几乎一模一样）：

![动作可见性对照](qa-evidence/actions-visibility-maid.png)

## 还没做的（如实列出）

1. **整身帧与 idle 的比例差**：生成帧的发梢比 `idle.png` 短一截、裙摆窄约 12px（512 画布约 2%），动作交叉淡入的 0.12 进度里能看到轻微重影。根治要重开基准帧重生成三套动作，成本高，这轮没动。
2. **待机帧数口径**：如第 2 条所述，要不要为了字面达标牺牲程序化呼吸，需要你拍板。
3. **没有真实桌面 soak**：5 分钟稳定性、真人点击/拖拽/托盘交互未跑；本轮结论只覆盖离屏渲染与单测。
4. **打包**：本项目没有 EXE 打包链路，也不在本轮范围内。
5. **其他装扮是轻量版**：挥手 / 鼓掌 8 帧 @8fps、呼吸 24 帧，动作幅度比女仆装小；长头发挡住手臂时，挥手在 169px 下偏“手在脸旁小幅摆动”，不是大幅摆手。想更明显得按女仆装那样补到 16 帧并加大手臂行程。
6. **`ActionFrames` 全量缓存无淘汰**：按 outfit+action 缓存所有 QPixmap，384² RGBA 约 0.59MB/帧、每套 40 帧；12 套装扮轮着玩过一遍会涨到几十 MB，目前没做 LRU。

![四档体型](qa-evidence/pet-sizes.png)

![状态可达](qa-evidence/action-states.png)

![招手](qa-evidence/action-playback-wave.gif)

![鼓掌](qa-evidence/action-playback-clap.gif)

![深呼吸](qa-evidence/action-playback-breathe.gif)

12 套装扮 × 三个动作（左列挥手 55%、中列鼓掌 70%、右列呼吸 50%），行序为女仆、便服、JK、睡衣、运动服、毛衣、浴衣、旗袍、圣诞、雨衣、风衣、魔女：

![十二套装扮动作总表](qa-evidence/outfits-actions-grid.png)

雨衣挥手逐帧（雨帽已统一放下来，无闪烁）：

![雨衣挥手帧条](qa-evidence/outfit-raincoat-wave-strip.png)

圣诞装挥手、魔女鼓掌在真实窗口尺寸下的播放效果（30fps 抓窗口）：

![圣诞装挥手](qa-evidence/outfit-santa-wave.gif)

![魔女鼓掌](qa-evidence/outfit-witch-clap.gif)
