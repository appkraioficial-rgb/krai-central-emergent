# Iteration 4: Nearby devices scan/invite, Alexa skill hook, live remote control WS
import base64
import json
import os
import subprocess
import time
from datetime import datetime, timedelta, timezone

import pytest
import requests
from websockets.sync.client import connect

from conftest import BASE_URL, _token

WS_URL = BASE_URL.replace("https://", "wss://").replace("http://", "ws://")


def _ts(delta=0):
    return (datetime.now(timezone.utc) + timedelta(seconds=delta)).strftime("%Y-%m-%dT%H:%M:%SZ")


def _alexa_body(kind="LaunchRequest", orden=None, app_id=None, delta=0):
    req = {"type": kind, "requestId": "r1", "timestamp": _ts(delta), "locale": "es-ES"}
    if kind == "IntentRequest":
        req["intent"] = {"name": "OrdenIntent", "slots": {"orden": {"name": "orden", "value": orden}}}
    body = {"version": "1.0", "request": req}
    if app_id:
        body["context"] = {"System": {"application": {"applicationId": app_id}}}
        body["session"] = {"application": {"applicationId": app_id}}
    return body


def _mouse():
    code = ("import sys,types; sys.modules['mouseinfo']=types.ModuleType('mouseinfo'); import pyautogui; "
            "p=pyautogui.position(); print(p[0], p[1])")
    out = subprocess.run(["python", "-c", code], capture_output=True, text=True, env={**os.environ, "DISPLAY": ":99"}, timeout=20)
    x, y = out.stdout.strip().split()[-2:]
    return int(x), int(y)


# ---------- Nearby devices ----------
class TestNearby:
    def test_scan_and_network(self, api, pc):
        r = api.post(f"{BASE_URL}/api/devices/{pc['id']}/scan", timeout=120)
        assert r.status_code == 200, r.text
        d = r.json()
        assert d.get("network") and d.get("self_ip")
        assert isinstance(d["devices"], list) and len(d["devices"]) >= 1
        print("SCAN:", d["network"], d["self_ip"], json.dumps(d["devices"])[:600])
        assert any(x.get("ip") == d["self_ip"] for x in d["devices"])
        g = api.get(f"{BASE_URL}/api/network").json()
        assert any(s["device_id"] == pc["id"] and s["network"] == d["network"] for s in g)
        assert all("_id" not in s for s in g)

    def test_invite_bad_data(self, api, pc):
        r = api.post(f"{BASE_URL}/api/devices/{pc['id']}/invite", json={"ip": "abc", "server": BASE_URL})
        assert r.status_code == 400
        r = api.post(f"{BASE_URL}/api/devices/{pc['id']}/invite", json={"ip": "10.0.0.1", "server": "http://x"})
        assert r.status_code == 400

    def test_invite_no_agent(self, api, pc):
        r = api.post(f"{BASE_URL}/api/devices/{pc['id']}/invite", json={"ip": "10.255.255.1", "server": BASE_URL}, timeout=60)
        assert r.status_code == 409, r.text
        assert "no respondió" in r.text

    def test_scan_other_user_404(self, api2, pc):
        assert api2.post(f"{BASE_URL}/api/devices/{pc['id']}/scan").status_code == 404


# ---------- Alexa ----------
class TestAlexa:
    def test_flow(self, api):
        api.delete(f"{BASE_URL}/api/alexa")
        api.put(f"{BASE_URL}/api/alexa", json={"skill_id": ""})
        g = api.get(f"{BASE_URL}/api/alexa").json()
        assert g["configured"] is False and g["token"] is None
        t = api.post(f"{BASE_URL}/api/alexa/token").json()["token"]
        assert isinstance(t, str) and len(t) > 20
        g = api.get(f"{BASE_URL}/api/alexa").json()
        assert g["configured"] is True and g["token"] == t
        hook = f"{BASE_URL}/api/alexa/hook/{t}"
        assert requests.post(f"{BASE_URL}/api/alexa/hook/nope123", json=_alexa_body()).status_code == 404
        r = requests.post(hook, json=_alexa_body())
        assert r.status_code == 200
        assert r.json()["response"]["shouldEndSession"] is False
        assert "KRAI" in r.json()["response"]["outputSpeech"]["text"]
        assert requests.post(hook, json=_alexa_body(delta=-200)).status_code == 400
        assert api.put(f"{BASE_URL}/api/alexa", json={"skill_id": "bad"}).status_code == 400
        assert api.put(f"{BASE_URL}/api/alexa", json={"skill_id": "amzn1.ask.skill.test"}).status_code == 200
        assert api.get(f"{BASE_URL}/api/alexa").json()["skill_id"] == "amzn1.ask.skill.test"
        assert requests.post(hook, json=_alexa_body(app_id="amzn1.ask.skill.other")).status_code == 403
        assert requests.post(hook, json=_alexa_body()).status_code == 403  # no app id
        assert requests.post(hook, json=_alexa_body(app_id="amzn1.ask.skill.test")).status_code == 200
        # old token invalidated by regenerate
        t2 = api.post(f"{BASE_URL}/api/alexa/token").json()["token"]
        assert requests.post(hook, json=_alexa_body(app_id="amzn1.ask.skill.test")).status_code == 404
        pytest.alexa_token = t2

    def test_naive_timestamp_no_500(self, api):
        t = pytest.alexa_token
        b = _alexa_body(app_id="amzn1.ask.skill.test")
        b["request"]["timestamp"] = datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%S")
        r = requests.post(f"{BASE_URL}/api/alexa/hook/{t}", json=b)
        assert r.status_code != 500, "tz-naive timestamp causes 500"

    def test_orden_llm(self, api):
        t = pytest.alexa_token
        r = requests.post(f"{BASE_URL}/api/alexa/hook/{t}", timeout=30,
                          json=_alexa_body("IntentRequest", "dime cuántos PCs tengo", "amzn1.ask.skill.test"))
        assert r.status_code == 200, r.text
        txt = r.json()["response"]["outputSpeech"]["text"]
        print("ALEXA SPEECH:", txt)
        assert len(txt) > 3
        time.sleep(15)
        th = next((t for t in api.get(f"{BASE_URL}/api/threads").json() if t["title"] == "Alexa" and not t["archived"]), None)
        assert th, "no Alexa thread"
        msgs = api.get(f"{BASE_URL}/api/chat/messages", params={"thread_id": th["id"]}).json()
        assert any("(Alexa) dime cuántos PCs tengo" in m["content"] for m in msgs)
        print("chat msgs tail:", json.dumps(msgs[-2:] if isinstance(msgs, list) else msgs)[:500])


# ---------- Remote control + emergency stop ----------
class TestRemote:
    def test_invalid_token(self, pc):
        with connect(f"{WS_URL}/api/remote/ws?token=bad&device_id={pc['id']}") as ws:
            code = None
            try:
                ws.recv(timeout=10)
            except Exception as e:
                code = getattr(getattr(e, "rcvd", None), "code", None)
            assert code == 4001

    def test_other_user_ended(self, pc):
        t = _token("other+clerk_test@example.com")["token"]
        with connect(f"{WS_URL}/api/remote/ws?token={t}&device_id={pc['id']}") as ws:
            m = json.loads(ws.recv(timeout=10))
            assert m["type"] == "ended"

    def test_frames_and_input(self, tok, pc):
        with connect(f"{WS_URL}/api/remote/ws?token={tok['token']}&device_id={pc['id']}", max_size=2**24) as ws:
            m = json.loads(ws.recv(timeout=20))
            assert m["type"] == "frame", m
            assert not m.get("error"), m.get("error")
            assert m["width"] == 1280
            raw = base64.b64decode(m["image"])
            assert raw[:2] == b"\xff\xd8" or raw[:4] == b"\x89PNG"
            ws.send(json.dumps({"type": "input", "event": {"kind": "click", "x": 200, "y": 150}}))
            time.sleep(2)
            assert _mouse() == (200, 150)
            ws.send(json.dumps({"type": "input", "event": {"kind": "move", "x": 640, "y": 400}}))
            time.sleep(2)
            assert _mouse() == (640, 400)
            n = 0
            t0 = time.time()
            while time.time() - t0 < 3:
                if json.loads(ws.recv(timeout=5))["type"] == "frame":
                    n += 1
            print("frames in 3s:", n)
            assert n >= 3
        time.sleep(2)

    def test_activity_log(self, api):
        r = api.get(f"{BASE_URL}/api/activity")
        assert r.status_code == 200
        txt = json.dumps(r.json(), ensure_ascii=False)
        assert "Control remoto iniciado" in txt
        assert "Control remoto terminado" in txt
        assert "Orden por voz (Alexa)" in txt

    def test_stop_during_session_and_alexa_stop(self, api, tok, pc):
        try:
            with connect(f"{WS_URL}/api/remote/ws?token={tok['token']}&device_id={pc['id']}", max_size=2**24) as ws:
                assert json.loads(ws.recv(timeout=20))["type"] == "frame"
                r = requests.post(f"{BASE_URL}/api/alexa/hook/{pytest.alexa_token}",
                                  json=_alexa_body("IntentRequest", "para todo", "amzn1.ask.skill.test"))
                assert r.status_code == 200
                assert "detenido" in r.json()["response"]["outputSpeech"]["text"]
                got_end = False
                t0 = time.time()
                while time.time() - t0 < 8:
                    try:
                        m = json.loads(ws.recv(timeout=3))
                    except Exception:
                        break
                    if m["type"] == "ended":
                        got_end = True
                        break
                assert got_end
            assert api.get(f"{BASE_URL}/api/state").json()["stopped"] is True
            with connect(f"{WS_URL}/api/remote/ws?token={tok['token']}&device_id={pc['id']}") as ws:
                assert json.loads(ws.recv(timeout=10))["type"] == "ended"
        finally:
            assert api.post(f"{BASE_URL}/api/resume").status_code == 200
            assert api.get(f"{BASE_URL}/api/state").json()["stopped"] is False
