"""tannbark-11 · 甲路径红测：报告齐套闸与正式等级签写入捆进同一数据库事务。

题目钦定口径（择甲，不与乙并用）：
  甲路径 = 报告齐套闸 + 正式等级签写入同一事务；闸失败则正式区 grade_labels 不增行。

本文件先用夹具「无报告却贴等级签」(accident_scene) 复现事故，
再逐条断言甲口径的落库边界。红阶段这些用例必须失败（功能未建/闸口缺失），
实现后必须全绿。

分工：
  - 页面把无报告刷成「可贴假绿」的分栏断言在 tb_f11_mirage_grade.py；
  - 「报告贴签锁」双成争用在 tb_f11_race_grade.py。
三面假绿分治，本文件只守落库事务边界。
"""
from __future__ import annotations

import sqlite3

import pytest

from conftest import (  # type: ignore
    ACCIDENT_BATCH_ID,
    REQUIRED_ITEMS,
    accident_scene,
    client,
    count_table,
    create_issued_report,
    f11_db,
    login,
)

pytestmark = pytest.mark.tb_f11


def test_a01_accident_fixture_reproduces_no_report_label_scene(accident_scene):
    """夹具「无报告却贴等级签」先把事故现场摆出来：正式批在场、报告/签双零。"""
    assert accident_scene["batch_id"] == ACCIDENT_BATCH_ID
    assert accident_scene["batch_code"] == "TAN-241120"
    assert count_table(accident_scene["db"], "fastness_reports") == 0
    assert count_table(accident_scene["db"], "grade_labels") == 0


def test_a02_no_report_label_attempt_adds_no_official_row(client, accident_scene):
    """失败测甲核心：对不存在的报告号贴正式签 → 拒绝，且正式区不增行。

    红阶段若旧口径是「无报告仍增正式等级签」，本断言即红。
    """
    h = login(client)
    r = client.post(
        "/api/grade/labels",
        headers=h,
        json={"report_no": "FR-NO-REPORT-000", "note": "事故复现：无报告贴签"},
    )
    assert r.status_code == 400, r.text
    body = r.json()
    assert body["ok"] is False
    assert "色牢度报告未出" in body["error"]
    assert count_table(accident_scene["db"], "grade_labels") == 0
    assert count_table(accident_scene["db"], "fastness_reports") == 0


def test_a03_draft_report_even_with_all_items_is_not_issuable_label(client, accident_scene):
    """报告停在草稿（未签发）= 报告未出；六项录满也不得贴正式签。"""
    h = login(client)
    report_no = "FR-A-DRAFT"
    created = client.post(
        "/api/fastness/reports",
        headers=h,
        json={
            "report_no": report_no,
            "batch_id": ACCIDENT_BATCH_ID,
            "sample_no": "SMP-DRAFT",
            "color_code": "CL-INDIGO-01",
        },
    )
    assert created.status_code == 200, created.text
    for code, grade in REQUIRED_ITEMS:
        ri = client.post(
            f"/api/fastness/reports/{report_no}/items",
            headers=h,
            json={"item_code": code, "grade_value": grade},
        )
        assert ri.status_code == 200, ri.text

    r = client.post("/api/grade/labels", headers=h, json={"report_no": report_no})
    assert r.status_code == 400, r.text
    assert "色牢度报告未出" in r.json()["error"]

    detail = client.get(f"/api/fastness/reports/{report_no}", headers=h).json()["item"]
    assert detail["status"] == "草稿"
    assert int(detail["complete"]) == 0
    assert count_table(accident_scene["db"], "grade_labels") == 0


def test_a04_incomplete_report_fails_completeness_gate_at_issue(client, accident_scene):
    """报告服务端闸口：缺项/不达标不得签发；签发闸失败后等级签闸同样不放行。"""
    h = login(client)
    report_no = "FR-A-INCOMPLETE"
    r = client.post(
        "/api/fastness/reports",
        headers=h,
        json={
            "report_no": report_no,
            "batch_id": ACCIDENT_BATCH_ID,
            "sample_no": "SMP-INCOMPLETE",
            "color_code": "CL-CHESTNUT-02",
        },
    )
    assert r.status_code == 200, r.text

    # 只录两项：一项不达标（干摩擦 2.0 < 线 4.0），一项达标
    ri = client.post(
        f"/api/fastness/reports/{report_no}/items",
        headers=h,
        json={"item_code": "CF-RUB-DRY", "grade_value": 2.0},
    )
    assert ri.status_code == 200, ri.text
    ri = client.post(
        f"/api/fastness/reports/{report_no}/items",
        headers=h,
        json={"item_code": "CF-WASH", "grade_value": 4.0},
    )
    assert ri.status_code == 200, ri.text

    issue = client.post(f"/api/fastness/reports/{report_no}/issue", headers=h, json={})
    assert issue.status_code == 400, issue.text
    assert "齐套" in issue.json()["error"]

    detail = client.get(f"/api/fastness/reports/{report_no}", headers=h).json()["item"]
    assert detail["status"] == "草稿"
    assert int(detail["complete"]) == 0

    label = client.post("/api/grade/labels", headers=h, json={"report_no": report_no})
    assert label.status_code == 400
    assert "色牢度报告未出" in label.json()["error"]
    assert count_table(accident_scene["db"], "grade_labels") == 0


def test_a05_failed_gate_series_keeps_official_area_empty_and_pk_is_report_no(
    client, accident_scene
):
    """落库边界必须可断言：一串失败贴签后正式区恒为 0；且 grade_labels 主键就是报告号。"""
    h = login(client)
    for no in ("FR-A-LOST1", "FR-A-LOST2", "FR-A-LOST3"):
        r = client.post("/api/grade/labels", headers=h, json={"report_no": no})
        assert r.status_code == 400

    # 建一份草稿但不签发
    client.post(
        "/api/fastness/reports",
        headers=h,
        json={"report_no": "FR-A-DRAFT2", "batch_id": ACCIDENT_BATCH_ID, "sample_no": "S2"},
    )
    r = client.post("/api/grade/labels", headers=h, json={"report_no": "FR-A-DRAFT2"})
    assert r.status_code == 400

    assert count_table(accident_scene["db"], "grade_labels") == 0

    con = sqlite3.connect(accident_scene["db"])
    try:
        cols = {row[1]: row for row in con.execute("PRAGMA table_info(grade_labels)")}
        assert "report_no" in cols
        assert int(cols["report_no"][5]) == 1, "grade_labels.report_no 必须是主键"
        pk = [row[1] for row in con.execute("PRAGMA table_info(grade_labels)") if row[5] == 1]
        assert pk == ["report_no"], f"等级签主键必须等于报告号，实际主键列={pk}"
    finally:
        con.close()


def test_a06_complete_issued_report_bundles_gate_and_label_then_duplicate_rejected(
    client, accident_scene
):
    """甲正路：齐套已出报告 → 闸内事务写正式签成功；主键=报告号；重复贴不增第二行。"""
    h = login(client)
    report_no = "FR-A-OK-01"
    rep = create_issued_report(client, h, report_no=report_no)
    assert rep is not None
    assert rep["status"] == "已出"
    assert int(rep["complete"]) == 1
    assert rep["concluded_grade"] == "3-4"  # 六项最低 3.5 → 3-4 级

    # 报告签发本身不得预贴等级签（禁预贴）
    assert count_table(accident_scene["db"], "grade_labels") == 0

    r = client.post("/api/grade/labels", headers=h, json={"report_no": report_no})
    assert r.status_code == 200, r.text
    label = r.json()["item"]
    assert label["report_no"] == report_no
    assert label["grade_level"] == "3-4"
    assert label["label_state"] == "正式"
    assert label["lock_key"] == "报告贴签锁"
    assert count_table(accident_scene["db"], "grade_labels") == 1

    # 同报告号再贴：主键冲突/已贴闸 → 拒绝，正式区仍只有一行
    r2 = client.post("/api/grade/labels", headers=h, json={"report_no": report_no})
    assert r2.status_code == 400, r2.text
    assert count_table(accident_scene["db"], "grade_labels") == 1

    # 正式区查询能按报告号取回该签
    lst = client.get("/api/grade/labels", headers=h).json()["items"]
    assert len(lst) == 1
    assert lst[0]["report_no"] == report_no


def test_a07_viewer_role_cannot_attach_official_label(client, accident_scene):
    """只读工号口令不动（viewer/bark-demo），但只读角色无贴签写权。"""
    h = login(client, "viewer", "bark-demo")
    r = client.post(
        "/api/grade/labels",
        headers=h,
        json={"report_no": "FR-A-OK-01"},
    )
    assert r.status_code == 401


def test_a08_service_layer_gate_raises_and_rolls_back_without_row(f11_db, accident_scene):
    """服务层直调甲口径：闸失败抛 RuleError，连接回滚后正式区仍无行。"""
    from backend import policy
    from backend.store import connect
    from backend import grade_flow

    c = connect(f11_db)
    user = {"username": "tanner", "display_name": "鞣制工", "role": "工段长"}
    try:
        with pytest.raises(policy.RuleError, match="色牢度报告未出"):
            grade_flow.attach_official_label(c, user, report_no="FR-SVC-MISSING")
    finally:
        c.close()
    assert count_table(f11_db, "grade_labels") == 0


def test_a09_database_fk_forbids_orphan_label_without_report(f11_db):
    """库卷级断言：外键 + 主键共同保证不可能存在「无报告号对应的正式签」。"""
    from backend.store import connect

    c = connect(f11_db)
    try:
        c.execute("PRAGMA foreign_keys=ON")
        with pytest.raises(sqlite3.IntegrityError):
            c.execute(
                """
                INSERT INTO grade_labels
                  (report_no, batch_id, grade_level, label_state, attached_by,
                   attached_at, lock_key, note)
                VALUES (?, ?, ?, '正式', 'tanner', '2026-12-04T00:00:00+00:00',
                        '报告贴签锁', '无报告孤儿签')
                """,
                ("FR-ORPHAN-NO-REPORT", 1, "A"),
            )
        c.rollback()
    finally:
        c.close()
    assert count_table(f11_db, "grade_labels") == 0


def test_a10_overview_service_exposes_f11_gate_counts(client, accident_scene):
    """工序总览服务联改：总览数据必须带报告齐套/正式签/无报告批次/锁键口径。"""
    h = login(client)
    create_issued_report(client, h, report_no="FR-A-OV-01")
    r = client.get("/api/dashboard", headers=h)
    assert r.status_code == 200, r.text
    data = r.json()["data"]
    assert data["fastness_reports_total"] >= 1
    assert data["fastness_reports_issued"] >= 1
    assert data["official_grade_labels"] == 0  # 只签发未贴签
    assert data["label_lock_key"] == "报告贴签锁"
    assert data["f11_invariant"] == "色牢度报告未出禁贴正式等级签"
    # 事故批次 TAN-241120 已有报告后，无报告闭合批次计数应下降
    assert "reportless_closed_batches" in data
