"""Iteration 5: projects, threads, per-thread chat, attachments, voice settings, Alexa thread."""
import io
import time
import uuid

import pytest
import requests

from conftest import BASE_URL

API = f"{BASE_URL}/api"


def _upload(api, name, data, folder="/Chat", ctype="text/plain"):
    h = {"Authorization": api.headers["Authorization"]}
    return requests.post(f"{API}/cloud/upload", headers=h, files={"file": (name, io.BytesIO(data), ctype)}, data={"folder": folder})


def _wait_reply(api, thread_id, task_id, tries=60):
    for _ in range(tries):
        msgs = api.get(f"{API}/chat/messages", params={"thread_id": thread_id}).json()
        m = next((x for x in msgs if x.get("task_id") == task_id and x["role"] == "assistant"), None)
        if m:
            return m, msgs
        time.sleep(2)
    return None, []


# ---------- Projects CRUD ----------
class TestProjects:
    def test_crud_and_cascade(self, api, api2, mdb):
        r = api.post(f"{API}/projects", json={"name": "  TEST_Proyecto  "})
        assert r.status_code == 200, r.text
        p = r.json()
        assert p["name"] == "TEST_Proyecto" and p["archived"] is False and "_id" not in p
        try:
            assert any(x["id"] == p["id"] for x in api.get(f"{API}/projects").json())
            assert api.post(f"{API}/projects", json={"name": "   "}).status_code == 400
            # rename + archive
            r = api.patch(f"{API}/projects/{p['id']}", json={"name": "TEST_Renombrado"})
            assert r.status_code == 200 and r.json()["name"] == "TEST_Renombrado"
            r = api.patch(f"{API}/projects/{p['id']}", json={"archived": True})
            assert r.json()["archived"] is True and r.json()["name"] == "TEST_Renombrado"
            api.patch(f"{API}/projects/{p['id']}", json={"archived": False})
            # isolation
            assert api2.patch(f"{API}/projects/{p['id']}", json={"name": "x"}).status_code == 404
            assert api2.delete(f"{API}/projects/{p['id']}").status_code == 404
            assert all(x["id"] != p["id"] for x in api2.get(f"{API}/projects").json())
            # thread in project with a message
            t = api.post(f"{API}/threads", json={"name": "TEST_hilo_en_proyecto"}).json()
            assert api.patch(f"{API}/threads/{t['id']}", json={"project_id": p["id"], "move": True}).json()["project_id"] == p["id"]
            mid = "TEST_" + uuid.uuid4().hex
            mdb.chat_messages.insert_one({"id": mid, "user_id": t["user_id"], "role": "user", "content": "TEST_x",
                                          "thread_id": t["id"], "created_at": "2026-01-01T00:00:00+00:00"})
            r = api.delete(f"{API}/projects/{p['id']}")
            assert r.status_code == 200 and r.json()["deleted_threads"] == 1
            assert all(x["id"] != t["id"] for x in api.get(f"{API}/threads").json())
            assert mdb.chat_messages.find_one({"id": mid}) is None
            assert api.delete(f"{API}/projects/{p['id']}").status_code == 404
        finally:
            api.delete(f"{API}/projects/{p['id']}")


# ---------- Threads ----------
class TestThreads:
    def test_thread_crud_move_isolation(self, api, api2, mdb):
        t = api.post(f"{API}/threads", json={}).json()
        assert t["title"] == "Nuevo hilo" and t["project_id"] is None and "_id" not in t
        p = api.post(f"{API}/projects", json={"name": "TEST_P2"}).json()
        try:
            r = api.patch(f"{API}/threads/{t['id']}", json={"title": "TEST_titulo"})
            assert r.json()["title"] == "TEST_titulo"
            # project_id without move is ignored
            assert api.patch(f"{API}/threads/{t['id']}", json={"project_id": p["id"]}).json()["project_id"] is None
            assert api.patch(f"{API}/threads/{t['id']}", json={"project_id": p["id"], "move": True}).json()["project_id"] == p["id"]
            assert api.patch(f"{API}/threads/{t['id']}", json={"project_id": "nope", "move": True}).status_code == 400
            assert api.patch(f"{API}/threads/{t['id']}", json={"project_id": None, "move": True}).json()["project_id"] is None
            r = api.patch(f"{API}/threads/{t['id']}", json={"archived": True})
            assert r.json()["archived"] is True and r.json()["title"] == "TEST_titulo"
            got = next(x for x in api.get(f"{API}/threads").json() if x["id"] == t["id"])
            assert got["archived"] is True
            # other user's project cannot be used / thread is 404 for other user
            p2 = api2.post(f"{API}/projects", json={"name": "TEST_otro"}).json()
            assert api.patch(f"{API}/threads/{t['id']}", json={"project_id": p2["id"], "move": True}).status_code == 400
            api2.delete(f"{API}/projects/{p2['id']}")
            assert api2.patch(f"{API}/threads/{t['id']}", json={"title": "x"}).status_code == 404
            assert api2.delete(f"{API}/threads/{t['id']}").status_code == 404
            assert api2.post(f"{API}/chat", json={"text": "hola", "thread_id": t["id"]}).status_code == 404
            assert api2.get(f"{API}/chat/messages", params={"thread_id": t["id"]}).json() == []
            # delete removes messages
            mid = "TEST_" + uuid.uuid4().hex
            mdb.chat_messages.insert_one({"id": mid, "user_id": t["user_id"], "role": "user", "content": "TEST_y",
                                          "thread_id": t["id"], "created_at": "2026-01-01T00:00:00+00:00"})
            assert api.delete(f"{API}/threads/{t['id']}").json()["ok"] is True
            assert mdb.chat_messages.find_one({"id": mid}) is None
            assert api.delete(f"{API}/threads/{t['id']}").status_code == 404
        finally:
            api.delete(f"{API}/threads/{t['id']}")
            api.delete(f"{API}/projects/{p['id']}")

    def test_legacy_migration(self, api2, mdb):
        """Messages without thread_id are moved to 'Conversación anterior' (on the isolation user)."""
        before = {x["id"] for x in api2.get(f"{API}/threads").json()}
        me = mdb.threads.find_one({}, {"user_id": 1})  # noqa: placeholder to keep mdb alive
        # find api2 user id via a temp thread
        tmp = api2.post(f"{API}/threads", json={"name": "TEST_tmp"}).json()
        uid2 = tmp["user_id"]
        api2.delete(f"{API}/threads/{tmp['id']}")
        mid = "TEST_" + uuid.uuid4().hex
        mdb.chat_messages.insert_one({"id": mid, "user_id": uid2, "role": "user", "content": "TEST_legacy",
                                      "created_at": "2025-01-01T00:00:00+00:00"})
        ths = api2.get(f"{API}/threads").json()
        prev = next((x for x in ths if x["title"] == "Conversación anterior"), None)
        assert prev, ths
        m = mdb.chat_messages.find_one({"id": mid})
        assert m["thread_id"] == prev["id"]
        assert any(x["id"] == mid for x in api2.get(f"{API}/chat/messages", params={"thread_id": prev["id"]}).json())
        if prev["id"] not in before:
            api2.delete(f"{API}/threads/{prev['id']}")
        else:
            mdb.chat_messages.delete_one({"id": mid})
        assert me is None or me


# ---------- Chat per thread + attachments (real LLM, 2 calls) ----------
class TestChat:
    def test_new_thread_then_append_and_attachment(self, api):
        assert api.post(f"{API}/chat", json={"text": "  "}).status_code == 400
        f = _upload(api, "TEST_clave.txt", b"la clave es 42").json()
        try:
            r = api.post(f"{API}/chat", json={"text": "TEST_ Que numero es la clave del archivo adjunto? Responde solo el numero.",
                                              "attachments": [f["id"]]})
            assert r.status_code == 200, r.text
            th, task = r.json()["thread_id"], r.json()["task_id"]
            t = next(x for x in api.get(f"{API}/threads").json() if x["id"] == th)
            assert t["title"].startswith("TEST_ Que numero")
            m, msgs = _wait_reply(api, th, task)
            assert m, "no assistant reply"
            print("ATTACH REPLY:", m["content"])
            assert "42" in m["content"]
            um = next(x for x in msgs if x["role"] == "user")
            assert um["attachments"][0]["name"] == "TEST_clave.txt"
            # append to same thread; history context per thread
            r = api.post(f"{API}/chat", json={"text": "TEST_ Repite el numero de la clave que te dije antes, solo el numero.", "thread_id": th})
            assert r.json()["thread_id"] == th
            m2, msgs = _wait_reply(api, th, r.json()["task_id"])
            assert m2
            print("FOLLOWUP REPLY:", m2["content"])
            assert "42" in m2["content"]
            assert len(msgs) == 4 and all(x["thread_id"] == th for x in msgs)
            # thread isolation of messages
            other = api.post(f"{API}/threads", json={"name": "TEST_vacio"}).json()
            assert api.get(f"{API}/chat/messages", params={"thread_id": other["id"]}).json() == []
            api.delete(f"{API}/threads/{other['id']}")
            # unknown thread
            assert api.post(f"{API}/chat", json={"text": "x", "thread_id": "nope"}).status_code == 404
        finally:
            api.delete(f"{API}/cloud/{f['id']}")
            try:
                api.delete(f"{API}/threads/{th}")
            except NameError:
                pass


# ---------- Voice settings ----------
class TestVoice:
    def test_get_put(self, api):
        orig = api.get(f"{API}/voice-settings").json()
        assert "wake_phrase" in orig and "speak_replies" in orig
        try:
            r = api.put(f"{API}/voice-settings", json={"wake_phrase": "  Hola KRAI Test ", "speak_replies": False})
            assert r.status_code == 200 and r.json() == {"wake_phrase": "hola krai test", "speak_replies": False}
            assert api.get(f"{API}/voice-settings").json()["wake_phrase"] == "hola krai test"
            assert api.put(f"{API}/voice-settings", json={"wake_phrase": " ab "}).status_code == 400
        finally:
            api.put(f"{API}/voice-settings", json=orig)
