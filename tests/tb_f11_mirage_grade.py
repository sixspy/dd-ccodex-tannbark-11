"""tannbark-11 · 乙症状分栏：等级页不得把「无报告」刷成可贴假绿。

题目要求甲/乙症状必须分栏：
  甲「无报告仍增正式等级签」        → tests/tb_f11_fastness.py（落库事务边界）
  乙「等级页把无报告刷成可贴假绿」  → 本文件（等级页/看板读模型真实性）

本班落库口径择甲（事务齐套闸），乙路径「影子等级匣 + 原子迁入」仅在交接簿
对照栏留档口令、不接线、不两路并用。因此本文件守的是：
等级页所有「可贴/绿色/按钮可用」状态只能来自服务端报告齐套闸结果
（/api/grade/board 的 can_label/gate_reason），
绝不能由皮级提示、批次状态等客户端旧线索刷出假绿。

红阶段等级页/看板尚不存在，本文件必须红；实现后全绿。
"""
from __future__ import annotations

from pathlib import Path

import pytest

from conftest import (  # type: ignore
    accident_scene,
    client,
    create_issued_report,
    login,
)

ROOT = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.tb_f11


def test_b01_board_reportless_target_is_blocked_not_fake_green(client, accident_scene):
    """乙核心：事故夹具现场（批次 TAN-241120 无报告）在等级看板必须是禁贴红态。"""
    h = login(client)
    r = client.get("/api/grade/board", headers=h)
    assert r.status_code == 200, r.text
    rows = r.json()["items"]
    assert rows, "等级看板必须列出闭合批次目标"

    target = next((x for x in rows if x["batch_id"] == accident_scene["batch_id"]), None)
    assert target is not None, "事故批次必须出现在等级页看板"
    assert target["can_label"] is False
    assert target["label"] is None
    assert target["gate"] == "REPORT_MISSING"
    assert "色牢度报告未出" in target["gate_reason"]

    # 全板不变量：凡没有「已出且齐套」报告的行，一律不得 can_label=True（无假绿）
    for row in rows:
        gate_ok = row.get("report_status") == "已出" and int(row.get("complete") or 0) == 1
        if not gate_ok or row.get("label"):
            assert row["can_label"] is False, f"行 {row} 被刷成可贴假绿"


def test_b02_board_draft_report_is_not_fake_green_even_if_items_full(client, accident_scene):
    """报告录满但未签发（草稿）：等级页仍须红态，不得显示可贴。"""
    h = login(client)
    report_no = "FR-B-MIR-DRAFT"
    r = client.post(
        "/api/fastness/reports",
        headers=h,
        json={
            "report_no": report_no,
            "batch_id": accident_scene["batch_id"],
            "sample_no": "SMP-MIR",
            "color_code": "CL-CREAM-04",
        },
    )
    assert r.status_code == 200, r.text
    for code, grade in [
        ("CF-RUB-DRY", 4.5),
        ("CF-RUB-WET", 4.0),
        ("CF-WASH", 4.0),
        ("CF-PERSP-ACID", 4.0),
        ("CF-PERSP-ALK", 3.5),
        ("CF-LIGHT", 4.0),
    ]:
        assert client.post(
            f"/api/fastness/reports/{report_no}/items",
            headers=h,
            json={"item_code": code, "grade_value": grade},
        ).status_code == 200

    board = client.get("/api/grade/board", headers=h).json()["items"]
    row = next(x for x in board if x.get("report_no") == report_no)
    assert row["report_status"] == "草稿"
    assert row["can_label"] is False
    assert row["gate"] in ("REPORT_DRAFT", "REPORT_INCOMPLETE")
    assert "色牢度报告未出" in row["gate_reason"]


def test_b03_grade_page_asset_binds_button_to_server_gate(client):
    """等级页前端契约：按钮禁用/绿态绑定服务端 can_label，渲染 gate_reason。"""
    r = client.get("/assets/js/views/grade.js")
    assert r.status_code == 200, r.text
    js = r.text
    assert "can_label" in js
    assert "gate_reason" in js
    assert ":disabled" in js and "can_label" in js
    assert "/api/grade/board" in js or "gradeBoard" in js
    # 禁止用皮级提示等旧字段在客户端推算「可贴」
    assert "grade_hint" not in js
    assert "gradeHint" not in js


def test_b04_report_page_asset_exists_and_uses_gate_endpoints(client):
    """报告页（页序起手页）资产存在且调用报告服务端点。"""
    r = client.get("/assets/js/views/fastness.js")
    assert r.status_code == 200, r.text
    js = r.text
    assert "/api/fastness/reports" in js or "fastnessReports" in js
    assert "issue" in js  # 齐套签发动作
    assert "齐套" in js or "签发" in js


def test_b05_index_registers_three_pages_and_nav_order_report_before_grade(client):
    """五页之三新页挂壳；导航/挂载顺序报告页在等级页之前（页序：报告起手再核等级）。"""
    idx = client.get("/").text
    assert "/assets/js/views/fastness.js" in idx
    assert "/assets/js/views/grade.js" in idx
    assert "/assets/js/views/colorlib.js" in idx

    appjs = client.get("/assets/js/app.js").text
    i_fast = appjs.find('id: "fastness"')
    i_grade = appjs.find('id: "grade"')
    i_color = appjs.find('id: "colorlib"')
    assert i_fast != -1 and i_grade != -1 and i_color != -1
    assert i_fast < i_grade < i_color, "页序须按报告页起手 → 等级页 → 色库页"
    # 组件注册与模板分支
    assert "ViewFastness" in appjs and "ViewGrade" in appjs and "ViewColorLib" in appjs
    assert "page==='fastness'" in appjs or "page === 'fastness'" in appjs
    assert "page==='grade'" in appjs or "page === 'grade'" in appjs


def test_b06_colorlib_page_and_api_present(client):
    """色库页：色牢度标准库 API 与页面资产齐备（六项必测项 + 等级带 + 色卡）。"""
    h = login(client)
    r = client.get("/api/colorlib", headers=h)
    assert r.status_code == 200, r.text
    data = r.json()
    codes = {s["code"] for s in data["standards"]}
    for required in ("CF-RUB-DRY", "CF-RUB-WET", "CF-WASH", "CF-PERSP-ACID", "CF-PERSP-ALK", "CF-LIGHT"):
        assert required in codes
    assert len(data["grade_bands"]) >= 5
    assert len(data["colors"]) >= 1

    page = client.get("/assets/js/views/colorlib.js")
    assert page.status_code == 200
    assert "色库" in page.text and "standards" in page.text


def test_b07_issued_report_turns_board_labelable_then_official_tag(client, accident_scene):
    """同一条真实链路在等级页的呈现：齐套已出 → can_label 真；贴签后显示正式签且不再可贴。"""
    h = login(client)
    report_no = "FR-B-MIR-OK"
    create_issued_report(client, h, report_no=report_no)

    board = client.get("/api/grade/board", headers=h).json()["items"]
    row = next(x for x in board if x.get("report_no") == report_no)
    assert row["gate"] == "OK"
    assert row["can_label"] is True
    assert row["label"] is None

    attached = client.post("/api/grade/labels", headers=h, json={"report_no": report_no})
    assert attached.status_code == 200, attached.text

    board2 = client.get("/api/grade/board", headers=h).json()["items"]
    row2 = next(x for x in board2 if x.get("report_no") == report_no)
    assert row2["can_label"] is False
    assert row2["gate"] == "LABELED"
    assert row2["label"] is not None
    assert row2["label"]["report_no"] == report_no
    assert row2["label"]["label_state"] == "正式"


def test_b08_chosen_path_a_forbids_shadow_box_write_routes(client):
    """择甲不二用：应用不得注册影子等级匣写入/迁入路由（乙仅留档于交接簿对照栏）。"""
    from app import app

    paths = {getattr(route, "path", "") for route in app.routes}
    assert not any("shadow" in p or "box" in p for p in paths), f"发现影子匣路由，违反择一：{paths}"

    h = login(client)
    for probe in ("/api/grade/shadow", "/api/grade/shadow/promote", "/api/grade/box/promote"):
        resp = client.post(probe, headers=h, json={"report_no": "FR-B-MIR-OK"})
        assert resp.status_code == 404, f"乙路径写入口 {probe} 不应存在"


def test_b09_handover_book_records_incident_lock_key_and_two_columns(client):
    """交接簿（应用内手册数据 + 仓内抄本）必须另抄事故、争用键与甲乙对照口令。"""
    h = login(client)
    r = client.get("/api/handbook", headers=h)
    assert r.status_code == 200, r.text
    f11 = r.json()["data"].get("tb_f11")
    assert f11 is not None, "手册/交接簿数据缺少 tannbark-11 专抄段"
    assert f11["ticket"] == "tannbark-11"
    assert "无报告却贴等级签" in f11["incident"]
    assert f11["lock_key"] == "报告贴签锁"
    assert f11["chosen_path"] == "甲"
    cols = {c["col"]: c for c in f11["columns"]}
    assert any("甲" in k for k in cols) and any("乙" in k for k in cols)
    commands = {c["口令"]: c for c in f11["commands"]}
    assert "FASTNESS_GATE" in commands
    assert "LABEL_OFFICIAL" in commands
    assert "GRADE_SHADOW_BOX" in commands

    book = ROOT / "HANDOVER_tb_f11.md"
    assert book.is_file(), "交接簿须另抄为 HANDOVER_tb_f11.md"
    text = book.read_text(encoding="utf-8")
    assert "tannbark-11" in text
    assert "无报告却贴等级签" in text
    assert "报告贴签锁" in text
    assert "甲" in text and "乙" in text
