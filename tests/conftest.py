"""tannbark-11（色牢度报告未出禁贴正式等级签）共用测试夹具。

约定：
- 每个用例一个独立临时库（monkeypatch TANNBARK_DB），不碰 data/tannbark.db 现网库卷；
- TestClient 走完整 FastAPI 栈；
- 「无报告却贴等级签」事故世界由 accident_scene 夹具复刻：
  正式结批批次在场、色牢度报告与正式等级签均为零。
"""
from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# 色库规定的六项必测色牢度项与演示达标线（与 backend/colorlib_flow.py 对齐）
REQUIRED_ITEMS: list[tuple[str, float]] = [
    ("CF-RUB-DRY", 4.5),   # 耐摩擦·干摩擦（线 4.0）
    ("CF-RUB-WET", 4.0),   # 耐摩擦·湿摩擦（线 3.0）
    ("CF-WASH", 4.0),      # 耐水洗（线 3.0）
    ("CF-PERSP-ACID", 4.0),  # 耐汗渍·酸（线 3.0）
    ("CF-PERSP-ALK", 3.5),  # 耐汗渍·碱（线 3.0）
    ("CF-LIGHT", 4.0),     # 耐光（线 3.0）
]

ACCIDENT_BATCH_ID = 1  # 种子批次 TAN-241120：正式结批


@pytest.fixture()
def f11_db(tmp_path, monkeypatch):
    """每个用例独立的 f11 临时库，并把 app 全局连接重绑到该库。"""
    db_path = tmp_path / "tannbark_f11.db"
    monkeypatch.setenv("TANNBARK_DB", str(db_path))

    import app as app_module

    app_module._conn = None
    from backend.store import bootstrap, connect

    c = connect(db_path)
    bootstrap(c)
    c.close()
    yield db_path
    app_module._conn = None


@pytest.fixture()
def client(f11_db):
    from fastapi.testclient import TestClient

    from app import app

    with TestClient(app) as c:
        yield c


def login(client, username: str = "tanner", password: str = "bark-demo") -> dict[str, str]:
    r = client.post("/api/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text
    return {"X-Token": r.json()["token"]}


def count_table(db_path: Path, table: str, where: str = "", args: tuple[Any, ...] = ()) -> int:
    from backend.store import connect

    c = connect(db_path)
    try:
        return int(c.execute(f"SELECT COUNT(*) FROM {table} {where}", args).fetchone()[0])
    finally:
        c.close()


@pytest.fixture()
def accident_scene(f11_db):
    """夹具「无报告却贴等级签」（tannbark-11 事故现场复刻）。

    种子里 TAN-241120（id=1）已是「正式结批」，皮级提示等旧线索在场，
    但色牢度报告/检测项/正式等级签一律清零 —— 正是子班
    「色牢度报告未出却贴正式等级签」的事发状态。
    """
    from backend.store import connect

    c = connect(f11_db)
    try:
        batch = c.execute("SELECT * FROM tan_batches WHERE id=?", (ACCIDENT_BATCH_ID,)).fetchone()
        assert batch is not None, "种子批次 TAN-241120 必须存在"
        assert batch["status"] == "正式结批"
        c.execute("DELETE FROM grade_labels")
        c.execute("DELETE FROM fastness_items")
        c.execute("DELETE FROM fastness_reports")
        c.execute("DELETE FROM named_mutex_locks")
        c.commit()
        assert c.execute("SELECT COUNT(*) FROM fastness_reports").fetchone()[0] == 0
        assert c.execute("SELECT COUNT(*) FROM grade_labels").fetchone()[0] == 0
    finally:
        c.close()
    return {
        "db": f11_db,
        "batch_id": ACCIDENT_BATCH_ID,
        "batch_code": "TAN-241120",
    }


def create_issued_report(
    client,
    headers: dict[str, str],
    report_no: str = "FR-F11-OK",
    batch_id: int = ACCIDENT_BATCH_ID,
    items: list[tuple[str, float]] | None = None,
    color_code: str = "CL-INDIGO-01",
    sample_no: str = "SMP-F11",
    issue: bool = True,
) -> dict[str, Any] | None:
    """经 HTTP 构造一份（默认六项齐套且达标的）色牢度报告并可签发。"""
    r = client.post(
        "/api/fastness/reports",
        headers=headers,
        json={
            "report_no": report_no,
            "batch_id": batch_id,
            "sample_no": sample_no,
            "color_code": color_code,
            "note": "tb_f11 齐套报告夹具",
        },
    )
    assert r.status_code == 200, r.text

    for code, grade in (items if items is not None else REQUIRED_ITEMS):
        ri = client.post(
            f"/api/fastness/reports/{report_no}/items",
            headers=headers,
            json={"item_code": code, "grade_value": grade},
        )
        assert ri.status_code == 200, ri.text

    if issue:
        ri = client.post(f"/api/fastness/reports/{report_no}/issue", headers=headers, json={})
        assert ri.status_code == 200, ri.text
        return ri.json()["item"]
    return None
