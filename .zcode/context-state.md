# 当前上下文状态

- 目标：清理全仓库报错、警告与拼写问题。
- 已完成：
  - Pyrefly/PyCharm 的 `tuple[X, ...]` 误报：相关注解改用 `Sequence[...]`（outfits/actionclip/rig/lines.review/build_rig/clean_raw）
  - 新增 `pyrefly.toml`（basic preset，排除 tools/blender），类型检查 0 错误
  - 修复未使用变量/参数、未使用 import、COM 重复初始化、streak 计算重复、星形/闪光绘制重复
  - 静态方法化纯绘制/查询 helper；公开 `support.iter_windows`、`support.is_cloaked`、`autostart.pythonw`
  - 测试重复的 render/diff 工具移到 `tests/helpers.py`；飞行落地重复流程提取 helper
  - 删除 Blender 脚本中未使用的 `math`/`iris_light`；给仅 Blender 可解析的 import 加 noinspection
  - 全仓库 PyCharm 检查（除 tools/blender 的脚本风格弱警告外）已无报错/警告；codespell 无拼写问题
  - dev 依赖加 codespell/pyrefly，README 与 CI 增加对应检查步骤
- 验证：ruff → All checks passed；pyrefly → 0 errors；codespell → 0；pytest → 272 passed；compileall 通过
- 下一步：提交并 push。
