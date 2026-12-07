# 当前上下文状态

- 目标：修掉整身动作播放"一块一块"（像幻灯片）的问题。
- 已完成：
  - `pet/actionframes.py` 重写为 `sample()`：读 `meta.json` 的 `fps` 取帧；`loop=true` 循环、一次性动作跑整数轮后停末帧；新增帧尾交叉混合（`BLEND_TAIL=0.40`、`BLEND_MAX=0.35`）；`pixmap()` 保留旧语义
  - `pet/painting.py` 动作分支改画两帧（当前帧 + `fade*mix` 的下一帧）
  - `pet/app.py` 动作期间 tick 33ms → 16ms（`ACTION_TICK_MS`），播完回落
  - `tools/make_breathe.py` 增加 `--frames`，呼吸重制为 24 帧 @8fps；breathe 时长 3.0s
  - `tests/test_actionframes.py` 2 → 7 条用例
  - `docs/pet-qa-report.md` 增加"动作流畅度修复"小节，README 同步 24 帧/fps 描述
  - 证据：`docs/qa-evidence/action-motion-{wave,breathe}.gif`（左旧右新，30fps 实时）
- 验证：`QT_QPA_PLATFORM=offscreen pytest tests` → 295 passed / 0 failed（JUnit 计数）
- 取证注意：旧/新版必须分进程渲染，同一进程里先放挥手会让手臂弹簧残影污染呼吸首帧
- 提交：`6f47220`（修复）、`13998ea`（GIF 重压）；`5775e9e`（体型四档）仍未推送
- 下一步：`git push` 仍被网络阻断（github.com:443 连不上），恢复网络后推；之后再评估是否要做素材级插帧
