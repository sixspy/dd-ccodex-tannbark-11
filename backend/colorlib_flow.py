"""色库页 · 色牢度标准库与色卡（tannbark-11）。

色牢度评级口径写死在本模块（演示口径，参照 GB/T 3920 / 3921 / 3922 / 8427 的
1–5 级评级习惯）：齐套 = 六项必测项全部有读数且每项达到该项最低等级线。
报告结论等级取六项最低评级（3.5 记为 3-4 级，4.5 记为 4-5 级）。
"""
from __future__ import annotations

from typing import Any

# 争用键（与 mutex.LABEL_LOCK_KEY 同一字面量，集中在此处供色库/文档引用）
LABEL_LOCK_KEY = "报告贴签锁"

# 报告齐套闸口令（交接簿对照栏登记）
GATE_COMMAND = "FASTNESS_GATE"
# 正式等级签口令（甲路径）
OFFICIAL_LABEL_COMMAND = "LABEL_OFFICIAL"
# 影子等级匣口令（乙路径，仅对照留档，本班不接线、不并用）
SHADOW_BOX_COMMAND = "GRADE_SHADOW_BOX"

# 六项必测色牢度项；min_grade 为该项放行最低评级
STANDARDS: list[dict[str, Any]] = [
    {
        "code": "CF-RUB-DRY",
        "name": "耐摩擦色牢度·干摩擦",
        "method": "GB/T 3920 干摩",
        "min_grade": 4.0,
        "required": True,
        "note": "干擦沾色，高档革要求不低于 4 级",
    },
    {
        "code": "CF-RUB-WET",
        "name": "耐摩擦色牢度·湿摩擦",
        "method": "GB/T 3920 湿摩",
        "min_grade": 3.0,
        "required": True,
        "note": "湿擦易掉色，最低 3 级",
    },
    {
        "code": "CF-WASH",
        "name": "耐水洗色牢度",
        "method": "GB/T 3921",
        "min_grade": 3.0,
        "required": True,
        "note": "水洗沾色与变色，最低 3 级",
    },
    {
        "code": "CF-PERSP-ACID",
        "name": "耐汗渍色牢度·酸液",
        "method": "GB/T 3922 酸",
        "min_grade": 3.0,
        "required": True,
        "note": "酸性汗液浸渍，最低 3 级",
    },
    {
        "code": "CF-PERSP-ALK",
        "name": "耐汗渍色牢度·碱液",
        "method": "GB/T 3922 碱",
        "min_grade": 3.0,
        "required": True,
        "note": "碱性汗液浸渍，最低 3 级",
    },
    {
        "code": "CF-LIGHT",
        "name": "耐光色牢度",
        "method": "GB/T 8427",
        "min_grade": 3.0,
        "required": True,
        "note": "日晒变色，最低 3 级",
    },
]

GRADE_BANDS: list[dict[str, str]] = [
    {"grade": "1", "label": "1 级", "desc": "严重掉色/变色，禁贴正式等级签"},
    {"grade": "2", "label": "2 级", "desc": "明显沾色，须返工复染"},
    {"grade": "3", "label": "3 级", "desc": "基础合格线（湿摩/水洗/汗渍/耐光下限）"},
    {"grade": "3-4", "label": "3-4 级", "desc": "半级过渡，多数服装革可接受"},
    {"grade": "4", "label": "4 级", "desc": "良好，干摩等关键项达标"},
    {"grade": "4-5", "label": "4-5 级", "desc": "优良，高端箱包/鞋面"},
    {"grade": "5", "label": "5 级", "desc": "最优，几乎无沾色"},
]

# 色卡（色库页）；color_code 被色牢度报告引用
COLOR_CARDS: list[dict[str, str]] = [
    {"code": "CL-INDIGO-01", "name": "靛蓝", "species": "黄牛皮", "use": "高端箱包",
     "fastness_req": "干摩≥4 / 湿摩≥3 / 其余≥3", "note": "栲胶+靛蓝复染"},
    {"code": "CL-CHESTNUT-02", "name": "栗棕", "species": "黄牛皮", "use": "鞋面革",
     "fastness_req": "干摩≥4 / 湿摩≥3", "note": "铬鞣栗棕"},
    {"code": "CL-BLACK-03", "name": "炭黑", "species": "猪皮", "use": "劳保鞋",
     "fastness_req": "干摩≥4 / 耐光≥3", "note": "工业黑，耐磨优先"},
    {"code": "CL-CREAM-04", "name": "米白", "species": "绵羊皮", "use": "服装粒面",
     "fastness_req": "水洗≥3 / 汗渍≥3", "note": "浅色胚革，防黄变"},
]

_STANDARD_BY_CODE = {s["code"]: s for s in STANDARDS}


def list_library() -> dict[str, Any]:
    return {
        "standards": STANDARDS,
        "required_codes": [s["code"] for s in STANDARDS if s["required"]],
        "grade_bands": GRADE_BANDS,
        "colors": COLOR_CARDS,
        "lock_key": LABEL_LOCK_KEY,
        "gate_command": GATE_COMMAND,
        "official_command": OFFICIAL_LABEL_COMMAND,
        "shadow_command": SHADOW_BOX_COMMAND,
    }


def get_standard(item_code: str) -> dict[str, Any] | None:
    return _STANDARD_BY_CODE.get((item_code or "").strip())


def format_grade(value: float) -> str:
    """把评级数值格式化为车间等级记法：4.0→'4'，3.5→'3-4'，4.5→'4-5'。"""
    x = round(float(value), 2)
    whole = int(x)
    if abs(x - whole) < 1e-9:
        return str(whole)
    return f"{whole}-{whole + 1}"


def evaluate(items: list[dict[str, Any]]) -> dict[str, Any]:
    """齐套评定。

    items: 每项至少含 item_code / grade_value。
    返回 {complete, missing:[codes], failed:[{code,grade,min_grade}],
          min_grade, concluded_grade, pass_count}。
    齐套口径写死：六项必测项缺一不可，且每项读数 ≥ 该项 min_grade。
    """
    by_code: dict[str, float] = {}
    for it in items:
        code = (it.get("item_code") or "").strip()
        if code:
            by_code[code] = float(it["grade_value"])

    missing: list[str] = []
    failed: list[dict[str, Any]] = []
    grades: list[float] = []
    for std in STANDARDS:
        code = std["code"]
        if code not in by_code:
            missing.append(code)
            continue
        grade = by_code[code]
        grades.append(grade)
        if grade < float(std["min_grade"]):
            failed.append(
                {"code": code, "name": std["name"], "grade": grade,
                 "min_grade": std["min_grade"]}
            )

    complete = not missing and not failed and len(grades) == len(STANDARDS)
    min_grade = min(grades) if grades else 0.0
    return {
        "complete": complete,
        "missing": missing,
        "failed": failed,
        "min_grade": min_grade,
        "concluded_grade": format_grade(min_grade) if grades else "",
        "pass_count": len(grades) - len(failed),
        "recorded_count": len(grades),
        "required_count": len(STANDARDS),
    }
