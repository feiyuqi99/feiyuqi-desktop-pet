# 小橘桌宠

一个 Windows 桌面宠物：PySide6 负责窗口与绘制，行为/对话/记忆/物理各自独立，尽量不联网、不截图。

## 运行

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

也可以双击 `启动桌宠.bat`。程序会尽量保持单实例；再次启动只会把已有窗口叫出来。

## 测试

```powershell
pip install -r requirements-dev.txt
python -m ruff check .
python -m pyrefly check
codespell
python -m pytest
```

开发依赖（pytest / Pillow / numpy / ruff / codespell / pyrefly）只用于测试、静态检查和 `tools/` 下的素材构建；运行桌宠本身只需要 PySide6。

CI（`.github/workflows/tests.yml`）在 Windows + Python 3.12 上依次跑 lint、`compileall` 和 pytest。`pyrefly.toml` 把依赖 Blender 内置模块的 `tools/blender` 排除在常规类型检查之外。

## 数据位置

默认优先使用项目下的 `data/`（便携模式）：

- `config.json`：窗口位置、装扮、设置、番茄钟、关怀计时
- `memory.json`：认识天数、亲密度、每日统计、一次性事件
- `pet.log`：运行日志（1 MB 轮转，保留 3 份）

如果项目目录不可写，会自动回退到 `%LOCALAPPDATA%\ClaudePet`，并把已有的配置/记忆复制过去。也可以用环境变量 `CLAUDE_PET_DATA_DIR` 指定数据目录。

## 操作

- 单击不同部位：摸头、戳脸、拍手、拍裙子、踩脚，反应不同。
- 拖动：可以甩出去；设置里可关闭“允许甩抛”。
- 右键：换装、换体型、做动作、专注计时、起名、记住位置、回到原位、安静 30 分钟等。
- 托盘图标：显示/隐藏、退出。托盘图标缺失时会退回窗口图标，不会留一块空白。
- 体型：迷你 124px / 小 147px / 标准 169px / 大 211px（按角色可见身高算），
  默认标准档，切换时脚底位置不动，选中结果写进 `config.json` 的 `settings.pet_size`。

## 动作预览

动作库原有 40 个姿态动作，切换时会做短暂姿态混合，关键帧支持分段缓动；专注阶段会播放低优先级的看书循环。

右键「做点什么」现在只列 3 个真有整身逐帧动画的动作：**互动 → 招招手 / 鼓鼓掌**、**小情绪 → 深呼吸**。其余姿态动作点下去只有半像素级的骨骼晃动和小特效，肉眼看不出在动，已从菜单移除；它们的 spec 与关键帧仍保留给待机小动作和专注看书循环，提醒事件则只保留鼓掌（番茄钟结束）和招手（休息结束）两处播动作。

`assets/sprites/maid/actions/` 下的 `breathe / wave / clap` 是整身逐帧动作：呼吸 48 帧、挥手和鼓掌各 16 帧，都带 `meta.json`（`fps: 16`），播放器按素材 fps 取帧、帧尾做 35% 交叉混合，动作期间渲染提到约 60fps，播完自动回落到 rig。`breathe`（深呼吸，3 秒一圈）挂在小情绪分组，可手动触发。

女仆装之外的 11 套装扮（便服、JK、睡衣、运动服、毛衣、浴衣、旗袍、圣诞装、雨衣、风衣、魔女）也各有一套 `wave / clap / breathe`：挥手和鼓掌 8 帧 `fps: 8`、呼吸 24 帧，画布 384×384（桌面标准档主体仅 169px，384 已 2 倍超采样）。挥手/鼓掌以该装扮的 `idle.png` 为底图、借用女仆装的动作姿态逐帧生成，首尾帧直接复用 `idle` 保证循环接缝干净；呼吸由 `make_breathe.py` 对 `idle` 做亚像素形变。整批素材用 `python tools/build_outfit_actions.py all` 重建（归一化到 460 体高 → 缩到 384 → 拼帧序 → 写 `meta.json`），原图放在 `.build/outfit_raw/<outfit>/`。

```powershell
python tools/preview_actions.py --outfit maid
python tools/preview_actions.py --actions wave,clap,read --out _out/actions
```

输出是按动作进度排列的 contact sheet，方便检查节奏、手部、道具和穿模。

整身动作帧的生成规格、提示词和模型配方见 `docs/action-frame-prompts.md`。

## 目录

```
pet/
  app.py          应用编排、存档、托盘
  menu.py         托盘/右键菜单的构建与状态同步
  window.py       宠物窗口事件（拖拽、点击、悬停）
  painting.py     表情/道具/动作特效绘制
  behavior.py     状态机（idle/wander/nap/action/drag/fall）
  actions.py      动作注册表（菜单、时长、表情、特效）
  actionclip.py   动作关键帧
  actionframes.py 整身逐帧动作（breathe/wave/clap）
  frameanim.py    便服逐帧 idle/walk
  sizes.py        体型四档（不依赖 Qt）
  rig.py          分层骨骼与弹簧动画
  support.py      Windows 窗口/输入框支撑面检测
  uia.py          UI Automation 输入框扫描
  physics.py      抛掷/落地纯函数
  memory.py       记忆账本
  dialogue.py     台词选择与频率控制
  lines/          台词库
tools/            素材构建脚本（Blender/Pillow/numpy）
tests/            pytest 回归测试
```

## 说明

- 目前是 Windows 专用实现：`support.py`、`uia.py`、`audio.py`、`perception.py` 使用 Win32/COM。
- 高 DPI 下会把 Win32 物理像素换算成 Qt 逻辑像素；多屏不同 DPI 时按宠物所在屏幕的比例换算。
- 便服走路使用 `assets/sprites/casual/anim/` 的逐帧动画；其它动作使用 `assets/rig/` 的分层 rig。
