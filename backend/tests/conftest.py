import json
import os
import subprocess

import pytest
import requests
from dotenv import load_dotenv

load_dotenv("/app/frontend/.env")
load_dotenv("/app/backend/.env")
BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")


def _token(email=None):
    args = ["python", "/app/scripts/clerk_test_token.py"] + ([email] if email else [])
    out = subprocess.run(args, capture_output=True, text=True, cwd="/app", timeout=60).stdout
    return json.loads(out.strip().splitlines()[-1])


@pytest.fixture(scope="session")
def tok():
    return _token()


@pytest.fixture(scope="session")
def api(tok):
    s = requests.Session()
    s.headers.update({"Authorization": f"Bearer {tok['token']}", "Content-Type": "application/json"})
    return s


@pytest.fixture(scope="session")
def api2():
    t = _token("other+clerk_test@example.com")
    s = requests.Session()
    s.headers.update({"Authorization": f"Bearer {t['token']}", "Content-Type": "application/json"})
    return s


@pytest.fixture(scope="session")
def pc(api):
    devs = api.get(f"{BASE_URL}/api/devices").json()
    d = next((d for d in devs if d["name"] == "PC Prueba" and not d["revoked"]), None)
    if not d or not d["online"]:
        pytest.skip("PC Prueba not online")
    return d


@pytest.fixture(scope="session")
def mdb():
    from pymongo import MongoClient
    return MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
