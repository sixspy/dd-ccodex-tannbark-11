"""实体级互斥，防止并发结批与重复扣面积。"""
from __future__ import annotations

import sqlite3
from datetime import datetime, timezone

from backend.policy import RuleError


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


# tannbark-11 · 贴签争用键（报告贴签锁）。争用段独立，不与工艺锁混用。
LABEL_LOCK_KEY = "报告贴签锁"


class LockBusyError(RuleError):
    """具名争用键已被其他持有者占用（双请求不得双成）。"""


def acquire(conn: sqlite3.Connection, kind: str, ref_id: int, holder: str, ttl_sec: int = 900) -> None:
    kind = kind.strip()
    conn.execute(
        """
        INSERT INTO mutex_locks (kind, ref_id, holder, acquired_at)
        VALUES (?, ?, ?, ?)
        ON CONFLICT(kind, ref_id) DO UPDATE SET
          holder=excluded.holder,
          acquired_at=excluded.acquired_at
        WHERE mutex_locks.holder = excluded.holder
        """,
        (kind, ref_id, holder, _now()),
    )
    row = conn.execute(
        "SELECT holder FROM mutex_locks WHERE kind=? AND ref_id=?",
        (kind, ref_id),
    ).fetchone()
    if row and row["holder"] != holder:
        raise PermissionError(f"资源被 {row['holder']} 占用")
    conn.commit()


def release(conn: sqlite3.Connection, kind: str, ref_id: int, holder: str) -> None:
    conn.execute(
        "DELETE FROM mutex_locks WHERE kind=? AND ref_id=? AND holder=?",
        (kind, ref_id, holder),
    )
    conn.commit()


def list_locks(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute(
        "SELECT id, kind, ref_id, holder, acquired_at FROM mutex_locks ORDER BY acquired_at DESC"
    ).fetchall()
    return [dict(r) for r in rows]


# ---------------------------------------------------------------------------
# tannbark-11 · 具名争用锁（键 = 「报告贴签锁」）
# 与上面的实体锁 mutex_locks(kind, ref_id) 分开：贴签争用键是业务口令字面量，
# 直接以 lock_key 为主键，保证两个并发贴签请求在同一键上互斥。
# ---------------------------------------------------------------------------


def acquire_key(conn: sqlite3.Connection, key: str, holder: str) -> None:
    """获取具名锁；已被他人持有则抛 LockBusyError。同持有者重入幂等。"""
    key = (key or "").strip()
    holder = (holder or "").strip()
    if not key or not holder:
        raise RuleError("锁键与持有者不能为空")
    try:
        conn.execute(
            "INSERT INTO named_mutex_locks (lock_key, holder, acquired_at) VALUES (?, ?, ?)",
            (key, holder, _now()),
        )
        conn.commit()
    except sqlite3.IntegrityError:
        conn.rollback()
        row = conn.execute(
            "SELECT holder FROM named_mutex_locks WHERE lock_key=?", (key,)
        ).fetchone()
        current = row["holder"] if row else "他人"
        if current == holder:
            return  # 同持有者重入
        raise LockBusyError(f"争用键「{key}」已被 {current} 持有，贴签并发请求不得双成") from None


def release_key(conn: sqlite3.Connection, key: str, holder: str) -> None:
    conn.execute(
        "DELETE FROM named_mutex_locks WHERE lock_key=? AND holder=?",
        ((key or "").strip(), (holder or "").strip()),
    )
    conn.commit()


def list_key_locks(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute(
        "SELECT lock_key, holder, acquired_at FROM named_mutex_locks ORDER BY acquired_at"
    ).fetchall()
    return [dict(r) for r in rows]