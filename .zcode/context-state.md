# 当前上下文状态

- 目标：让女仆装之外的 11 套装扮也能播整身动作（挥手 / 鼓掌 / 呼吸）。
- 已完成：
  - 侦察确认非女仆装扮只有静态 idle（`window.uses_action_frames()` 返回 False），`witch/actions/wave_both` 是未引用的遗留目录。
  - 姿态帧生成：以各装扮 `idle.png` 为图 A、女仆动作帧为图 B，让模型"摆同一姿态"，每套 6 张挥手 + 3 张鼓掌，第 1/8 帧复用 idle。
  - `tools/build_outfit_actions.py <outfit|all>`：抠绿 → 归一化 460 体高 → 缩 384 → 拼帧序 → 写 `meta.json`（fps 8、canvas 384、feet (192,374)）。
  - 12 套全部落地：女仆 16/16/48 @16fps @512，其余 11 套 8/8/24 @8fps @384；动作素材合计 68.6MB。
  - 雨衣返工：第一版模型把雨帽戴上头，与 idle 不一致导致逐帧闪烁；提示词加"雨帽放下来垂在脑后"后 9 张重做。
  - 证据：`docs/qa-evidence/outfits-actions-grid.png`（12 套 × 3 动作）、`docs/qa-evidence/outfit-raincoat-wave-strip.png`。
  - 文档：`README.md` 动作预览节补充轻量版规格；`docs/pet-qa-report.md` 新增"第三轮：其他 11 套装扮也能做整身动作"。
- 验证：295 passed / 0 failed（`--junit-xml=.build/junit.xml`）；按真实窗口尺寸逐帧渲染核对姿态与比例。
- 菜单精简：`pet/actions.py` 新增 `MENU_ACTIONS = ("wave","clap","breathe")`，`menu_groups()` 只返回这三项并跳过空组；`ALERT_ACTIONS` 仅保留 `pomo_end → clap`、`pomo_break_end → wave`，其余改 None。依据是 40 个动作 5 个进度点的像素差：帧动画 7.1–7.7，其余 0.6–2.7。
- 未删的：37 个 spec / 关键帧仍服务待机小动作与专注看书循环（`rig._target_pose` 取 `CLIPS["read"]`），删了会让待机完全静止。
- 测试：`test_menu_groups_only_list_animated_actions` 断言菜单 = MENU_ACTIONS 且无空分组。
- 下一步（未做）：11 套的挥手幅度偏小（长发挡臂，169px 下像手在脸旁小幅摆动），要更明显需补到 16 帧并加大手臂行程；`ActionFrames` 缓存仍无 LRU。

