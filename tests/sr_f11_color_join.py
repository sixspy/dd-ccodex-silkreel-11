"""silkreel-11 甲路径：对色齐套闸与正式拼筒写入同一事务。

失败测断言：未对色仍增正式拼筒（必须红）。
"""
from __future__ import annotations


def _formal_join_count(client, auth):
    return len(client.get("/api/join-ledgers", headers=auth).json())


def _journal(client, auth):
    return client.get("/api/journal", headers=auth, params={"limit": 50}).json()


def test_accident_reproduced_unmatched_join_inflates_formal(client, auth, color_ids):
    """夹具复现事故：未对色的色丝-甲-01 不得拼筒，正式区不得增行。"""
    before = _formal_join_count(client, auth)
    r = client.post(
        "/api/join-ledgers",
        headers=auth,
        json={
            "join_code": "拼-事故复现",
            "batch_id": color_ids["unmatched_batch"],
            "match_order_id": color_ids["unmatched_order"],
            "color_std": "绛红-标准样",
        },
    )
    assert r.status_code == 400, f"未对色却拼筒被放行：{r.status_code} {r.text}"
    assert "对色" in r.json()["detail"]
    after = _formal_join_count(client, auth)
    assert after == before, "未对色拼筒不得增正式拼筒行"

    # 日志另抄：事件「未对色却拼筒」与锁「对色拼筒锁」，禁只改角标。
    entries = [e for e in _journal(client, auth) if e["verb"] == "join.reject"]
    assert entries, "落败未留痕"
    payload = entries[0]["payload"]
    assert "未对色却拼筒" in payload
    assert "对色拼筒锁" in payload


def test_accident_missing_order_join_rejected(client, auth, color_ids):
    """对色单与拼筒主键同窗，缺单禁拼。"""
    before = _formal_join_count(client, auth)
    r = client.post(
        "/api/join-ledgers",
        headers=auth,
        json={
            "join_code": "拼-缺单",
            "batch_id": color_ids["unmatched_batch"],
            "match_order_id": None,
            "color_std": "绛红-标准样",
        },
    )
    assert r.status_code == 400
    assert _formal_join_count(client, auth) == before


def test_matched_batch_join_succeeds(client, auth, color_ids):
    """已对色齐套批可正式拼筒，甲路径只增一行。"""
    before = _formal_join_count(client, auth)
    r = client.post(
        "/api/join-ledgers",
        headers=auth,
        json={
            "join_code": "拼-齐套",
            "batch_id": color_ids["matched_batch"],
            "match_order_id": color_ids["matched_order"],
            "color_std": "藕荷-标准样",
        },
    )
    assert r.status_code == 200, r.text
    assert _formal_join_count(client, auth) == before + 1
    assert r.json()["formal"] == 1


def test_batch_mismatch_join_rejected(client, auth, color_ids):
    """对色单不得跨批顶替（子班只核本批对色单）。"""
    before = _formal_join_count(client, auth)
    r = client.post(
        "/api/join-ledgers",
        headers=auth,
        json={
            "join_code": "拼-跨批",
            "batch_id": color_ids["matched_batch"],
            "match_order_id": color_ids["unmatched_order"],
            "color_std": "藕荷-标准样",
        },
    )
    assert r.status_code == 400
    assert _formal_join_count(client, auth) == before
