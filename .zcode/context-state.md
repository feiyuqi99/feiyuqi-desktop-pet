# 当前上下文状态

- 目标：给整身动作补画中间帧，让循环播放真正连续。
- 已完成：
  - 挥手 / 鼓掌 8 → 16 帧：相邻帧作参考补画 8 张过渡姿态（提示词固定"以图 A 为底图做最小修改"），`tools/key_action_frames.py` 抠像归一化后与原 8 帧交错；`meta.json` fps 16、loop false
  - 呼吸 8 → 24 → 48 帧：`tools/make_breathe.py --frames 48 --fps 16`，3 秒一圈
  - `pet/actions.py`：鼓掌 2.2s → 2.0s，两轮整
  - 证据：`docs/qa-evidence/action-playback-{wave,clap,breathe}.gif`（30fps 实拍窗口，已删旧对比图）
  - `docs/pet-qa-report.md` 新增"第二轮：补画中间帧"；`docs/action-frame-prompts.md` 帧数/帧率规范改为 16fps
- 验证：295 passed / 0 failed；采样覆盖 wave/clap 全部 16 索引、breathe 40 个索引
- 提交：`a386fd6`；此前 `6f47220`、`13998ea`、`5775e9e` 均未推送
- 下一步：`git push` 仍被网络阻断；若还嫌不够顺，只能继续加帧或上补间模型

