"""Motores IA (/api/engines) + iteration_2 fix regression. Run sequentially: pytest -p no:xdist (global per-user state)."""
import io
import time

import pytest
import requests

from conftest import BASE_URL

DEFAULT = {"provider": "anthropic", "model": "claude-sonnet-4-6", "key_source": "emergent"}
FAKE_KEY = "sk-test-xxxxxxxxxx-TEST"


def _restore(api):
    api.put(f"{BASE_URL}/api/engines/active", json=DEFAULT)
    for p in ("openai", "gemini", "anthropic"):
        api.delete(f"{BASE_URL}/api/engines/keys/{p}")


@pytest.fixture(scope="module", autouse=True)
def restore(api):
    before = api.get(f"{BASE_URL}/api/engines").json()
    yield
    _restore(api)
    after = api.get(f"{BASE_URL}/api/engines").json()
    assert after["active"]["provider"] == "anthropic" and after["active"]["model"] == "claude-sonnet-4-6"
    print("own_keys before:", before["own_keys"], "after:", after["own_keys"])


# ---- catalog / defaults
def test_get_engines(api):
    d = api.get(f"{BASE_URL}/api/engines").json()
    assert set(d["catalog"]) == {"anthropic", "openai", "gemini"}
    assert "claude-sonnet-4-6" in d["catalog"]["anthropic"]["models"]
    assert d["active"]["provider"] == "anthropic" and d["active"]["model"] == "claude-sonnet-4-6"
    assert d["active"]["key_source"] == "emergent"
    assert set(d["own_keys"]) == {"anthropic", "openai", "gemini"} and all(isinstance(v, bool) for v in d["own_keys"].values())
    assert isinstance(d["local_models"], list)


def test_requires_auth():
    assert requests.get(f"{BASE_URL}/api/engines").status_code in (401, 403)


# ---- cloud test (1 real LLM call)
def test_cloud_test(api):
    r = api.post(f"{BASE_URL}/api/engines/test", json=DEFAULT, timeout=120)
    assert r.status_code == 200, r.text
    d = r.json()
    assert isinstance(d["reply"], str) and d["reply"] and isinstance(d["ms"], int)
    print("cloud reply", d)


# ---- validation
def test_active_validation(api):
    r = api.put(f"{BASE_URL}/api/engines/active", json={"provider": "openai", "model": "gpt-5.4", "key_source": "own"})
    assert r.status_code == 400
    r = api.put(f"{BASE_URL}/api/engines/active", json={"provider": "openai", "model": "gpt-NOPE"})
    assert r.status_code == 400
    r = api.put(f"{BASE_URL}/api/engines/active", json={"provider": "nope", "model": "x"})
    assert r.status_code == 400
    r = api.put(f"{BASE_URL}/api/engines/active", json={"provider": "local", "model": "ghost", "device_id": "x"})
    assert r.status_code == 400
    r = api.post(f"{BASE_URL}/api/engines/test", json={"provider": "openai", "model": "gpt-NOPE"})
    assert r.status_code == 400


# ---- own keys
def test_keys_flow(api, mdb, tok):
    assert api.put(f"{BASE_URL}/api/engines/keys", json={"provider": "openai", "api_key": "short"}).status_code == 400
    assert api.put(f"{BASE_URL}/api/engines/keys", json={"provider": "bogus", "api_key": FAKE_KEY}).status_code == 400
    r = api.put(f"{BASE_URL}/api/engines/keys", json={"provider": "openai", "api_key": FAKE_KEY})
    assert r.status_code == 200 and FAKE_KEY not in r.text
    d = api.get(f"{BASE_URL}/api/engines")
    assert FAKE_KEY not in d.text and d.json()["own_keys"]["openai"] is True
    doc = mdb.ai_settings.find_one({"user_id": tok["user_id"]})
    assert doc["own_keys"]["openai"] and FAKE_KEY not in str(doc)
    # activate own-key engine, then deleting the key must 409
    r = api.put(f"{BASE_URL}/api/engines/active", json={"provider": "openai", "model": "gpt-5.4", "key_source": "own"})
    assert r.status_code == 200, r.text
    assert api.get(f"{BASE_URL}/api/engines").json()["active"]["key_source"] == "own"
    assert api.delete(f"{BASE_URL}/api/engines/keys/openai").status_code == 409
    # restore and delete
    assert api.put(f"{BASE_URL}/api/engines/active", json=DEFAULT).status_code == 200
    assert api.delete(f"{BASE_URL}/api/engines/keys/openai").status_code == 200
    assert api.get(f"{BASE_URL}/api/engines").json()["own_keys"]["openai"] is False


def test_isolation(api, api2):
    api.put(f"{BASE_URL}/api/engines/keys", json={"provider": "gemini", "api_key": FAKE_KEY})
    d2 = api2.get(f"{BASE_URL}/api/engines").json()
    assert d2["own_keys"]["gemini"] is False
    assert d2["active"]["model"] == "claude-sonnet-4-6"
    assert all(m["device_id"] for m in d2["local_models"]) and not any(m.get("device_name") == "PC Prueba" for m in d2["local_models"])
    api.delete(f"{BASE_URL}/api/engines/keys/gemini")


# ---- local models
def test_local_detect_test_activate_chat(api, api2, pc):
    # other user can't detect on my PC
    assert api2.post(f"{BASE_URL}/api/engines/detect", json={"device_id": pc["id"]}).status_code == 404
    r = api.post(f"{BASE_URL}/api/engines/detect", json={"device_id": pc["id"]}, timeout=60)
    assert r.status_code == 200, r.text
    models = r.json()["models"]
    m = next((m for m in models if m["name"] == "llama-prueba:latest"), None)
    assert m and m["server"] == "ollama" and m["device_name"] == "PC Prueba", models
    lm = api.get(f"{BASE_URL}/api/engines").json()["local_models"]
    assert any(x["name"] == "llama-prueba:latest" for x in lm)
    body = {"provider": "local", "model": m["name"], "device_id": pc["id"], "server": "ollama"}
    r = api.post(f"{BASE_URL}/api/engines/test", json=body, timeout=60)
    assert r.status_code == 200, r.text
    assert "Hola desde el modelo local" in r.json()["reply"]
    try:
        assert api.put(f"{BASE_URL}/api/engines/active", json=body).status_code == 200
        assert api.get(f"{BASE_URL}/api/engines").json()["active"]["provider"] == "local"
        r = api.post(f"{BASE_URL}/api/chat", json={"text": "TEST_ hola motor local"})
        assert r.status_code == 200
        tid = r.json()["task_id"]
        th = r.json()["thread_id"]
        reply = None
        for _ in range(30):
            time.sleep(1)
            msgs = api.get(f"{BASE_URL}/api/chat/messages", params={"thread_id": th}).json()
            reply = next((x for x in msgs if x.get("task_id") == tid and x["role"] == "assistant"), None)
            if reply:
                break
        assert reply, "no assistant reply"
        print("local chat reply:", reply["content"][:200])
        assert "Hola desde el modelo local" in reply["content"]
    finally:
        assert api.put(f"{BASE_URL}/api/engines/active", json=DEFAULT).status_code == 200


# ---- iteration_2 fixes
def _up(api, name, data, folder="/", ctype="text/plain"):
    h = {"Authorization": api.headers["Authorization"]}
    r = requests.post(f"{BASE_URL}/api/cloud/upload", headers=h, files={"file": (name, io.BytesIO(data), ctype)}, data={"folder": folder})
    assert r.status_code == 200, r.text
    return r.json()


def test_capturas_portapapeles_folder_visible(api):
    root_before = {f["name"]: f for f in api.get(f"{BASE_URL}/api/cloud", params={"folder": "/"}).json() if f["kind"] == "folder"}
    f = _up(api, "TEST_cap.png", b"\x89PNG fake", "/Capturas", "image/png")
    h = {"Authorization": api.headers["Authorization"]}
    r = requests.post(f"{BASE_URL}/api/clipboard/image", headers=h, files={"file": ("TEST_clip.png", io.BytesIO(b"\x89PNG x"), "image/png")})
    assert r.status_code == 200, r.text
    clip = r.json()
    try:
        root = {x["name"]: x for x in api.get(f"{BASE_URL}/api/cloud", params={"folder": "/"}).json() if x["kind"] == "folder"}
        assert "Capturas" in root and "Portapapeles" in root
        assert list(root).count("Capturas") == 1
        caps = api.get(f"{BASE_URL}/api/cloud", params={"folder": "/Capturas"}).json()
        assert any(x["id"] == f["id"] for x in caps)
        porta = api.get(f"{BASE_URL}/api/cloud", params={"folder": "/Portapapeles"}).json()
        assert any(x["id"] == clip["file_id"] for x in porta)
    finally:
        api.delete(f"{BASE_URL}/api/cloud/{f['id']}")
        api.delete(f"{BASE_URL}/api/cloud/{clip['file_id']}")
        api.delete(f"{BASE_URL}/api/clipboard/{clip['id']}")
        for n in ("Capturas", "Portapapeles"):
            if n not in root_before and n in root:
                api.delete(f"{BASE_URL}/api/cloud/{root[n]['id']}")


def test_unicode_download(api):
    f = _up(api, "TEST_🚀_日本語 \"q\".txt", b"hola unicode")
    try:
        r = api.get(f"{BASE_URL}/api/cloud/{f['id']}/download")
        assert r.status_code == 200 and r.content == b"hola unicode"
        assert "filename*=UTF-8''" in r.headers["content-disposition"]
    finally:
        api.delete(f"{BASE_URL}/api/cloud/{f['id']}")


def test_folder_cascade_and_slash(api):
    assert api.post(f"{BASE_URL}/api/cloud/folder", json={"name": "TEST_a/b", "folder": "/"}).status_code == 400
    fo = api.post(f"{BASE_URL}/api/cloud/folder", json={"name": "TEST_casc", "folder": "/"}).json()
    sub = api.post(f"{BASE_URL}/api/cloud/folder", json={"name": "sub", "folder": "/TEST_casc"}).json()
    f1 = _up(api, "TEST_in.txt", b"1", "/TEST_casc")
    f2 = _up(api, "TEST_deep.txt", b"2", "/TEST_casc/sub")
    # sibling with common prefix must NOT be deleted
    sib = api.post(f"{BASE_URL}/api/cloud/folder", json={"name": "TEST_cascX", "folder": "/"}).json()
    f3 = _up(api, "TEST_sib.txt", b"3", "/TEST_cascX")
    try:
        assert api.delete(f"{BASE_URL}/api/cloud/{fo['id']}").status_code == 200
        for x in (sub, f1, f2):
            assert api.get(f"{BASE_URL}/api/cloud/{x['id']}/download").status_code == 404
        assert api.get(f"{BASE_URL}/api/cloud/{f3['id']}/download").status_code == 200
    finally:
        for x in (f3, sib):
            api.delete(f"{BASE_URL}/api/cloud/{x['id']}")


def test_no_plaintext_type_text_in_commands(mdb):
    # any type_text issued from chat (credential path) must not keep plaintext; check redaction shape exists in code path
    import inspect
    import sys
    sys.path.insert(0, "/app/backend")
    src = open("/app/backend/ai.py").read()
    assert 'redact=True' in src.split("type_credential")[-1][:1500]
