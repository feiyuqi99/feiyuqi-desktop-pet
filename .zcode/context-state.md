# 当前上下文状态

- 目标：完成上一轮代码审查提出的全部改进，并优化菜单动作/特效与便服走路。
- 已完成：
  - 高 DPI 物理/逻辑坐标换算（support/uia）
  - 跨天/跨会话记忆记账、一次性事件 flags、days_known 计数
  - 右键菜单复用、延迟气泡 epoch 取消
  - 多屏“回到原位”、垂直甩出速度、Care 计时持久化
  - 数据目录回退与日志轮转、保存合并、启动加载优化
  - 便服走路帧清洗（预乘 alpha）、walk/march 使用逐帧动画、移动时精确计时
  - 动作特效跟随手/头锚点、雨伞/尘土/符号修正、每个动作都有 clip + effect
  - 拆分左右下垂手臂层，修复双手动作的肩部方块；全部 12 套装扮重建并检查
  - pyproject/README/CI/依赖拆分
- 验证：`python -m pytest` → 271 passed；12 套装扮 idle/wave_both 渲染检查通过
- 下一步：push（当前网络无法连接 GitHub，本地 main 已 ahead）。
