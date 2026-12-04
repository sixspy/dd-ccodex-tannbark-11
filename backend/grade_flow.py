"""等级签服务（tannbark-11 · 等级签端闸口 · 甲路径）。

落库正确性口径（择甲，不与乙并用）：
  报告齐套闸（fastness_flow.require_gate）与正式等级签写入
  （INSERT grade_labels，主键 = 已出报告号）捆进同一个数据库事务；
  闸失败/重复贴/锁争用 → 回滚或拒绝，正式区 grade_labels 不增行。

争用段独立：贴签关键区先取具名锁「报告贴签锁」(mutex.acquire_key)，
配合 grade_labels 主键(report_no) 与 SQLite 唯一约束，保证并发双请求恰一成。

乙路径（影子等级匣 → 服务端原子迁入）本班不接线，仅在交接簿对照栏留口令
GRADE_SHADOW_BOX 备查；本模块不存在影子匣写入口。
"""
from __future__ import annotations

import secrets
import sqlite3
from datetime import datetime, timezone
from typing import Any

from backend import fastness_flow, identity, mutex, policy


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def list_labels(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT l.*, b.batch_code
        FROM grade_labels l
        JOIN tan_batches b ON b.id = l.batch_id
        ORDER BY l.attached_at DESC, l.report_no DESC
        """
    ).fetchall()
    return [dict(r) for r in rows]


def attach_official_label(
    conn: sqlite3.Connection,
    user: dict,
    *,
    report_no: str,
    note: str = "",
) -> dict[str, Any]:
    """甲路径贴正式等级签。

    边界可断言：任何拒绝路径都不会在 grade_labels 留下新行。
    """
    report_no = policy.require_text(report_no, "色牢度报告号", max_len=64)
    # 持有者每次尝试唯一，避免同一工号并发时被误判为重入
    holder = f"{user.get('username', '?')}#{secrets.token_hex(4)}"

    mutex.acquire_key(conn, mutex.LABEL_LOCK_KEY, holder)
    try:
        try:
            # —— 甲口径核心：闸检查与正式签写入同一事务（with conn 成功提交/异常回滚）——
            with conn:
                report = fastness_flow.require_gate(conn, report_no)
                existed = conn.execute(
                    "SELECT report_no FROM grade_labels WHERE report_no=?",
                    (report_no,),
                ).fetchone()
                if existed:
                    # 主键即报告号：同报告已贴 = 重复贴/预贴，拒绝且不增行
                    raise policy.RuleError(
                        f"正式等级签已贴：等级签主键必须等于已出报告号 {report_no}，"
                        "禁止重复贴签或预贴"
                    )
                conn.execute(
                    """
                    INSERT INTO grade_labels
                      (report_no, batch_id, grade_level, label_state, attached_by,
                       attached_at, lock_key, note)
                    VALUES (?, ?, ?, '正式', ?, ?, ?, ?)
                    """,
                    (
                        report_no,
                        int(report["batch_id"]),
                        report["concluded_grade"],
                        user.get("display_name") or user.get("username") or "",
                        _now(),
                        mutex.LABEL_LOCK_KEY,
                        note or "",
                    ),
                )
        except Exception:
            # with conn 已回滚；这里仅确保异常继续上抛给路由（RuleError→400）
            raise

        identity.audit(
            conn,
            user.get("username", "?"),
            "贴正式等级签",
            f"报告={report_no} 等级={report['concluded_grade']} 争用键={mutex.LABEL_LOCK_KEY}",
        )
        row = conn.execute(
            "SELECT * FROM grade_labels WHERE report_no=?", (report_no,)
        ).fetchone()
        return dict(row)
    finally:
        mutex.release_key(conn, mutex.LABEL_LOCK_KEY, holder)


def _board_row_for_report(report: dict[str, Any], label: sqlite3.Row | None) -> dict[str, Any]:
    """把一份报告（及其正式签）映射为等级页看板行；can_label 只由服务端闸口决定。"""
    issued = report.get("status") == "已出" and int(report.get("complete") or 0) == 1
    labeled = label is not None
    if labeled:
        gate = "LABELED"
        reason = f"正式等级签已贴（主键=报告号 {report['report_no']}，等级 {label['grade_level']}）"
        can_label = False
    elif issued:
        gate = "OK"
        reason = f"报告已齐套签发（结论 {report.get('concluded_grade')} 级），可贴正式等级签"
        can_label = True
    elif report.get("status") == "草稿":
        gate = "REPORT_DRAFT"
        reason = (
            f"色牢度报告未出：{report['report_no']} 仍为草稿（齐套标志="
            f"{report.get('complete')}），报告齐套闸未过，禁止贴正式等级签"
        )
        can_label = False
    else:
        gate = "REPORT_NOT_ISSUED"
        reason = f"色牢度报告未出：{report['report_no']} 状态={report.get('status')}，禁贴正式等级签"
        can_label = False
    return {
        "row_kind": "report",
        "batch_id": report["batch_id"],
        "batch_code": report.get("batch_code", ""),
        "batch_status": report.get("batch_status", ""),
        "report_no": report["report_no"],
        "sample_no": report.get("sample_no", ""),
        "color_code": report.get("color_code", ""),
        "report_status": report.get("status"),
        "complete": int(report.get("complete") or 0),
        "concluded_grade": report.get("concluded_grade", ""),
        "gate": gate,
        "gate_reason": reason,
        "can_label": can_label,
        "label": dict(label) if label else None,
    }


def grade_board(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    """等级页看板：每个已结批批次 + 每份报告一行。

    防假绿口径：无报告的闭合批次生成 REPORT_MISSING 红态行；
    can_label 唯一真值来源是「报告已出且齐套且尚未贴签」。
    """
    batches = conn.execute(
        "SELECT * FROM tan_batches WHERE status LIKE '%结批%' ORDER BY id DESC"
    ).fetchall()
    reports = conn.execute(
        """
        SELECT r.*, b.batch_code, b.status AS batch_status
        FROM fastness_reports r
        JOIN tan_batches b ON b.id = r.batch_id
        ORDER BY r.id DESC
        """
    ).fetchall()
    labels = {
        row["report_no"]: row
        for row in conn.execute("SELECT * FROM grade_labels").fetchall()
    }

    rows: list[dict[str, Any]] = []
    reported_batch_ids: set[int] = set()
    for rep in reports:
        reported_batch_ids.add(int(rep["batch_id"]))
        rows.append(_board_row_for_report(dict(rep), labels.get(rep["report_no"])))

    for b in batches:
        if int(b["id"]) in reported_batch_ids:
            continue
        rows.append({
            "row_kind": "batch_without_report",
            "batch_id": int(b["id"]),
            "batch_code": b["batch_code"],
            "batch_status": b["status"],
            "report_no": None,
            "sample_no": "",
            "color_code": "",
            "report_status": None,
            "complete": 0,
            "concluded_grade": "",
            "gate": "REPORT_MISSING",
            "gate_reason": (
                f"色牢度报告未出：批次 {b['batch_code']} 没有任何色牢度报告，"
                "禁止贴正式等级签（不得依据皮级提示等旧线索刷绿）"
            ),
            "can_label": False,
            "label": None,
        })

    # 排序：可贴/红态在前便于工段长核对，同组按批次倒序
    rank = {"OK": 0, "REPORT_DRAFT": 1, "REPORT_NOT_ISSUED": 1,
            "REPORT_MISSING": 2, "LABELED": 3}
    rows.sort(key=lambda r: (rank.get(r["gate"], 9), -int(r["batch_id"])))
    return rows


def label_count(conn: sqlite3.Connection) -> int:
    return int(conn.execute("SELECT COUNT(*) FROM grade_labels").fetchone()[0])
