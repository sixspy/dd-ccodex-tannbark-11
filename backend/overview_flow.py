"""工序总览服务（tannbark-11 联改）。

在既有 store.stats 母仓台账上，补色牢度报告齐套闸、正式等级签、
无报告闭合批次与「报告贴签锁」占用情况，供总览页与 /api/dashboard 使用。
"""
from __future__ import annotations

import sqlite3
from typing import Any

from backend import fastness_flow, grade_flow, mutex, store

F11_INVARIANT = "色牢度报告未出禁贴正式等级签"
CHOSEN_PATH = "甲"


def overview(conn: sqlite3.Connection) -> dict[str, Any]:
    data: dict[str, Any] = dict(store.stats(conn))
    data.update(fastness_flow.counts(conn))
    data["official_grade_labels"] = grade_flow.label_count(conn)

    # 已结批但一份色牢度报告都没有的批次 = 事故高危面（等级页红态同源）
    data["reportless_closed_batches"] = int(
        conn.execute(
            """
            SELECT COUNT(*) FROM tan_batches b
            WHERE b.status LIKE '%结批%'
              AND NOT EXISTS (SELECT 1 FROM fastness_reports r WHERE r.batch_id = b.id)
            """
        ).fetchone()[0]
    )

    data["label_lock_key"] = mutex.LABEL_LOCK_KEY
    data["label_lock_holders"] = [
        r for r in mutex.list_key_locks(conn) if r["lock_key"] == mutex.LABEL_LOCK_KEY
    ]
    data["f11_invariant"] = F11_INVARIANT
    data["f11_chosen_path"] = CHOSEN_PATH
    data["f11_commands"] = {
        "gate": "FASTNESS_GATE",
        "official": "LABEL_OFFICIAL",
        "shadow_reference": "GRADE_SHADOW_BOX",
    }
    return data
