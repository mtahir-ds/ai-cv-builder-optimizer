"""API tests for both paths, with a fake model and in-memory storage."""

import pytest
from fastapi.testclient import TestClient

from app import main, store
from app.api import security
from app.config import Settings
from app.llm import LLMError

JD = ("Backend developer wanted. Required: Python and Docker. You will design REST APIs, "
      "write tests and review code with our small friendly team.")
CV = b"Sara Example\nsara@example.com\nExperience\nDeveloper at Contoso since 2023. Built REST APIs in Python.\n" * 2


@pytest.fixture
def client(monkeypatch, fake_llm):
    settings = Settings(_env_file=None, database_url=None, rate_limit_per_minute=1000)
    monkeypatch.setattr(store, "get_settings", lambda: settings)
    security._hits.clear()
    with TestClient(main.create_app()) as test_client:
        test_client.llm = fake_llm
        yield test_client


def start(client, **files):
    return client.post("/api/sessions", data={"job_description": JD}, files=files or None)


def test_path_a_from_start_to_download_and_delete(client):
    response = start(client)
    assert response.status_code == 201
    body = response.json()
    assert (body["path"], body["status"], body["question"]["number"]) == ("build", "interviewing", 1)
    url = f"/api/sessions/{body['session_id']}"

    assert client.post(f"{url}/generate", json={}).status_code == 409      # too early
    assert client.get(f"{url}/files/pdf").status_code == 409

    assert client.post(f"{url}/answers", json={"answer": "I know Python"}).status_code == 200
    assert client.post(f"{url}/answers", json={"finish": True}).json()["status"] == "review"

    edit = {"full_name": "Sara Example", "entries": [], "facts": [
        {"id": "F1", "category": "skill", "text": "Python"},
        {"id": "F2", "category": "skill", "text": "Docker"}]}
    done = client.post(f"{url}/generate", json={"profile": edit})
    assert done.status_code == 201 and done.json()["status"] == "completed"
    assert done.json()["profile"]["facts"][1]["source"]["origin"] == "edit"
    assert "40%" not in str(done.json()["document"])                       # fabrication removed

    pdf = client.get(f"{url}/files/pdf?template=modern")
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
    assert client.get(f"{url}/files/docx").content.startswith(b"PK")

    assert client.delete(url).status_code == 204
    assert client.get(url).status_code == 404


def test_path_b_with_a_cv_has_scores(client):
    client.llm["done_after"] = 0
    body = start(client, cv_file=("cv.txt", CV)).json()
    assert body["path"] == "optimize" and "before" in body["ats"]
    done = client.post(f"/api/sessions/{body['session_id']}/generate", json={}).json()
    assert {"before", "after"} <= set(done["ats"])


@pytest.mark.parametrize("files, data, status", [
    (None, {"job_description": ""}, 400),
    ({"cv_file": ("cv.exe", b"MZ")}, {"job_description": JD}, 415),
    ({"cv_file": ("cv.pdf", b"%PDF-" + b"0" * (6 * 1024 * 1024))}, {"job_description": JD}, 413),
    ({"cv_file": ("cv.txt", b"hi")}, {"job_description": JD}, 400),
])
def test_bad_input_has_the_right_status(client, files, data, status):
    response = client.post("/api/sessions", data=data, files=files)
    assert response.status_code == status
    assert set(response.json()["error"]) >= {"code", "message"}


def test_not_a_job_description_is_400(client):
    client.llm["is_job"] = False
    assert start(client).status_code == 400


def test_unknown_session_is_404_and_bad_body_is_422(client):
    assert client.get("/api/sessions/nope").status_code == 404
    response = client.post("/api/sessions/nope/answers", json={"answer": 5})
    assert response.status_code == 422


def test_llm_outage_is_503_and_the_session_can_resume(client):
    client.llm["error"] = LLMError("down")
    response = start(client)
    assert response.status_code == 503
    session_id = response.json()["error"]["session_id"]

    client.llm["error"] = None
    assert client.get(f"/api/sessions/{session_id}").json()["status"] == "stalled"
    assert client.post(f"/api/sessions/{session_id}/retry").json()["status"] == "interviewing"


def test_outage_mid_interview_keeps_the_answer(client):
    url = f"/api/sessions/{start(client).json()['session_id']}"
    client.llm["error"] = LLMError("down")
    assert client.post(f"{url}/answers", json={"answer": "Python"}).status_code == 503
    client.llm["error"] = None
    resumed = client.post(f"{url}/retry").json()
    assert resumed["question"]["number"] == 2 and resumed["profile"]["facts"]


def test_rate_limit_is_429(client, monkeypatch):
    monkeypatch.setattr(security, "get_settings", lambda: Settings(_env_file=None, rate_limit_per_minute=1))
    security._hits.clear()
    start(client)
    assert start(client).status_code == 429
