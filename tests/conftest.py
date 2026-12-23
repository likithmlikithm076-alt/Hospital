import re

import pytest

from app import create_app
from app.extensions import db
from app.seed import seed_demo_data


@pytest.fixture()
def app():
    application = create_app("testing")
    with application.app_context():
        db.create_all()
        seed_demo_data()
        yield application
        db.session.remove()
        db.drop_all()


@pytest.fixture()
def client(app):
    return app.test_client()


def get_csrf_token(client, url: str) -> str:
    resp = client.get(url)
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    match = re.search(r'name="csrf_token"[^>]*value="([^"]+)"', html)
    assert match, f"CSRF token not found on {url}"
    return match.group(1)


def login_as(client, email: str, password: str):
    token = get_csrf_token(client, "/auth/login")
    return client.post(
        "/auth/login",
        data={"csrf_token": token, "email": email, "password": password},
        follow_redirects=True,
    )
