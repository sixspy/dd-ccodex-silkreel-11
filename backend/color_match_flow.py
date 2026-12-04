"""色丝批号与对色单（silkreel-11）。"""
from __future__ import annotations

from datetime import datetime, timezone

from backend import store
from backend.policy import PolicyError


def list_batches(conn) -> list[dict]:
    return store.fetchall(conn, "SELECT * FROM color_silk_batches ORDER BY id DESC")


def list_orders(conn) -> list[dict]:
    return store.fetchall(
        conn,
        """
        SELECT o.*, b.batch_code, b.shade
        FROM color_match_orders o
        JOIN color_silk_batches b ON b.id=o.batch_id
        ORDER BY o.id DESC
        """,
    )


def get_order(conn, order_id: int) -> dict | None:
    return store.fetchone(conn, "SELECT * FROM color_match_orders WHERE id=?", (order_id,))


def create_batch(
    conn, *, batch_code: str, shade: str, note: str, actor: str
) -> dict:
    now = datetime.now(timezone.utc).isoformat()
    try:
        conn.execute(
            """INSERT INTO color_silk_batches(batch_code, shade, note, created_at)
               VALUES (?,?,?,?)""",
            (batch_code, shade, note, now),
        )
    except Exception as exc:
        raise PolicyError(f"色丝批号重复或非法：{exc}") from exc
    bid = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
    store.write_journal(conn, actor, "color.batch", f"batch:{bid}", {"batch_code": batch_code})
    conn.commit()
    return store.fetchone(conn, "SELECT * FROM color_silk_batches WHERE id=?", (bid,))


def create_order(
    conn, *, order_code: str, batch_id: int, color_std: str, note: str, actor: str
) -> dict:
    batch = store.fetchone(conn, "SELECT * FROM color_silk_batches WHERE id=?", (batch_id,))
    if not batch:
        raise LookupError("色丝批号不存在")
    now = datetime.now(timezone.utc).isoformat()
    try:
        conn.execute(
            """INSERT INTO color_match_orders(
                 order_code, batch_id, color_std, matched, verdict, operator, note, created_at)
               VALUES (?,?,?,0,'待对色',?,?,?)""",
            (order_code, batch_id, color_std, actor, note, now),
        )
    except Exception as exc:
        raise PolicyError(f"对色单号重复或非法：{exc}") from exc
    oid = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
    store.write_journal(
        conn, actor, "color.order", f"order:{oid}", {"order_code": order_code}
    )
    conn.commit()
    return get_order(conn, oid)


def match_order(conn, order_id: int, *, verdict: str, actor: str) -> dict:
    order = get_order(conn, order_id)
    if not order:
        raise LookupError("对色单不存在")
    if order["matched"]:
        raise PolicyError("对色单已对色")
    now = datetime.now(timezone.utc).isoformat()
    conn.execute(
        "UPDATE color_match_orders SET matched=1, verdict=?, matched_at=?, operator=? WHERE id=?",
        (verdict or "对色齐套", now, actor, order_id),
    )
    store.write_journal(
        conn, actor, "color.match", f"order:{order_id}", {"verdict": verdict}
    )
    conn.commit()
    return get_order(conn, order_id)


def order_matched(conn, order_id: int) -> bool:
    order = get_order(conn, order_id)
    return bool(order and order["matched"])


def assert_matched_for_batch(conn, *, batch_id: int, match_order_id: int | None) -> dict:
    """对色齐套闸：缺单禁拼、跨批禁拼、未对色禁拼。"""
    if match_order_id is None:
        raise PolicyError("缺对色单，禁止拼筒")
    order = get_order(conn, match_order_id)
    if not order:
        raise PolicyError("对色单不存在，禁止拼筒")
    if order["batch_id"] != batch_id:
        raise PolicyError("对色单不属于本批，禁止拼筒（子班只核本批对色单）")
    if not order["matched"]:
        raise PolicyError("色丝批号未对色，禁止拼筒")
    return order


def color_board(conn) -> dict:
    batches = list_batches(conn)
    orders = list_orders(conn)
    matched = sum(1 for o in orders if o["matched"])
    return {
        "batch_total": len(batches),
        "order_total": len(orders),
        "matched": matched,
        "pending": len(orders) - matched,
        "batches": batches[:40],
        "orders": orders[:40],
    }


def get_batch(conn, batch_id: int) -> dict | None:
    return store.fetchone(conn, "SELECT * FROM color_silk_batches WHERE id=?", (batch_id,))
