"""KRAI Central backend regression tests (run serially: pytest -n 0, stop/resume is account-global)."""
import asyncio
import hashlib
import json
import os
import time
import uuid
from datetime import datetime, timedelta, timezone

import pytest
import requests
import websockets

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
WS_URL = BASE_URL.replace("https://", "wss://") + "/api/agent/ws"
FILES = "/root/kt/files"


def wait_run(api, rid, statuses=("done", "failed", "cancelled", "missed"), timeout=40):
    end = time.time() + timeout
    r = None
    while time.time() < end:
        r = api.get(f"{BASE_URL}/api/runs/{rid}").json()
        if r["status"] in statuses:
            return r
        time.sleep(1)
    return r


def ws_hello(device_id, key):
    async def go():
        async with websockets.connect(WS_URL) as ws:
            await ws.send(json.dumps({"type": "hello", "device_id": device_id, "key": key, "info": {}}))
            try:
                return json.loads(await asyncio.wait_for(ws.recv(), 10))
            except websockets.ConnectionClosed as e:
                return {"type": "closed", "code": e.code}
    return asyncio.run(go())


# ---------- Auth ----------
@pytest.mark.parametrize("method,path", [("get", "/api/devices"), ("get", "/api/skills"), ("get", "/api/state"),
                                         ("post", "/api/stop"), ("get", "/api/dashboard"), ("get", "/api/schedules"),
                                         ("get", "/api/activity"), ("get", "/api/confirmations"), ("post", "/api/devices/pairing-code"),
                                         ("get", "/api/chat/messages?thread_id=x"), ("get", "/api/threads"), ("get", "/api/projects"), ("get", "/api/transfers")])
def test_requires_auth(method, path):
    r = getattr(requests, method)(f"{BASE_URL}{path}")
    assert r.status_code == 401, (path, r.status_code, r.text[:200])


def test_with_token(api):
    for p in ("/api/devices", "/api/skills", "/api/state", "/api/dashboard", "/api/activity"):
        assert api.get(f"{BASE_URL}{p}").status_code == 200, p


# ---------- Pairing + revoke ----------
def test_pairing_and_revoke(api, pc):
    r = api.post(f"{BASE_URL}/api/devices/pairing-code")
    assert r.status_code == 200
    code = r.json()["code"]
    assert len(code) == 6 and code.isdigit()
    p = requests.post(f"{BASE_URL}/api/agent/pair", json={"code": code, "name": "TEST_PC_revoke"})
    assert p.status_code == 200, p.text
    d = p.json()
    assert d["device_id"] and d["device_key"]
    again = requests.post(f"{BASE_URL}/api/agent/pair", json={"code": code, "name": "TEST_PC_dup"})
    assert again.status_code == 400
    try:
        hello = ws_hello(d["device_id"], d["device_key"])
        assert hello.get("type") == "welcome", hello
        bad = ws_hello(d["device_id"], "wrong")
        assert bad.get("error") == "unauthorized" or bad.get("type") == "closed"
        rv = api.post(f"{BASE_URL}/api/devices/{d['device_id']}/revoke")
        assert rv.status_code == 200
        dev = next(x for x in api.get(f"{BASE_URL}/api/devices").json() if x["id"] == d["device_id"])
        assert dev["revoked"] is True
        after = ws_hello(d["device_id"], d["device_key"])
        assert after.get("error") == "unauthorized", after
    finally:
        api.delete(f"{BASE_URL}/api/devices/{d['device_id']}")
    # PC Prueba untouched
    assert any(x["id"] == pc["id"] and x["online"] for x in api.get(f"{BASE_URL}/api/devices").json())


# ---------- Direct commands ----------
def test_list_dir_and_idempotency(api, pc):
    rid = "TEST_" + uuid.uuid4().hex
    url = f"{BASE_URL}/api/devices/{pc['id']}/command"
    r = api.post(url, json={"action": "list_dir", "params": {"path": FILES}, "request_id": rid})
    assert r.status_code == 200, r.text
    names = [e["name"] for e in r.json()["entries"]]
    assert "foto1.raw" in names
    assert not r.json().get("duplicate")
    r2 = api.post(url, json={"action": "list_dir", "params": {"path": FILES}, "request_id": rid})
    assert r2.status_code == 200 and r2.json().get("duplicate") is True


def test_delete_requires_confirmation(api, pc):
    r = api.post(f"{BASE_URL}/api/devices/{pc['id']}/command", json={"action": "delete", "params": {"path": f"{FILES}/nope.raw"}})
    assert r.status_code == 428


def test_disallowed_action(api, pc):
    r = api.post(f"{BASE_URL}/api/devices/{pc['id']}/command", json={"action": "write_chunk", "params": {}})
    assert r.status_code == 400


def test_mkdir_copy_delete_confirmed(api, pc):
    url = f"{BASE_URL}/api/devices/{pc['id']}/command"
    assert api.post(url, json={"action": "copy", "params": {"src": f"{FILES}/foto1.raw", "dst": f"{FILES}/TEST_c.raw"}}).status_code == 200
    assert os.path.exists(f"{FILES}/TEST_c.raw")
    r = api.post(url, json={"action": "delete", "params": {"path": f"{FILES}/TEST_c.raw"}, "confirmed": True})
    assert r.status_code == 200, r.text
    assert not os.path.exists(f"{FILES}/TEST_c.raw")


def test_list_processes(api, pc):
    r = api.post(f"{BASE_URL}/api/devices/{pc['id']}/command", json={"action": "list_processes"})
    assert r.status_code == 200 and len(r.json()["processes"]) > 0


# ---------- Transfer ----------
def test_transfer_same_device(api, pc):
    dst = f"{FILES}/copia.raw"
    r = api.post(f"{BASE_URL}/api/transfers", json={"src_device": pc["id"], "src_path": f"{FILES}/foto1.raw",
                                                     "dst_device": pc["id"], "dst_path": dst})
    assert r.status_code == 200
    tid = r.json()["id"]
    t = None
    for _ in range(40):
        t = next(x for x in api.get(f"{BASE_URL}/api/transfers").json() if x["id"] == tid)
        if t["status"] in ("done", "failed"):
            break
        time.sleep(1)
    assert t["status"] == "done", t
    src_hash = hashlib.sha256(open(f"{FILES}/foto1.raw", "rb").read()).hexdigest()
    assert t["sha256"] == src_hash
    assert hashlib.sha256(open(dst, "rb").read()).hexdigest() == src_hash
    os.remove(dst)


# ---------- Skills CRUD ----------
def test_skill_crud_versions(api):
    r = api.post(f"{BASE_URL}/api/skills", json={"name": "TEST_skill_crud", "steps": [{"type": "wait", "seconds": 1}]})
    assert r.status_code == 200
    s = r.json()
    sid = s["id"]
    try:
        assert s["version"] == 1 and s["steps"][0]["id"]
        u = api.put(f"{BASE_URL}/api/skills/{sid}", json={"name": "TEST_skill_crud_v2", "steps": [], "note": "edit"})
        assert u.json()["version"] == 2 and u.json()["name"] == "TEST_skill_crud_v2"
        vs = api.get(f"{BASE_URL}/api/skills/{sid}/versions").json()
        assert [v["version"] for v in vs] == [2, 1]
        rs = api.post(f"{BASE_URL}/api/skills/{sid}/restore/1").json()
        assert rs["name"] == "TEST_skill_crud" and rs["version"] == 3 and len(rs["steps"]) == 1
        assert len(api.get(f"{BASE_URL}/api/skills/{sid}/versions").json()) == 3
        c = api.post(f"{BASE_URL}/api/skills/{sid}/corrections", json={"text": "TEST corr", "step_id": rs["steps"][0]["id"]})
        assert c.status_code == 200
        g = api.get(f"{BASE_URL}/api/skills/{sid}").json()
        assert g["corrections"][-1]["text"] == "TEST corr" and "TEST corr" in g["steps"][0]["notes"]
        assert api.post(f"{BASE_URL}/api/skills/{sid}/restore/99").status_code == 404
    finally:
        assert api.delete(f"{BASE_URL}/api/skills/{sid}").status_code == 200
    assert api.get(f"{BASE_URL}/api/skills/{sid}").status_code == 404


# ---------- Skill run permissions ----------
def _skill(api, steps, folders=(FILES,)):
    return api.post(f"{BASE_URL}/api/skills", json={"name": "TEST_run_" + uuid.uuid4().hex[:6], "steps": steps,
                                                     "permissions": {"folders": list(folders), "programs": []}}).json()


def test_skill_run_allowed_and_denied(api, pc):
    ok = _skill(api, [{"type": "action", "action": "copy", "params": {"src": f"{FILES}/foto1.raw", "dst": f"{FILES}/TEST_run.raw"}}])
    bad = _skill(api, [{"type": "action", "action": "list_dir", "params": {"path": "/etc"}}])
    try:
        r = api.post(f"{BASE_URL}/api/skills/{ok['id']}/run", json={"device_id": pc["id"]})
        assert r.status_code == 200, r.text
        assert wait_run(api, r.json()["id"])["status"] == "done"
        assert os.path.exists(f"{FILES}/TEST_run.raw")
        r = api.post(f"{BASE_URL}/api/skills/{bad['id']}/run", json={"device_id": pc["id"]})
        fin = wait_run(api, r.json()["id"])
        assert fin["status"] == "failed" and "Carpeta no aprobada" in (fin["error"] or ""), fin
    finally:
        for s in (ok, bad):
            api.delete(f"{BASE_URL}/api/skills/{s['id']}")
        if os.path.exists(f"{FILES}/TEST_run.raw"):
            os.remove(f"{FILES}/TEST_run.raw")


def _pending_for(api, path, timeout=15):
    for _ in range(timeout):
        for c in api.get(f"{BASE_URL}/api/confirmations").json():
            if c["params"].get("path") == path:
                return c
        time.sleep(1)
    return None


def test_skill_run_delete_confirmation(api, pc):
    for name, approve in (("TEST_del_a.raw", True), ("TEST_del_r.raw", False)):
        path = f"{FILES}/{name}"
        open(path, "wb").write(b"x")
        s = _skill(api, [{"type": "action", "action": "delete", "params": {"path": path}}])
        try:
            rid = api.post(f"{BASE_URL}/api/skills/{s['id']}/run", json={"device_id": pc["id"]}).json()["id"]
            c = _pending_for(api, path)
            assert c, "no pending confirmation"
            assert api.get(f"{BASE_URL}/api/runs/{rid}").json()["status"] == "running"
            assert api.post(f"{BASE_URL}/api/confirmations/{c['id']}", json={"approve": approve}).status_code == 200
            assert api.post(f"{BASE_URL}/api/confirmations/{c['id']}", json={"approve": approve}).status_code == 404
            fin = wait_run(api, rid)
            if approve:
                assert fin["status"] == "done", fin
                assert not os.path.exists(path)
            else:
                assert fin["status"] == "failed", fin
                assert os.path.exists(path)
        finally:
            api.delete(f"{BASE_URL}/api/skills/{s['id']}")
            if os.path.exists(path):
                os.remove(path)


# ---------- Emergency stop ----------
def test_emergency_stop_resume(api, pc):
    try:
        assert api.post(f"{BASE_URL}/api/stop").json()["stopped"] is True
        assert api.get(f"{BASE_URL}/api/state").json()["stopped"] is True
        r = api.post(f"{BASE_URL}/api/devices/{pc['id']}/command", json={"action": "list_dir", "params": {"path": FILES}})
        assert r.status_code == 400 and "Parada de emergencia" in r.json()["detail"]
    finally:
        assert api.post(f"{BASE_URL}/api/resume").json()["stopped"] is False
    assert api.get(f"{BASE_URL}/api/state").json()["stopped"] is False
    r = api.post(f"{BASE_URL}/api/devices/{pc['id']}/command", json={"action": "list_dir", "params": {"path": FILES}})
    assert r.status_code == 200


# ---------- Schedules ----------
def test_cron_requires_secret():
    assert requests.post(f"{BASE_URL}/api/cron/tick").status_code == 401
    assert requests.post(f"{BASE_URL}/api/cron/tick", headers={"Authorization": "Bearer wrong"}).status_code == 401


def test_schedules(api, pc, mdb):
    sk = _skill(api, [{"type": "wait", "seconds": 1}])
    code = api.post(f"{BASE_URL}/api/devices/pairing-code").json()["code"]
    off = requests.post(f"{BASE_URL}/api/agent/pair", json={"code": code, "name": "TEST_PC_offline"}).json()
    ids = []
    try:
        r = api.post(f"{BASE_URL}/api/schedules", json={"name": "TEST_weekly", "skill_id": sk["id"], "device_id": pc["id"],
                                                         "kind": "weekly", "days": [0, 2], "time": "09:30"})
        assert r.status_code == 200, r.text
        s = r.json()
        ids.append(s["id"])
        assert s["label"] == "Cada lunes, miércoles a las 09:30"
        assert datetime.fromisoformat(s["next_run"]) > datetime.now(timezone.utc)
        bad = api.post(f"{BASE_URL}/api/schedules", json={"skill_id": sk["id"], "device_id": pc["id"], "time": "25:00"})
        assert bad.status_code == 400
        # missed (offline device) + online run
        past = (datetime.now(timezone.utc) - timedelta(minutes=2)).isoformat()
        miss = api.post(f"{BASE_URL}/api/schedules", json={"name": "TEST_missed", "skill_id": sk["id"], "device_id": off["device_id"],
                                                            "kind": "daily", "time": "09:00"}).json()
        onl = api.post(f"{BASE_URL}/api/schedules", json={"name": "TEST_online", "skill_id": sk["id"], "device_id": pc["id"],
                                                           "kind": "daily", "time": "09:00"}).json()
        ids += [miss["id"], onl["id"]]
        mdb.schedules.update_many({"id": {"$in": [miss["id"], onl["id"]]}}, {"$set": {"next_run": past}})
        got = {}
        for _ in range(50):
            for sid in (miss["id"], onl["id"]):
                runs = api.get(f"{BASE_URL}/api/runs", params={"schedule_id": sid}).json()
                if runs:
                    got[sid] = runs[0]
            if len(got) == 2:
                break
            time.sleep(1)
        assert miss["id"] in got and got[miss["id"]]["status"] == "missed", got
        assert onl["id"] in got and got[onl["id"]]["trigger"] == "schedule", got
        assert wait_run(api, got[onl["id"]]["id"])["status"] == "done"
        notices = api.get(f"{BASE_URL}/api/notices").json()
        assert any(n["title"] == "Tarea programada perdida" and "TEST_missed" in n["body"] for n in notices)
        # next_run moved to future
        sched = {x["id"]: x for x in api.get(f"{BASE_URL}/api/schedules").json()}
        assert datetime.fromisoformat(sched[miss["id"]]["next_run"]) > datetime.now(timezone.utc)
    finally:
        for sid in ids:
            api.delete(f"{BASE_URL}/api/schedules/{sid}")
        api.delete(f"{BASE_URL}/api/skills/{sk['id']}")
        api.delete(f"{BASE_URL}/api/devices/{off['device_id']}")


# ---------- Isolation ----------
def test_data_isolation(api, api2, pc):
    sk = _skill(api, [])
    try:
        assert all(d["id"] != pc["id"] for d in api2.get(f"{BASE_URL}/api/devices").json())
        assert all(s["id"] != sk["id"] for s in api2.get(f"{BASE_URL}/api/skills").json())
        assert api2.get(f"{BASE_URL}/api/skills/{sk['id']}").status_code == 404
        assert api2.post(f"{BASE_URL}/api/devices/{pc['id']}/command", json={"action": "list_dir", "params": {"path": FILES}}).status_code == 404
        assert api2.post(f"{BASE_URL}/api/devices/{pc['id']}/revoke").status_code == 404
        assert api2.post(f"{BASE_URL}/api/skills/{sk['id']}/run", json={"device_id": pc["id"]}).status_code == 404
        assert api2.delete(f"{BASE_URL}/api/skills/{sk['id']}").status_code == 404
    finally:
        api.delete(f"{BASE_URL}/api/skills/{sk['id']}")


# ---------- Chat (real LLM) ----------
def test_chat_list_files(api):
    r = api.post(f"{BASE_URL}/api/chat", json={"text": "Lista los archivos de /root/kt/files en PC Prueba"})
    assert r.status_code == 200
    tid = r.json()["task_id"]
    th = r.json()["thread_id"]
    msg = None
    for _ in range(90):
        msgs = [m for m in api.get(f"{BASE_URL}/api/chat/messages", params={"thread_id": th}).json() if m["task_id"] == tid and m["role"] == "assistant"]
        if msgs:
            msg = msgs[0]
            break
        time.sleep(2)
    assert msg, "no assistant reply"
    print("CHAT:", msg["content"][:500], msg.get("plan"))
    assert "[Error" not in msg["content"]
    assert msg.get("plan"), "no plan steps"
    assert "foto1" in msg["content"]
    assert api.post(f"{BASE_URL}/api/chat", json={"text": "  "}).status_code == 400
