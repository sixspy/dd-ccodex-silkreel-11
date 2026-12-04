"""拼筒台账（silkreel-11）。"""
from __future__ import annotations

import sqlite3
from datetime import datetime, timezone

from backend import color_match_flow, mutex, store
from backend.policy import PolicyError

JOIN_LOCK = "对色拼筒锁"
UNMATCHED_EVENT = "未对色却拼筒"


def _log_reject(
    conn,
    *,
    actor: str,
    join_code: str,
    batch_id: int,
    match_order_id: int | None,
    reason: str,
    event: str,
) -> None:
    """落败不写正式拼筒，但要另抄日志：事件与锁名一并留痕。"""
    store.write_journal(
        conn,
        actor,
        "join.reject",
        f"join:{join_code}",
        {
            "event": event,
            "reason": reason,
            "batch_id": batch_id,
            "match_order_id": match_order_id,
            "lock": JOIN_LOCK,
        },
    )
    conn.commit()


def list_ledgers(conn) -> list[dict]:
    return store.fetchall(
        conn,
        """
        SELECT j.*, b.batch_code, b.shade, o.order_code, o.matched
        FROM join_ledgers j
        JOIN color_silk_batches b ON b.id=j.batch_id
        LEFT JOIN color_match_orders o ON o.id=j.match_order_id
        ORDER BY j.id DESC
        """,
    )


def get_ledger(conn, ledger_id: int) -> dict | None:
    return store.fetchone(conn, "SELECT * FROM join_ledgers WHERE id=?", (ledger_id,))


def create_join(
    conn,
    *,
    join_code: str,
    batch_id: int,
    match_order_id: int | None,
    color_std: str,
    actor: str,
) -> dict:
    """甲路径：对色齐套闸与正式拼筒写入捆进同一数据库事务。

    闸口在事务内复核；任一步失败则回滚，正式拼筒区不增行。
    互斥锁「对色拼筒锁」用单条 UPSERT 原子抢占，双请求至多一方成功。
    """
    batch = store.fetchone(conn, "SELECT * FROM color_silk_batches WHERE id=?", (batch_id,))
    if not batch:
        raise LookupError("色丝批号不存在")

    # 先原子抢「对色拼筒锁」：双请求至多一方持锁，另一方记 lost 并 409。
    # acquire 自带提交，故必须在事务之外先完成。
    mutex.acquire(conn, JOIN_LOCK, actor)
    try:
        # 甲路径：事务内复核对色齐套闸并写正式拼筒；任一步失败则回滚不增行。
        conn.execute("BEGIN IMMEDIATE")
        try:
            try:
                order = color_match_flow.assert_matched_for_batch(
                    conn, batch_id=batch_id, match_order_id=match_order_id
                )
            except PolicyError as exc:
                conn.rollback()
                _log_reject(
                    conn,
                    actor=actor,
                    join_code=join_code,
                    batch_id=batch_id,
                    match_order_id=match_order_id,
                    reason=str(exc),
                    event=UNMATCHED_EVENT,
                )
                raise
            now = datetime.now(timezone.utc).isoformat()
            try:
                conn.execute(
                    """INSERT INTO join_ledgers(
                         join_code, batch_id, match_order_id, color_std, formal, created_at, operator)
                       VALUES (?,?,?,?,1,?,?)""",
                    (join_code, batch_id, match_order_id, color_std, now, actor),
                )
            except sqlite3.IntegrityError as exc:
                raise PolicyError(f"拼筒主键与对色单同窗冲突：{exc}") from exc
            lid = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
            store.write_journal(
                conn,
                actor,
                "join.formal",
                f"join:{lid}",
                {
                    "join_code": join_code,
                    "match_order_id": match_order_id,
                    "order_code": order["order_code"],
                    "lock": JOIN_LOCK,
                },
            )
            conn.commit()
        except BaseException:
            conn.rollback()
            raise
    finally:
        try:
            mutex.release(conn, JOIN_LOCK, actor)
        except Exception:  # noqa: BLE001
            pass
    return get_ledger(conn, lid)


def join_board(conn) -> dict:
    """拼筒页读模型：逐批核对本批对色单，未对色绝不刷成可拼。

    口径与甲路径闸口同源：只算「本批且已对色」的对色单。
    """
    batches = color_match_flow.list_batches(conn)
    orders = color_match_flow.list_orders(conn)
    ledgers = list_ledgers(conn)
    rows = []
    for b in batches:
        matched_orders = [
            o
            for o in orders
            if o["batch_id"] == b["id"] and o["matched"]
        ]
        pending_orders = [
            o
            for o in orders
            if o["batch_id"] == b["id"] and not o["matched"]
        ]
        joined = [j for j in ledgers if j["batch_id"] == b["id"]]
        joinable = bool(matched_orders)
        if matched_orders:
            status_label, tone = "可拼", "ok"
        elif pending_orders:
            status_label, tone = "未对色·禁拼", "err"
        else:
            status_label, tone = "缺对色单·禁拼", "err"
        rows.append(
            {
                "batch_id": b["id"],
                "batch_code": b["batch_code"],
                "shade": b["shade"],
                "matched_orders": len(matched_orders),
                "pending_orders": len(pending_orders),
                "join_count": len(joined),
                "joinable": joinable,
                "status_label": status_label,
                "tone": tone,
            }
        )
    return {"rows": rows}
