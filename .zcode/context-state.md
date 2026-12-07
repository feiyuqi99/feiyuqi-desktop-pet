# 当前上下文状态

- 目标：动作/任务动画系统改进（混合、缓动、任务事件、专注循环、预览工具）。
- 已完成：
  - `ActionSpec` 增加 priority/interruptible/blend_in/out；长动作不可被低优先级动作打断
  - `RigMotion` 支持前后姿态交叉淡入淡出，动作被中断不再跳变
  - `actionclip` 支持 `Key`、分段 easing（linear/smooth/in/out/in_out）；旧 tuple 数据兼容
  - `motion` 增加 `SUPPORTED_MOTIONS` 校验，补齐 `pace`
  - 专注阶段 `ambient="focus"` 播放看书循环；casual 逐帧动画在 ambient 下让位给 rig
  - `ALERT_ACTIONS` 把番茄钟/整点/久坐/喝水/吃饭映射到动作
  - 动作特效按 action_progress 淡入淡出；整身帧与 rig 交叉淡入
  - 动作时长 ±5% 随机，`action_progress` / `action_scale` 进入 PetState
  - 新增 `tools/preview_actions.py`，生成动作 contact sheet
  - 补充 easing、优先级、ambient、特效边界等测试
- 验证：pytest 全绿；ruff/pyrefly/codespell 通过；preview 工具在 maid/witch 上实测
- 下一步：提交并 push。
