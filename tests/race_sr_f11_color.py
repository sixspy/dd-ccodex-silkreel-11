#!/usr/bin/env python3
"""silkreel-11 并发双请求：race_sr_f11_color。

启动独立 uvicorn 服务（临时库），两个同窗正式拼筒请求并发冲刺，
断言「对色拼筒锁」双成须红：至多一方 200，另一方须 409/400。

用法：python tests/race_sr_f11_color.py
退出码 0=锁口径正确，1=双成（红）。
"""
from __future__ import annotations

import os
import socket
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def main() -> int:
    import httpx

    tmpdir = tempfile.mkdtemp(prefix="sr_f11_race_")
    db_path = Path(tmpdir) / "race.db"
    port = _free_port()
    env = dict(os.environ, SILKREEL_DB=str(db_path))
    proc = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "app:app",
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
            "--log-level",
            "warning",
        ],
        cwd=str(ROOT),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    base = f"http://127.0.0.1:{port}"
    try:
        deadline = time.time() + 20
        while time.time() < deadline:
            try:
                if httpx.get(base + "/api/health", timeout=1.0).status_code == 200:
                    break
            except Exception:  # noqa: BLE001
                time.sleep(0.2)
        else:
            print("服务未就绪", proc.stdout.read().decode() if proc.stdout else "")
            return 1

        login = httpx.post(
            base + "/api/login", json={"login_name": "reeler", "password": "silk-demo"}
        )
        headers = {"Authorization": "Bearer " + login.json()["token"]}

        batches = {
            b["batch_code"]: b["id"]
            for b in httpx.get(base + "/api/color-batches", headers=headers).json()
        }
        orders = {
            o["order_code"]: o["id"]
            for o in httpx.get(base + "/api/color-orders", headers=headers).json()
        }
        batch_id = batches["色丝-乙-01"]
        order_id = orders["对色-乙-01"]

        barrier = threading.Barrier(2)
        results: dict[str, tuple[int, str]] = {}

        def worker(key: str, join_code: str) -> None:
            barrier.wait()
            try:
                r = httpx.post(
                    base + "/api/join-ledgers",
                    headers=headers,
                    json={
                        "join_code": join_code,
                        "batch_id": batch_id,
                        "match_order_id": order_id,
                        "color_std": "藕荷-标准样",
                    },
                    timeout=15.0,
                )
                results[key] = (r.status_code, r.text)
            except Exception as exc:  # noqa: BLE001
                results[key] = (-1, repr(exc))

        t1 = threading.Thread(target=worker, args=("A", "拼-race-A"))
        t2 = threading.Thread(target=worker, args=("B", "拼-race-B"))
        t1.start()
        t2.start()
        t1.join()
        t2.join()

        holders = httpx.get(base + "/api/mutex", headers=headers).json()
        traces = holders.get("traces", [])
        wins = [k for k, v in results.items() if v[0] == 200]
        print("结果：", {k: v[0] for k, v in results.items()})
        print("持锁态：", holders.get("holders"))
        print("锁痕迹：", [t for t in traces if t["lock_name"] == "对色拼筒锁"][:6])
        if len(wins) > 1:
            print(f"红：对色拼筒锁双成 {wins}")
            return 1
        if len(wins) == 0:
            print("异常：两方都未成功，锁口径未生效")
            return 1
        print(f"绿：仅一方成功 {wins}")
        return 0
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()


if __name__ == "__main__":
    raise SystemExit(main())
