"""Iteration 6: PATCH project empty-name validation, POST /threads with project_id."""
from conftest import BASE_URL

API = f"{BASE_URL}/api"


# ---------- PATCH project name validation ----------
class TestProjectPatchValidation:
    def test_empty_name_rejected(self, api):
        p = api.post(f"{API}/projects", json={"name": "TEST_iter6_proj"}).json()
        try:
            for bad in ["", "   "]:
                r = api.patch(f"{API}/projects/{p['id']}", json={"name": bad})
                assert r.status_code == 400, r.text
                assert r.json()["detail"] == "Pon un nombre"
            got = next(x for x in api.get(f"{API}/projects").json() if x["id"] == p["id"])
            assert got["name"] == "TEST_iter6_proj"
            r = api.patch(f"{API}/projects/{p['id']}", json={"name": "  TEST_iter6_ok "})
            assert r.status_code == 200 and r.json()["name"] == "TEST_iter6_ok"
            # archived-only patch still works
            r = api.patch(f"{API}/projects/{p['id']}", json={"archived": True})
            assert r.status_code == 200 and r.json()["archived"] is True and r.json()["name"] == "TEST_iter6_ok"
        finally:
            api.delete(f"{API}/projects/{p['id']}")


# ---------- POST /threads with project_id ----------
class TestThreadInProject:
    def test_create_in_project(self, api, api2):
        p = api.post(f"{API}/projects", json={"name": "TEST_iter6_tp"}).json()
        tid = None
        try:
            r = api.post(f"{API}/threads", json={"name": "TEST_iter6_thread", "project_id": p["id"]})
            assert r.status_code == 200, r.text
            t = r.json()
            tid = t["id"]
            assert t["project_id"] == p["id"] and t["title"] == "TEST_iter6_thread" and "_id" not in t
            got = next(x for x in api.get(f"{API}/threads").json() if x["id"] == tid)
            assert got["project_id"] == p["id"]
            # other user cannot create in this project
            r2 = api2.post(f"{API}/threads", json={"name": "TEST_x", "project_id": p["id"]})
            assert r2.status_code == 400
        finally:
            if tid:
                api.delete(f"{API}/threads/{tid}")
            api.delete(f"{API}/projects/{p['id']}")

    def test_unknown_project_400(self, api):
        before = len(api.get(f"{API}/threads").json())
        r = api.post(f"{API}/threads", json={"name": "TEST_bad", "project_id": "nope-does-not-exist"})
        assert r.status_code == 400 and r.json()["detail"] == "Proyecto no encontrado"
        assert len(api.get(f"{API}/threads").json()) == before

    def test_no_project(self, api):
        r = api.post(f"{API}/threads", json={"name": "TEST_iter6_plain"})
        assert r.status_code == 200 and r.json()["project_id"] is None
        assert api.delete(f"{API}/threads/{r.json()['id']}").status_code == 200
