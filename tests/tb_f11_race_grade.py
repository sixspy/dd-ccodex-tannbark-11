"""tannbark-11 · 争用段：争用键「报告贴签锁」双成必须红。

三面假绿分治之第三面（与落库事务、页面假绿分开治）：
两个并发贴签请求针对同一份已出报告，靠 named 锁「报告贴签锁」+
grade_labels 主键(report_no) 双保险，必须恰好一成；
若出现「双成」（两个 200 / 正式区两行），本文件断言即红。

覆盖三层：
  1. 锁服务原语互斥（mutex.acquire_key / release_key）；
  2. 服务层两线程各持独立连接并发贴签；
  3. HTTP 层两线程经 TestClient 并发双请求（与 race_tb_f11_grade.py 同口径）；
  4. 并发脚本 race_tb_f11_grade.py 存在且可编译、含并发双请求要素。
"""
from __future__ import annotations

import threading
from pathlib import Path

import pytest

from conftest import (  # type: ignore
    REQUIRED_ITEMS,
    accident_scene,
    client,
    count_table,
    create_issued_report,
    login,
)

ROOT = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.tb_f11


def _user():
    return {"username": "tanner", "display_name": "鞣制工", "role": "工段长"}


def test_r01_lock_key_is_exactly_report_label_lock():
    from backend import mutex

    assert mutex.LABEL_LOCK_KEY == "报告贴签锁"


def test_r02_named_lock_is_mutually_exclusive_and_releases(f11_db):
    from backend import mutex
    from backend.store import connect

    c1 = connect(f11_db)
    c2 = connect(f11_db)
    try:
        mutex.acquire_key(c1, mutex.LABEL_LOCK_KEY, "holder-A")
        with pytest.raises(mutex.LockBusyError):
            mutex.acquire_key(c2, mutex.LABEL_LOCK_KEY, "holder-B")
        # 同持有者重入不报错（幂等）
        mutex.acquire_key(c1, mutex.LABEL_LOCK_KEY, "holder-A")
        mutex.release_key(c1, mutex.LABEL_LOCK_KEY, "holder-A")
        # 释放后另一持有者可取
        mutex.acquire_key(c2, mutex.LABEL_LOCK_KEY, "holder-B")
        rows = mutex.list_key_locks(c2)
        assert any(r["lock_key"] == "报告贴签锁" and r["holder"] == "holder-B" for r in rows)
        mutex.release_key(c2, mutex.LABEL_LOCK_KEY, "holder-B")
    finally:
        c1.close()
        c2.close()


def test_r03_two_concurrent_service_labels_exactly_one_wins(f11_db, accident_scene):
    """服务层并发：两线程、两连接、屏障同时贴同一报告 → 恰一成，正式区仅一行。"""
    from backend import fastness_flow, grade_flow
    from backend.store import connect

    c0 = connect(f11_db)
    try:
        fastness_flow.create_report(
            c0, _user(),
            report_no="FR-RACE-SVC", batch_id=accident_scene["batch_id"],
            sample_no="SMP-RACE-SVC", color_code="CL-INDIGO-01",
        )
        for code, grade in REQUIRED_ITEMS:
            fastness_flow.add_item(c0, _user(), report_no="FR-RACE-SVC",
                                   item_code=code, grade_value=grade)
        rep = fastness_flow.issue_report(c0, _user(), report_no="FR-RACE-SVC")
        assert rep["status"] == "已出"
    finally:
        c0.close()

    barrier = threading.Barrier(2)
    outcomes: list[tuple[str, str]] = []
    lock = threading.Lock()

    def worker(tag: str) -> None:
        barrier.wait(timeout=10)
        c = connect(f11_db)
        try:
            try:
                lab = grade_flow.attach_official_label(c, _user(), report_no="FR-RACE-SVC")
                with lock:
                    outcomes.append(("ok", f"{tag}:{lab['report_no']}"))
            except Exception as exc:  # 争用/主键/闸口拒绝都算「未成」
                with lock:
                    outcomes.append(("err", f"{tag}:{type(exc).__name__}:{exc}"))
        finally:
            c.close()

    t1 = threading.Thread(target=worker, args=("A",))
    t2 = threading.Thread(target=worker, args=("B",))
    t1.start()
    t2.start()
    t1.join(timeout=30)
    t2.join(timeout=30)
    assert not t1.is_alive() and not t2.is_alive(), "并发线程超时未结束"

    oks = [o for o in outcomes if o[0] == "ok"]
    errs = [o for o in outcomes if o[0] == "err"]
    assert len(outcomes) == 2, outcomes
    assert len(oks) == 1, f"报告贴签锁双成/双败异常：{outcomes}"  # 双成则红
    assert len(errs) == 1
    assert count_table(f11_db, "grade_labels") == 1
    row = connect(f11_db).execute(
        "SELECT report_no, lock_key FROM grade_labels"
    ).fetchone()
    assert row["report_no"] == "FR-RACE-SVC"
    assert row["lock_key"] == "报告贴签锁"


def test_r04_two_concurrent_http_requests_exactly_one_success(client, accident_scene):
    """HTTP 双请求同发：一个 200，另一个必须被锁/主键闸拒（400/409），不得双成。"""
    h = login(client)
    create_issued_report(client, h, report_no="FR-RACE-HTTP")

    barrier = threading.Barrier(2)
    statuses: list[int] = []
    errors: list[str] = []
    slock = threading.Lock()

    def fire(tag: str) -> None:
        barrier.wait(timeout=10)
        try:
            r = client.post(
                "/api/grade/labels",
                headers=h,
                json={"report_no": "FR-RACE-HTTP", "note": f"并发双请求-{tag}"},
            )
            with slock:
                statuses.append(r.status_code)
                if r.status_code != 200:
                    errors.append(r.json().get("error", ""))
        except Exception as exc:  # noqa: BLE001
            with slock:
                statuses.append(0)
                errors.append(f"{type(exc).__name__}:{exc}")

    t1 = threading.Thread(target=fire, args=("A",))
    t2 = threading.Thread(target=fire, args=("B",))
    t1.start()
    t2.start()
    t1.join(timeout=30)
    t2.join(timeout=30)

    assert len(statuses) == 2, statuses
    successes = [s for s in statuses if s == 200]
    assert len(successes) == 1, f"报告贴签锁双成（两个 200）必须红：statuses={statuses} errors={errors}"
    rejected = [s for s in statuses if s != 200]
    assert all(s in (400, 409) for s in rejected), f"败方应为业务冲突 400/409：{statuses}"
    assert count_table(accident_scene["db"], "grade_labels") == 1


def test_r05_race_script_exists_compiles_and_encodes_double_request():
    """并发双请求脚本 race_tb_f11_grade.py 必须就位且自带并发双请求与裁决口径。"""
    p = ROOT / "race_tb_f11_grade.py"
    assert p.is_file(), "缺少并发双请求脚本 race_tb_f11_grade.py"
    source = p.read_text(encoding="utf-8")
    compile(source, str(p), "exec")
    assert "Barrier" in source or "barrier" in source or "ThreadPool" in source
    assert "/api/grade/labels" in source
    assert "报告贴签锁" in source or "report_no" in source
    # 脚本须以「恰一成」为退出码裁决，而不是只要请求发出去就算过
    assert ("exactly" in source.lower() or "恰一" in source or "one_success" in source
            or "success_count" in source)
