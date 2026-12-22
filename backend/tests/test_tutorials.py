"""In-app tutorial: what each student has already seen is kept on the account."""
from .offline_app import ADMIN_PW, app_client  # noqa: F401  (pytest fixture)


def _code(client, code):
    tok = client.post("/api/admin/login", json={"password": ADMIN_PW}).json()["token"]
    r = client.post("/api/access-codes", json={"client_name": "T", "code": code}, headers={"X-Admin-Token": tok})
    assert r.status_code == 200, r.text


def test_seen_is_saved_per_student(app_client):
    client, _ = app_client
    _code(client, "TUTA1"); _code(client, "TUTB1")
    assert client.get("/api/student/TUTA1/tutorials").json() == {"seen": []}
    assert client.post("/api/student/TUTA1/tutorials/tour").status_code == 200
    assert client.post("/api/student/tuta1/tutorials/sim").status_code == 200
    assert client.get("/api/student/TUTA1/tutorials").json() == {"seen": ["tour", "sim"]}
    assert client.get("/api/student/TUTB1/tutorials").json() == {"seen": []}


def test_unknown_code_or_name(app_client):
    client, _ = app_client
    _code(client, "TUTC1")
    assert client.get("/api/student/NOPE99/tutorials").status_code == 404
    assert client.post("/api/student/TUTC1/tutorials/other").status_code == 404


def test_kept_when_the_student_changes_the_code(app_client):
    client, _ = app_client
    _code(client, "TUTD1")
    client.post("/api/student/TUTD1/tutorials/tour")
    r = client.post("/api/access-codes/change-own", json={"current_code": "TUTD1", "new_code": "TUTD2", "confirm_new_code": "TUTD2"})
    assert r.status_code == 200, r.text
    assert client.get("/api/student/TUTD2/tutorials").json() == {"seen": ["tour"]}
