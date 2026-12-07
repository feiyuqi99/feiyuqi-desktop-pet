"""体型档位定义。

单独放一个不依赖 Qt 的小模块，让 config（读配置）和 animation（画宠物）
都能引用同一份档位表，避免两边各写一套字符串。

``k`` 是相对基准画布的倍率（= 屏幕缩放 / DISPLAY_SCALE）。按角色 460px
身高换算的可见身高写在注释里，默认「标准」落在桌宠常见的 130–170px 区间。
"""
from __future__ import annotations

PET_SIZES: dict[str, float] = {
    "mini": 0.66,  # 约 122px
    "small": 0.78,  # 约 144px
    "standard": 0.90,  # 约 166px
    "large": 1.12,  # 约 207px
}
PET_SIZE_LABELS: tuple[tuple[str, str], ...] = (
    ("mini", "迷你"),
    ("small", "小"),
    ("standard", "标准"),
    ("large", "大"),
)
DEFAULT_PET_SIZE = "standard"


def pet_scale(kind: str) -> float:
    """档位名 → 缩放倍率；未知档位回退默认。"""
    return PET_SIZES.get(kind, PET_SIZES[DEFAULT_PET_SIZE])


def pet_size_kind(value: object) -> str:
    """把配置里的任意值归一到合法档位名。"""
    return value if isinstance(value, str) and value in PET_SIZES else DEFAULT_PET_SIZE
