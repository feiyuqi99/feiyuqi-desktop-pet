# 当前上下文状态

- 目标：性能优化、代码结构重构、CI 优化、全仓库静态检查清理。
- 已完成：
  - 绘制层从 `pet/window.py` 拆到 `pet/painting.py`（PaintingMixin），窗口只留事件/拖拽
  - 菜单构建/同步从 `pet/app.py` 拆到 `pet/menu.py`
  - 绘制热路径：缓存 QFont/心形/闪光/水滴/螺旋 QPainterPath，每帧只取一次 monotonic
  - rig 锚点/身体 pivot 在加载时缓存；`ActionPose()` 空姿态复用；帧动画总时长预计算；tick 内可见性只查一次
  - CI：pip 缓存、concurrency 取消旧运行、timeout、新增 ruff lint 步骤
  - 静态检查：修掉未使用导入/变量、E402、lines 包 `__all__`；`tools/blender` 因一次性压缩写法排除
  - 开发依赖加 `ruff==0.17.6`，`.gitignore` 加 `.ruff_cache/`，README 更新目录与验证命令
- 验证：`python -m pytest` → 272 passed；`python -m ruff check .` → All checks passed；off-screen 渲染基准约 0.18 ms（逐帧）/ 0.9–1.7 ms（rig）
- 下一步：提交并 push。
