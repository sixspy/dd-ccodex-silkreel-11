"""缫丝写口互斥。"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import HTTPException

from backend import store


def acquire(conn, lock_name: str, actor: str, ttl_seconds: int = 120) -> dict:
    now = datetime.now(timezone.utc)
    now_iso = now.isoformat()
    expires = (now + timedelta(seconds=ttl_seconds)).isoformat()
    # 单条 UPSERT 原子抢锁：仅当无持锁人、或原锁已过期时才落新持有行。
    cur = conn.execute(
        """
        INSERT INTO mutex_holders(lock_name, holder, generation, expires_at)
        VALUES (?,?,1,?)
        ON CONFLICT(lock_name) DO UPDATE SET
          holder=excluded.holder,
          generation=mutex_holders.generation+1,
          expires_at=excluded.expires_at
        WHERE mutex_holders.expires_at <= ?
        """,
        (lock_name, actor, expires, now_iso),
    )
    if cur.rowcount == 0:
        conn.execute(
            "INSERT INTO mutex_traces(lock_name, actor, outcome, created_at) VALUES (?,?,?,?)",
            (lock_name, actor, "lost", now_iso),
        )
        conn.commit()
        raise HTTPException(status_code=409, detail="互斥锁被占用")
    row = conn.execute(
        "SELECT generation, expires_at FROM mutex_holders WHERE lock_name=?", (lock_name,)
    ).fetchone()
    gen = int(row["generation"])
    expires_at = row["expires_at"]
    conn.execute(
        "INSERT INTO mutex_traces(lock_name, actor, outcome, created_at) VALUES (?,?,?,?)",
        (lock_name, actor, "won", now_iso),
    )
    conn.commit()
    return {"lock_name": lock_name, "holder": actor, "generation": gen, "expires_at": expires_at}


def release(conn, lock_name: str, actor: str) -> dict:
    held = store.fetchone(conn, "SELECT * FROM mutex_holders WHERE lock_name=?", (lock_name,))
    if not held:
        return {"ok": True}
    if held["holder"] != actor:
        raise HTTPException(status_code=403, detail="非持锁人")
    conn.execute("DELETE FROM mutex_holders WHERE lock_name=?", (lock_name,))
    conn.commit()
    return {"ok": True}


def require_holder(conn, lock_name: str, actor: str) -> dict:
    held = store.fetchone(conn, "SELECT * FROM mutex_holders WHERE lock_name=?", (lock_name,))
    if not held or held["holder"] != actor:
        raise HTTPException(status_code=409, detail="未持锁不得写正式行")
    return held


def list_state(conn) -> dict:
    return {
        "holders": store.fetchall(conn, "SELECT * FROM mutex_holders"),
        "traces": store.fetchall(
            conn, "SELECT * FROM mutex_traces ORDER BY id DESC LIMIT 80"
        ),
    }