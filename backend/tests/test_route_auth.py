"""배포 전 확인: 로그인 없이 열리는 API 는 로그인과 상태 확인뿐이다 (FR-169, NFR-007)."""
import pytest
from app.main import app
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient

PUBLIC = {("POST", "/api/auth/login"), ("GET", "/health")}


def _routes(routes):
    for route in routes:
        if isinstance(route, APIRoute):
            yield route
        elif hasattr(route, "original_router"):
            yield from _routes(route.original_router.routes)


def _guards(dependant):
    for sub in dependant.dependencies:
        yield getattr(sub.call, "__qualname__", "")
        yield from _guards(sub)


def test_every_route_requires_credentials():
    guards = ("get_actor", "require.<locals>.dep", "require_merge_manager", "get_field_note_author")
    open_routes = {
        (method, route.path)
        for route in _routes(app.routes)
        for method in route.methods
        if not any(name in guards for name in _guards(route.dependant))
    }
    assert open_routes == PUBLIC


@pytest.mark.parametrize("method,path", [
    ("get", "/api/participants"),
    ("get", "/api/surveys/unlinked"),
    ("get", "/api/field-notes/recent"),
    ("post", "/api/surveys/import"),
    ("post", "/api/events/E01/roster"),
])
def test_anonymous_request_is_rejected(method, path):
    # 서버 시작 작업(lifespan) 없이 호출한다: 인증에서 먼저 막혀야 한다
    app.state.db_engine = None
    assert getattr(TestClient(app), method)(path).status_code == 401
