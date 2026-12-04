"""silkreel-11 争用：并发脚本 race_sr_f11_color 双请求。

断言：对色拼筒锁双成须红（同一时刻只能一方持锁/放行）。
"""
from __future__ import annotations

import threading

from fastapi.testclient import TestClient


def _race_join_pair(client_app, headers, body_a, body_b):
    """两请求同窗冲刺；返回 ((status, body)_a, (status, body)_b)。"""
    barrier = threading.Barrier(2)
    results: dict[str, tuple] = {}

    def worker(key, body):
        barrier.wait()
        try:
            with TestClient(client_app) as tc:
                r = tc.post("/api/join-ledgers", headers=headers, json=body)
                results[key] = (r.status_code, r.text)
        except Exception as exc:  # noqa: BLE001
            results[key] = ("exc", repr(exc))

    t1 = threading.Thread(target=worker, args=("a", body_a))
    t2 = threading.Thread(target=worker, args=("b", body_b))
    t1.start()
    t2.start()
    t1.join()
    t2.join()
    return results["a"], results["b"]


def test_lock_acquire_double_win_is_red(tmp_path, monkeypatch):
    """直接压测「对色拼筒锁」：两线程同窗抢锁，双成须红。

    旧实现按 holder==actor 放行，同一工号可双成；修后单条 UPSERT 原子抢占，
    至多一方 won，另一方须 409 并记 lost。
    """
    from backend import mutex, store

    db_path = tmp_path / "lock_race.db"
    monkeypatch.setenv("SILKREEL_DB", str(db_path))
    store.bootstrap(db_path)
    c1 = store.open_db(db_path)
    c2 = store.open_db(db_path)

    barrier = threading.Barrier(2)
    outcomes: dict[str, str] = {}

    def worker(key, conn):
        try:
            barrier.wait()
            mutex.acquire(conn, "对色拼筒锁", "reeler")
            outcomes[key] = "won"
        except Exception as exc:  # noqa: BLE001
            code = getattr(exc, "status_code", None)
            outcomes[key] = f"lost:{code}"

    t1 = threading.Thread(target=worker, args=("a", c1))
    t2 = threading.Thread(target=worker, args=("b", c2))
    t1.start()
    t2.start()
    t1.join()
    t2.join()

    wins = [k for k, v in outcomes.items() if v == "won"]
    assert len(wins) == 1, f"对色拼筒锁双成（红）：{outcomes}"
    lost = [v for v in outcomes.values() if v.startswith("lost")]
    assert lost and "409" in lost[0], f"落败方须 409：{outcomes}"
    c1.close()
    c2.close()


def test_concurrent_join_double_success_is_red(client, auth, color_ids):
    """同窗双正式拼筒请求不得同时 200。"""
    import app as app_mod

    body_a = {
        "join_code": "拼-争-A",
        "batch_id": color_ids["matched_batch"],
        "match_order_id": color_ids["matched_order"],
        "color_std": "藕荷-标准样",
    }
    body_b = {
        "join_code": "拼-争-B",
        "batch_id": color_ids["matched_batch"],
        "match_order_id": color_ids["matched_order"],
        "color_std": "藕荷-标准样",
    }
    (s_a, t_a), (s_b, t_b) = _race_join_pair(app_mod.app, auth, body_a, body_b)
    assert s_a != "exc" and s_b != "exc", f"并发执行异常：{s_a} {s_b}"
    wins = [s for s in (s_a, s_b) if s == 200]
    assert len(wins) == 1, f"对色拼筒锁双成（绿）：{s_a} {s_b}\n{t_a}\n{t_b}"
    body = client.get("/api/join-ledgers", headers=auth).json()
    assert len(body) == len(wins), f"正式拼筒行数与成功请求不符：{len(body)} vs {wins}"


def test_lock_release_allows_next(client, auth, color_ids):
    """争用落败方只记痕迹，不写正式行：互斥锁释放后下一单可再拼。"""
    before = len(client.get("/api/join-ledgers", headers=auth).json())
    ok = client.post(
        "/api/join-ledgers",
        headers=auth,
        json={
            "join_code": "拼-续",
            "batch_id": color_ids["matched_batch"],
            "match_order_id": color_ids["matched_order"],
            "color_std": "藕荷-标准样",
        },
    )
    assert ok.status_code == 200, ok.text
    after = len(client.get("/api/join-ledgers", headers=auth).json())
    assert after == before + 1, "互斥锁未释放，后续拼筒被永久挡住"
