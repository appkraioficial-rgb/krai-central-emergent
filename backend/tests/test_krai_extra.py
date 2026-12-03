# Tests for iteration 2 features: Mi nube, Portapapeles, Credenciales, transfers to/from PC
import hashlib
import io
import os
import time

import pytest
import requests

from conftest import BASE_URL

API = f"{BASE_URL}/api"


def _upload(api, name, data, folder="/", ctype="text/plain"):
    h = {"Authorization": api.headers["Authorization"]}
    return requests.post(f"{API}/cloud/upload", headers=h, files={"file": (name, io.BytesIO(data), ctype)}, data={"folder": folder})


# --- Auth required ---
@pytest.mark.parametrize("method,path", [("get", "/cloud"), ("post", "/cloud/folder"), ("get", "/clipboard"),
                                         ("post", "/clipboard"), ("get", "/credentials"), ("post", "/credentials"),
                                         ("get", "/cloud/xyz/download"), ("delete", "/credentials/xyz")])
def test_requires_auth(method, path):
    r = getattr(requests, method)(f"{API}{path}", json={})
    assert r.status_code == 401, (path, r.status_code)


# --- Mi nube ---
class TestCloud:
    def test_upload_list_download_delete(self, api, api2):
        data = b"TEST_cloud content " + os.urandom(8)
        r = _upload(api, "TEST_a.txt", data)
        assert r.status_code == 200, r.text
        f = r.json()
        assert f["name"] == "TEST_a.txt" and f["size"] == len(data) and f["sha256"] == hashlib.sha256(data).hexdigest()
        assert "storage_path" not in f and "_id" not in f
        lst = api.get(f"{API}/cloud", params={"folder": "/"}).json()
        assert any(x["id"] == f["id"] for x in lst)
        assert all("storage_path" not in x for x in lst)
        d = api.get(f"{API}/cloud/{f['id']}/download")
        assert d.status_code == 200 and d.content == data
        # isolation
        assert api2.get(f"{API}/cloud/{f['id']}/download").status_code == 404
        assert api2.delete(f"{API}/cloud/{f['id']}").status_code == 404
        assert all(x["id"] != f["id"] for x in api2.get(f"{API}/cloud").json())
        # delete
        assert api.delete(f"{API}/cloud/{f['id']}").json()["ok"] is True
        assert all(x["id"] != f["id"] for x in api.get(f"{API}/cloud").json())
        assert api.get(f"{API}/cloud/{f['id']}/download").status_code == 404

    def test_folder_and_nested_upload(self, api):
        fo = api.post(f"{API}/cloud/folder", json={"name": "TEST_dir", "folder": "/"}).json()
        assert fo["kind"] == "folder" and fo["name"] == "TEST_dir"
        r = _upload(api, "TEST_in.txt", b"inner", folder="/TEST_dir").json()
        inner = api.get(f"{API}/cloud", params={"folder": "/TEST_dir"}).json()
        assert [x["name"] for x in inner] == ["TEST_in.txt"]
        api.delete(f"{API}/cloud/{r['id']}")
        api.delete(f"{API}/cloud/{fo['id']}")

    def test_unicode_filename_download(self, api):
        r = _upload(api, "TEST_日本語 📷.txt", b"uni").json()
        d = api.get(f"{API}/cloud/{r['id']}/download")
        api.delete(f"{API}/cloud/{r['id']}")
        assert d.status_code == 200, f"download of non-latin1 filename failed: {d.status_code}"

    def test_to_pc_and_from_pc(self, api, pc):
        data = b"TEST_to_pc " + os.urandom(16)
        f = _upload(api, "TEST_topc.bin", data).json()
        r = api.post(f"{API}/cloud/{f['id']}/to-pc", json={"device_id": pc["id"], "path": "/root/kt/files"})
        assert r.status_code == 200 and r.json()["path"] == "/root/kt/files/TEST_topc.bin"
        for _ in range(20):
            if os.path.exists("/root/kt/files/TEST_topc.bin"):
                break
            time.sleep(0.5)
        assert open("/root/kt/files/TEST_topc.bin", "rb").read() == data
        r = api.post(f"{API}/cloud/from-pc", json={"device_id": pc["id"], "path": "/root/kt/files/foto1.raw"})
        assert r.status_code == 200, r.text
        g = r.json()
        assert g["name"] == "foto1.raw" and g["source"] == "pc"
        assert g["sha256"] == hashlib.sha256(open("/root/kt/files/foto1.raw", "rb").read()).hexdigest()
        bad = api.post(f"{API}/cloud/from-pc", json={"device_id": pc["id"], "path": "/root/kt/files/nope.xyz"})
        assert bad.status_code in (400, 404, 502), bad.status_code
        api.delete(f"{API}/cloud/{f['id']}")
        api.delete(f"{API}/cloud/{g['id']}")
        os.remove("/root/kt/files/TEST_topc.bin")

    def test_to_pc_other_users_device(self, api, api2, pc):
        f = _upload(api2, "TEST_x.txt", b"x").json()
        r = api2.post(f"{API}/cloud/{f['id']}/to-pc", json={"device_id": pc["id"], "path": "/root/kt/files"})
        api2.delete(f"{API}/cloud/{f['id']}")
        assert r.status_code == 404


# --- Portapapeles ---
class TestClipboard:
    def test_text_link_image_delete(self, api, api2):
        t = api.post(f"{API}/clipboard", json={"text": "TEST_hola mundo"}).json()
        assert t["kind"] == "text"
        l = api.post(f"{API}/clipboard", json={"text": "https://example.com/TEST"}).json()
        assert l["kind"] == "link"
        assert api.post(f"{API}/clipboard", json={"text": "   "}).status_code == 400
        h = {"Authorization": api.headers["Authorization"]}
        png = bytes.fromhex("89504e470d0a1a0a0000000d4948445200000001000000010806000000"
                            "1f15c4890000000d49444154789c6360000002000154a24f5d0000000049454e44ae426082")
        im = requests.post(f"{API}/clipboard/image", headers=h, files={"file": ("TEST_img.png", io.BytesIO(png), "image/png")}).json()
        assert im["kind"] == "image" and im["file_id"]
        ids = [x["id"] for x in api.get(f"{API}/clipboard").json()]
        assert {t["id"], l["id"], im["id"]} <= set(ids)
        assert not {t["id"], l["id"]} & {x["id"] for x in api2.get(f"{API}/clipboard").json()}
        api2.delete(f"{API}/clipboard/{t['id']}")
        assert t["id"] in [x["id"] for x in api.get(f"{API}/clipboard").json()]
        for c in (t, l, im):
            assert api.delete(f"{API}/clipboard/{c['id']}").status_code == 200
        api.delete(f"{API}/cloud/{im['file_id']}")
        assert not {t["id"], l["id"], im["id"]} & {x["id"] for x in api.get(f"{API}/clipboard").json()}

    def test_clip_to_pc_graceful(self, api, pc):
        t = api.post(f"{API}/clipboard", json={"text": "TEST_pc"}).json()
        r = api.post(f"{API}/clipboard/{t['id']}/to-pc", json={"device_id": pc["id"]})
        api.delete(f"{API}/clipboard/{t['id']}")
        assert r.status_code < 500 or r.status_code == 502, r.status_code
        print("clip to-pc:", r.status_code, r.text[:200])


# --- Credenciales ---
class TestCredentials:
    def test_crud_never_leaks_secret(self, api, api2, mdb):
        c = api.post(f"{API}/credentials", json={"name": "TEST_cred", "site": "https://x.com", "username": "u1", "password": "S3cret!"}).json()
        assert c["has_password"] is True and "password" not in c and "secret" not in c
        raw = mdb.credentials.find_one({"id": c["id"]})
        assert raw["secret"] and "S3cret!" not in raw["secret"]
        lst = api.get(f"{API}/credentials")
        assert "S3cret!" not in lst.text and '"secret"' not in lst.text and '"password"' not in lst.text
        assert any(x["id"] == c["id"] for x in lst.json())
        assert all(x["id"] != c["id"] for x in api2.get(f"{API}/credentials").json())
        assert api2.put(f"{API}/credentials/{c['id']}", json={"name": "hack"}).status_code == 404
        e = api.put(f"{API}/credentials/{c['id']}", json={"name": "TEST_cred2", "site": "", "username": "u2", "password": ""}).json()
        assert e["name"] == "TEST_cred2" and e["username"] == "u2" and e["has_password"] is True
        assert mdb.credentials.find_one({"id": c["id"]})["secret"] == raw["secret"]
        api2.delete(f"{API}/credentials/{c['id']}")
        assert mdb.credentials.find_one({"id": c["id"]}) is not None
        assert api.delete(f"{API}/credentials/{c['id']}").status_code == 200
        assert all(x["id"] != c["id"] for x in api.get(f"{API}/credentials").json())
        assert api.put(f"{API}/credentials/{c['id']}", json={"name": "x"}).status_code == 404


# --- PC-to-PC transfer ---
def test_transfer_pc_to_pc(api, pc):
    dst = "/root/kt/files/TEST_copia.raw"
    r = api.post(f"{API}/transfers", json={"src_device": pc["id"], "src_path": "/root/kt/files/foto1.raw",
                                            "dst_device": pc["id"], "dst_path": dst})
    assert r.status_code == 200, r.text
    tid = r.json()["id"]
    t = None
    for _ in range(40):
        t = next((x for x in api.get(f"{API}/transfers").json() if x["id"] == tid), None)
        if t and t["status"] in ("done", "error", "failed"):
            break
        time.sleep(0.5)
    assert t["status"] == "done", t
    assert open(dst, "rb").read() == open("/root/kt/files/foto1.raw", "rb").read()
    os.remove(dst)
