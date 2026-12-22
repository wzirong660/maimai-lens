# -*- coding: utf-8 -*-
"""Fine-grained tag taxonomy and coarse group definitions."""

# (display name, raw metric key, group)
FINE_TAGS = [
    # interaction / trill
    ("单交互", "trill_same_hand", "交互"),
    ("双交互", "trill_cross_hand", "交互"),
    ("交互带双押", "trill_chord", "交互"),
    ("顺时针交互", "trill_cw", "交互"),
    ("逆时针交互", "trill_ccw", "交互"),
    # stairs
    ("上楼梯", "stair_up", "楼梯"),
    ("下楼梯", "stair_down", "楼梯"),
    ("折返楼梯", "stair_turnback", "楼梯"),
    ("楼梯换手", "stair_hand_switch", "楼梯"),
    # doubles
    ("单双押", "double", "双押"),
    ("双押带滑", "double_slide", "双押"),
    ("纵连", "same_pos", "双押"),
    # slides
    ("短滑", "slide_short", "滑键"),
    ("长滑", "slide_long", "滑键"),
    ("折线滑", "slide_polyline", "滑键"),
    ("画圈滑", "slide_circle", "滑键"),
    ("双向滑", "slide_multi_branch", "滑键"),
    ("蛇形滑", "slide_snake", "滑键"),
    ("横扫", "sweep_h", "滑键"),
    ("纵扫", "sweep_v", "滑键"),
    # touch
    ("触摸单点", "touch_single", "触摸"),
    ("触摸双点", "touch_double", "触摸"),
    ("触摸+滑", "touch_slide", "触摸"),
    # rhythm
    ("24分", "rhythm_24", "节奏"),
    ("32分", "rhythm_32", "节奏"),
    ("16分连打", "rhythm_16", "节奏"),
    ("Swing", "swing", "节奏"),
    ("变速", "tempo_change", "节奏"),
    ("BPM突变", "bpm_jump", "节奏"),
    # stamina
    ("峰值密度", "peak_density", "体能"),
    ("持续时间", "duration", "体能"),
    ("长条耐力", "sustain", "体能"),
    ("休息段", "rest", "体能"),
    # hands
    ("单手", "one_hand", "手"),
    ("跨手", "cross_hand", "手"),
    ("反手倾向", "backhand", "手"),
    ("换手", "hand_alt", "手"),
    ("跳跃", "jump", "手"),
]

FINE_TAG_NAMES = [t[0] for t in FINE_TAGS]
FINE_RAW_BY_TAG = {t[0]: t[1] for t in FINE_TAGS}
FINE_GROUP_BY_TAG = {t[0]: t[2] for t in FINE_TAGS}

GROUP_ORDER = ["交互", "楼梯", "双押", "滑键", "触摸", "节奏", "体能", "手"]
GROUP_WEIGHTS = {
    "交互": 1.0,
    "楼梯": 0.9,
    "双押": 1.0,
    "滑键": 0.9,
    "触摸": 1.0,
    "节奏": 0.8,
    "体能": 0.6,
    "手": 0.9,
}

# Coarse classes ("folders") used by categories.md.  Primary classes are
# derived from the fine-tag profile; they are intentionally kept simple.
COARSE_CLASS_NAMES = [
    "交互型", "楼梯型", "双押型", "扫键型", "转圈型",
    "触摸型", "滑键型", "高速型", "耐力型", "综合型",
]

# Similarity vector composition (all values 0..1 after normalisation).
VECTOR_EXTRA_NAMES = [
    "bpm_norm", "nps_norm",
    "tap_ratio", "hold_ratio", "slide_ratio", "touch_ratio", "break_ratio",
]
VECTOR_NAMES = FINE_TAG_NAMES + VECTOR_EXTRA_NAMES
VECTOR_WEIGHTS = {name: GROUP_WEIGHTS[FINE_GROUP_BY_TAG[name]] for name in FINE_TAG_NAMES}
VECTOR_WEIGHTS.update({
    "bpm_norm": 0.35,
    "nps_norm": 0.55,
    "tap_ratio": 0.55,
    "hold_ratio": 0.55,
    "slide_ratio": 0.65,
    "touch_ratio": 0.65,
    "break_ratio": 0.55,
})
