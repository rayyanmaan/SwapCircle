"""The refresh cookie's path follows AUTH_COOKIE_PATH, for set and clear alike."""
from fastapi import Response

from services import auth_service


def test_cookie_uses_default_auth_path():
    response = Response()
    auth_service.set_auth_cookie(response, "tok")
    assert "Path=/auth;" in response.headers["set-cookie"]


def test_cookie_set_and_clear_use_configured_path(monkeypatch):
    monkeypatch.setattr(auth_service.settings, "auth_cookie_path", "/api/auth")

    set_response = Response()
    auth_service.set_auth_cookie(set_response, "tok")
    assert "Path=/api/auth;" in set_response.headers["set-cookie"]

    clear_response = Response()
    auth_service.clear_auth_cookie(clear_response)
    cleared = clear_response.headers["set-cookie"]
    assert "Path=/api/auth;" in cleared
    assert "Max-Age=0" in cleared
