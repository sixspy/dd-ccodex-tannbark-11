#!/usr/bin/env python3
"""tannbark-11 · 并发双请求脚本：报告贴签锁「双成必须红」。

用法：
  # 自起一个隔离临时库的 uvicorn（推荐，不碰 data/tannbark.db 现网库卷）：
  /workspace/.venv/bin/python race_tb_f11_grade.py
  # 打已在运行的服务（如 docker/本地 13240）：
  python3 race_tb_f11_grade.py --base-url http://127.0.0.1:13240

裁决口径（与 tests/tb_f11_race_grade.py 一致）：
  同一份「已出且齐套」的色牢度报告，两个贴签请求经屏障同时发出，
  争用键「报告贴签锁」+ grade_labels 主键(=报告号) 必须保证恰一成；
  若 success_count == 2（双成），脚本以退出码 1 判红。
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent
EVIDENCE = ROOT / "evidence"

REQUIRED_ITEMS = [
    ("CF-RUB-DRY", 4.5),
    ("CF-RUB-WET", 4.0),
    ("CF-WASH", 4.0),
    ("CF-PERSP-ACID", 4.0),
    ("CF-PERSP-ALK", 3.5),
    ("CF-LIGHT", 4.0),
]
LOCK_KEY = "报告贴签锁"


def http_request(base: str, method: str, path: str, token: str = "", body: dict | None = None):
    url = base.rstrip("/") + path
    data = json.dumps(body or {}, ensure_ascii=False).encode("utf-8") if body is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("X-Token", token)
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            raw = resp.read().decode("utf-8")
            return resp.status, (json.loads(raw) if raw else {})
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", "replace")
        try:
            return e.code, json.loads(raw)
        except json.JSONDecodeError:
            return e.code, {"error": raw}
    except Exception as e:  # noqa: BLE001
        return 0, {"error": f"{type(e).__name__}: {e}"}


def wait_health(base: str, timeout: float = 40.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        status, _ = http_request(base, "GET", "/api/health")
        if status == 200:
            return True
        time.sleep(0.4)
    return False


def prepare_issued_report(base: str, token: str, report_no: str) -> int:
    """经 HTTP 造一份六项齐套达标的报告并签发；返回选用的批次 id。"""
    status, batches = http_request(base, "GET", "/api/tan/batches", token)
    assert status == 200, f"取批次失败: {status} {batches}"
    items = batches.get("items") or []
    batch = next((b for b in items if b.get("status") == "正式结批"), None)
    if batch is None:
        batch = next((b for b in items if "结批" in (b.get("status") or "")), None)
    assert batch is not None, "没有已结批批次可挂色牢度报告"
    batch_id = int(batch["id"])

    status, body = http_request(
        base, "POST", "/api/fastness/reports", token,
        {
            "report_no": report_no,
            "batch_id": batch_id,
            "sample_no": "SMP-RACE-SCRIPT",
            "color_code": "CL-INDIGO-01",
            "note": "race_tb_f11_grade 并发脚本夹具",
        },
    )
    assert status == 200, f"建报告失败: {status} {body}"

    for code, grade in REQUIRED_ITEMS:
        status, body = http_request(
            base, "POST", f"/api/fastness/reports/{report_no}/items", token,
            {"item_code": code, "grade_value": grade},
        )
        assert status == 200, f"录项 {code} 失败: {status} {body}"

    status, body = http_request(
        base, "POST", f"/api/fastness/reports/{report_no}/issue", token, {}
    )
    assert status == 200, f"签发报告失败（齐套闸）: {status} {body}"
    print(f"[setup] 报告 {report_no} 已齐套签发，挂批次 {batch.get('batch_code')}({batch_id})")
    return batch_id


def fire_double_label(base: str, token: str, report_no: str, label: str) -> list[dict]:
    """屏障双发：两个线程同时 POST /api/grade/labels。"""
    barrier = threading.Barrier(2)
    results: list[dict] = []
    rlock = threading.Lock()

    def worker(tag: str) -> None:
        barrier.wait(timeout=15)
        status, body = http_request(
            base, "POST", "/api/grade/labels", token,
            {"report_no": report_no, "note": f"race_tb_f11_grade 并发双请求-{tag}"},
        )
        with rlock:
            results.append({"tag": tag, "status": status,
                            "ok": bool(body.get("ok")), "error": body.get("error", ""),
                            "label": (body.get("item") or {}).get("report_no") if body.get("item") else None})

    threads = [threading.Thread(target=worker, args=(t,)) for t in ("A", "B")]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=40)
    return sorted(results, key=lambda x: x["tag"])


def run_phase(base: str, token: str, phase: str, report_no: str, expect_one_success: bool) -> dict:
    print(f"\n=== 争用段 {phase}：键「{LOCK_KEY}」 报告号 {report_no} ===")
    results = fire_double_label(base, token, report_no, phase)
    for r in results:
        print(f"  请求 {r['tag']}: HTTP {r['status']} ok={r['ok']} "
              f"label={r['label']} error={r['error']}")
    success_count = sum(1 for r in results if r["status"] == 200 and r["ok"])
    if expect_one_success:
        verdict = "GREEN-恰一成" if success_count == 1 else f"RED-双成/异常(success_count={success_count})"
    else:
        verdict = "GREEN-双请求均被闸拒" if success_count == 0 else f"RED-无报告竟有成(success_count={success_count})"
    print(f"  裁决：{verdict}")
    return {"phase": phase, "report_no": report_no, "results": results,
            "success_count": success_count, "verdict": verdict}


def spawn_server(port: int) -> tuple[subprocess.Popen, Path, object]:
    EVIDENCE.mkdir(exist_ok=True)
    tmpdir = Path(tempfile.mkdtemp(prefix="tb_f11_race_", dir=str(EVIDENCE)))
    db_path = tmpdir / "race_tb_f11.db"
    log_f = open(EVIDENCE / "race_server.log", "ab")  # noqa: SIM115
    env = dict(os.environ)
    env["TANNBARK_DB"] = str(db_path)
    env["PYTHONPATH"] = str(ROOT) + os.pathsep + env.get("PYTHONPATH", "")
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app:app", "--host", "127.0.0.1", "--port", str(port)],
        cwd=str(ROOT), env=env, stdout=log_f, stderr=subprocess.STDOUT,
    )
    return proc, db_path, log_f


def main() -> int:
    ap = argparse.ArgumentParser(description="tb_f11 报告贴签锁并发双请求裁决")
    ap.add_argument("--base-url", default=os.environ.get("RACE_BASE_URL", ""))
    ap.add_argument("--port", type=int, default=13241)
    args = ap.parse_args()

    proc = None
    log_f = None
    base = (args.base_url or "").rstrip("/")
    spawned = False
    try:
        if not base:
            base = f"http://127.0.0.1:{args.port}"
            print(f"[spawn] 未给 --base-url，自起隔离服务 {base}（临时库）")
            proc, _db, log_f = spawn_server(args.port)
            spawned = True
            if not wait_health(base):
                print("[FATAL] 自起服务未就绪，见 evidence/race_server.log；"
                      "或用 /workspace/.venv/bin/python 运行，或加 --base-url 打现网服务")
                return 2
        else:
            if not wait_health(base, timeout=5):
                print(f"[FATAL] 目标服务 {base} 不健康")
                return 2

        status, login_body = http_request(
            base, "POST", "/api/login", body={"username": "tanner", "password": "bark-demo"})
        if status != 200:
            print(f"[FATAL] 登录失败 HTTP {status}: {login_body}")
            return 2
        token = login_body["token"]
        print(f"[login] tanner 登录成功，token={token[:8]}...")

        stamp = time.strftime("%Y%m%d%H%M%S") + "-" + uuid.uuid4().hex[:4]
        ok_report = f"FR-RACE-{stamp}"
        missing_report = f"FR-RACE-MISSING-{stamp}"

        prepare_issued_report(base, token, ok_report)
        phase1 = run_phase(base, token, "P1-已出报告双发", ok_report, True)
        phase2 = run_phase(base, token, "P2-无报告双发", missing_report, False)

        # 落库边界复核：正式区该报告恰好一行
        status, labels_body = http_request(base, "GET", "/api/grade/labels", token)
        labels = labels_body.get("items") or []
        rows_for = [x for x in labels if x.get("report_no") == ok_report]
        boundary_ok = len(rows_for) == 1 and rows_for[0].get("lock_key") == LOCK_KEY
        print(f"\n[boundary] grade_labels 中 {ok_report} 行数={len(rows_for)}（要求 1）"
              f" lock_key={rows_for[0].get('lock_key') if rows_for else None}")

        overall = phase1["success_count"] == 1 and phase2["success_count"] == 0 and boundary_ok
        result = {
            "ticket": "tannbark-11",
            "lock_key": LOCK_KEY,
            "base_url": base,
            "spawned": spawned,
            "phase1": phase1,
            "phase2": phase2,
            "boundary_ok": boundary_ok,
            "success_count": phase1["success_count"],
            "verdict": "PASS" if overall else "FAIL",
            "ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        }
        EVIDENCE.mkdir(exist_ok=True)
        out = EVIDENCE / "race_tb_f11_grade.result.json"
        out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"\n[result] {out}")
        print(f"[裁决] {'PASS：报告贴签锁双成未发生，恰一成' if overall else 'FAIL：见上方红项'}")
        return 0 if overall else 1
    finally:
        if proc is not None:
            proc.terminate()
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
        if log_f is not None:
            log_f.close()


if __name__ == "__main__":
    sys.exit(main())
