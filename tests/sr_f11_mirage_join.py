"""silkreel-11 乙路径（页面假绿）：拼筒页把未对色刷成可拼。

失败测断言：拼筒页把未对色刷成「可拼」假绿（必须红）。
本测与甲「未对色仍增正式拼筒」分栏，只验页面读模型。
"""
from __future__ import annotations


def test_join_board_unmatched_batch_is_not_green(client, auth, color_ids):
    """未对色批在拼筒页不得显示可拼/假绿。"""
    r = client.get("/api/join-board", headers=auth)
    assert r.status_code == 200, r.text
    rows = {row["batch_code"]: row for row in r.json()["rows"]}
    row = rows["色丝-甲-01"]
    assert row["joinable"] is False, f"未对色批被刷成可拼：{row}"
    assert row["tone"] != "ok", f"未对色批被刷成假绿：{row}"
    assert "未对色" in row["status_label"], f"状态标签掩盖未对色：{row}"


def test_join_board_matched_batch_is_green(client, auth, color_ids):
    """已对色齐套批可拼，且与未对色分栏。"""
    r = client.get("/api/join-board", headers=auth)
    rows = {row["batch_code"]: row for row in r.json()["rows"]}
    row = rows["色丝-乙-01"]
    assert row["joinable"] is True
    assert row["tone"] == "ok"
    assert row["status_label"] == "可拼"


def test_join_board_after_accident_write_still_red(client, auth, color_ids):
    """页面不得因台账写入而变化口径：未对色批永远非可拼。"""
    rows = {row["batch_code"]: row for row in client.get("/api/join-board", headers=auth).json()["rows"]}
    assert rows["色丝-甲-01"]["joinable"] is False
