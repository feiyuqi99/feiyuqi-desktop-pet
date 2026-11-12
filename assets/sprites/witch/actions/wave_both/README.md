# witch / wave_both 动作帧

- 4 张 512×512 整身帧，脚底对齐在 y=499，与 `assets/sprites/witch/idle.png` 同一画布契约。
- 由 LibTV（Seedream 5.5，image2image）参考 `idle.png`、`happy.png` 和本地双手姿态图生成。
- 已删除右下角 LibTV 水印、裁切到角色主体、按高度 460px 归一化并居中。
- 帧序：双手平举 → 左手低/右手高 → 双手更高 → 回到平举。
- 运行时由 `pet/actionframes.py` 读取；`wave_both` 优先使用整身帧，不再走分层手臂。
