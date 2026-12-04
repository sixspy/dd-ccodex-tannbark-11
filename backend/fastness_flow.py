"""色牢度报告服务（tannbark-11 · 报告端闸口）。

主链路：色牢度报告未出禁贴正式等级签。

报告生命周期：
  草稿（可逐项录入六项色牢度检测）→ 签发（报告齐套闸：六项必测项齐全且
  逐项达标，结论等级取最低项）→ 已出（才可被等级签服务的贴签事务引用）。

两端闸口联改：
  1. 本服务 issue_report 是「报告齐套闸」，不齐套不得签发（报告不算已出）；
  2. grade_flow.attach_official_label 在同一事务内调用 require_gate，
     报告未出/未齐套一律拒绝，正式区不增行（甲路径）。
"""
from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from typing import Any

from backend import colorlib_flow, identity, policy


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _report_dict(row: sqlite3.Row) -> dict[str, Any]:
    return dict(row)


def create_report(
    conn: sqlite3.Connection,
    user: dict,
    *,
    report_no: str,
    batch_id: int,
    sample_no: str,
    color_code: str = "",
    note: str = "",
) -> dict[str, Any]:
    report_no = policy.require_text(report_no, "色牢度报告号", max_len=64)
    sample_no = policy.require_text(sample_no, "样号", max_len=64)
    color_code = (color_code or "").strip()
    if color_code and not any(c["code"] == color_code for c in colorlib_flow.COLOR_CARDS):
        raise policy.RuleError(f"色号 {color_code} 不在色库中，请先在色库页核对")
    try:
        batch_id = int(batch_id)
    except (TypeError, ValueError) as exc:
        raise policy.RuleError("鞣制批次须为整数") from exc

    batch = conn.execute("SELECT * FROM tan_batches WHERE id=?", (batch_id,)).fetchone()
    if not batch:
        raise policy.RuleError("鞣制批次不存在")
    if "结批" not in (batch["status"] or ""):
        raise policy.RuleError("鞣制场次未结批，不能出具色牢度报告")
    if conn.execute(
        "SELECT 1 FROM fastness_reports WHERE report_no=?", (report_no,)
    ).fetchone():
        raise policy.RuleError(f"色牢度报告号重复：{report_no}")

    conn.execute(
        """
        INSERT INTO fastness_reports
          (report_no, batch_id, sample_no, color_code, concluded_grade, status,
           complete, created_by, issued_by, created_at, issued_at, note)
        VALUES (?, ?, ?, ?, '', '草稿', 0, ?, '', ?, '', ?)
        """,
        (report_no, batch_id, sample_no, color_code,
         user.get("display_name") or user.get("username") or "", _now(), note or ""),
    )
    conn.commit()
    identity.audit(conn, user.get("username", "?"), "建色牢度报告",
                   f"{report_no} 批次={batch['batch_code']} 样={sample_no}")
    return _report_dict(
        conn.execute("SELECT * FROM fastness_reports WHERE report_no=?", (report_no,)).fetchone()
    )


def add_item(
    conn: sqlite3.Connection,
    user: dict,
    *,
    report_no: str,
    item_code: str,
    grade_value: float,
    measured_at: str = "",
) -> dict[str, Any]:
    report_no = policy.require_text(report_no, "色牢度报告号", max_len=64)
    item_code = policy.require_text(item_code, "色牢度项目代码", max_len=40)
    std = colorlib_flow.get_standard(item_code)
    if not std:
        raise policy.RuleError(f"色牢度项目 {item_code} 不在色库标准中")
    try:
        grade = float(grade_value)
    except (TypeError, ValueError) as exc:
        raise policy.RuleError("评级须为数字（1–5，可半级）") from exc
    if not (1.0 <= grade <= 5.0):
        raise policy.RuleError("色牢度评级须在 1–5 级之间")

    report = conn.execute(
        "SELECT * FROM fastness_reports WHERE report_no=?", (report_no,)
    ).fetchone()
    if not report:
        raise policy.RuleError(f"色牢度报告不存在：{report_no}")
    if report["status"] == "已出":
        raise policy.RuleError(f"报告 {report_no} 已签发，检测项锁定不得改录")

    pass_flag = 1 if grade >= float(std["min_grade"]) else 0
    conn.execute(
        """
        INSERT INTO fastness_items
          (report_no, item_code, item_name, grade_value, pass_flag, measured_at)
        VALUES (?, ?, ?, ?, ?, ?)
        ON CONFLICT(report_no, item_code) DO UPDATE SET
          item_name=excluded.item_name,
          grade_value=excluded.grade_value,
          pass_flag=excluded.pass_flag,
          measured_at=excluded.measured_at
        """,
        (report_no, item_code, std["name"], grade, pass_flag, measured_at or _now()),
    )
    conn.commit()
    return dict(conn.execute(
        "SELECT * FROM fastness_items WHERE report_no=? AND item_code=?",
        (report_no, item_code),
    ).fetchone())


def list_items(conn: sqlite3.Connection, report_no: str) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT * FROM fastness_items WHERE report_no=? ORDER BY id", (report_no,)
    ).fetchall()
    return [dict(r) for r in rows]


def list_reports(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT r.*, b.batch_code,
               (SELECT COUNT(*) FROM fastness_items i WHERE i.report_no=r.report_no) AS item_count
        FROM fastness_reports r
        JOIN tan_batches b ON b.id = r.batch_id
        ORDER BY r.id DESC
        """
    ).fetchall()
    return [dict(r) for r in rows]


def report_detail(conn: sqlite3.Connection, report_no: str) -> dict[str, Any]:
    report = conn.execute(
        """
        SELECT r.*, b.batch_code, b.status AS batch_status
        FROM fastness_reports r
        JOIN tan_batches b ON b.id = r.batch_id
        WHERE r.report_no=?
        """,
        (report_no,),
    ).fetchone()
    if not report:
        raise policy.RuleError(f"色牢度报告不存在：{report_no}")
    items = list_items(conn, report_no)
    evaluation = colorlib_flow.evaluate(items)
    return {"item": dict(report), "items": items, "evaluation": evaluation}


def issue_report(
    conn: sqlite3.Connection,
    user: dict,
    *,
    report_no: str,
    note: str = "",
) -> dict[str, Any]:
    """报告齐套闸：六项必测项齐全且逐项达标，才允许把报告置为「已出」。"""
    report_no = policy.require_text(report_no, "色牢度报告号", max_len=64)
    report = conn.execute(
        "SELECT * FROM fastness_reports WHERE report_no=?", (report_no,)
    ).fetchone()
    if not report:
        raise policy.RuleError(f"色牢度报告不存在：{report_no}")
    if report["status"] == "已出":
        raise policy.RuleError(f"报告 {report_no} 已签发，请勿重复签发")

    items = list_items(conn, report_no)
    ev = colorlib_flow.evaluate(items)
    if not ev["complete"]:
        problems: list[str] = []
        if ev["missing"]:
            names = [
                f"{c}({colorlib_flow.get_standard(c)['name']})"
                for c in ev["missing"] if colorlib_flow.get_standard(c)
            ]
            problems.append("缺项：" + "、".join(names))
        if ev["failed"]:
            problems.append(
                "不达标：" + "、".join(
                    f"{f['code']} {f['grade']}级<线{f['min_grade']}级" for f in ev["failed"]
                )
            )
        raise policy.RuleError(
            f"报告齐套闸未过（{ev['recorded_count']}/{ev['required_count']} 项）："
            + "；".join(problems)
            + "。色牢度报告未出，禁贴正式等级签。"
        )

    now = _now()
    conn.execute(
        """
        UPDATE fastness_reports
        SET status='已出', complete=1, concluded_grade=?, issued_by=?, issued_at=?, note=?
        WHERE report_no=?
        """,
        (ev["concluded_grade"], user.get("display_name") or user.get("username") or "",
         now, note or report["note"] or "", report_no),
    )
    conn.commit()
    identity.audit(
        conn, user.get("username", "?"), "签发色牢度报告",
        f"{report_no} 结论={ev['concluded_grade']} 齐套六项",
    )
    return dict(conn.execute(
        "SELECT * FROM fastness_reports WHERE report_no=?", (report_no,)
    ).fetchone())


def require_gate(conn: sqlite3.Connection, report_no: str) -> sqlite3.Row:
    """等级签服务的报告端闸口：返回已出齐套报告行，否则抛 RuleError。

    错误文案必须含「色牢度报告未出」，供等级页/交接簿与测试断言同一口径。
    """
    report_no = (report_no or "").strip()
    report = conn.execute(
        "SELECT * FROM fastness_reports WHERE report_no=?", (report_no,)
    ).fetchone()
    if not report:
        raise policy.RuleError(
            f"色牢度报告未出：报告号 {report_no or '(空)'} 不存在，禁贴正式等级签"
        )
    if report["status"] != "已出" or int(report["complete"] or 0) != 1:
        raise policy.RuleError(
            f"色牢度报告未出：{report_no} 当前状态={report['status']}、"
            f"齐套标志={report['complete']}，报告齐套闸未过，禁贴正式等级签"
        )
    return report


def counts(conn: sqlite3.Connection) -> dict[str, int]:
    def one(sql: str) -> int:
        return int(conn.execute(sql).fetchone()[0])

    return {
        "fastness_reports_total": one("SELECT COUNT(*) FROM fastness_reports"),
        "fastness_reports_issued": one(
            "SELECT COUNT(*) FROM fastness_reports WHERE status='已出' AND complete=1"
        ),
        "fastness_reports_draft": one(
            "SELECT COUNT(*) FROM fastness_reports WHERE status='草稿'"
        ),
    }
