# 当前上下文状态

- 目标：用整身动作帧替代分层 rig 的分块运动，并提供可执行的生图提示词文档。
- 已完成：
  - 新增 `docs/action-frame-prompts.md`：运行时契约、装扮/39 动作提示词、负面词、Seedream/Nano Banana/Qwen/FLUX/视频模型配方、后处理与验收
  - `ActionFrames` 改为按文件名数字自然排序，兼容 `1.png` 与 `frame_01.png`
  - 新增 `tests/test_actionframes.py` 覆盖排序、零填充和 pixmap 边界
  - README 增加提示词文档入口
- 验证：pytest/ruff/codespell/PyCharm 检查通过
- 下一步：提交并 push；之后按文档先做 maid/wave 8 帧试点
