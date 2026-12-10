"""The Swagger/OpenAPI documentation: complete, valid, served, and docs/openapi.yaml up to date."""

import io
from pathlib import Path

import pytest
import yaml
from django.conf import settings
from django.core.management import call_command

SCHEMA_FILE = Path(settings.BASE_DIR) / "docs" / "openapi.yaml"
REGENERATE = "python manage.py spectacular --file docs/openapi.yaml --validate --fail-on-warn"
ERROR_REF = "#/components/schemas/ErrorResponse"
METHODS = {"get", "post", "put", "patch", "delete"}


def generate() -> str:
    out = io.StringIO()
    call_command("spectacular", "--validate", "--fail-on-warn", stdout=out)
    return out.getvalue()


@pytest.fixture(scope="module")
def schema():
    return yaml.safe_load(generate())


def operations(schema):
    for path, item in schema["paths"].items():
        for method, op in item.items():
            if method in METHODS:
                yield f"{method.upper()} {path}", op


def test_schema_is_valid_and_has_no_warnings():
    generate()  # raises on validation errors or warnings


def test_committed_schema_file_is_up_to_date():
    assert SCHEMA_FILE.read_text(encoding="utf-8") == generate(), (
        f"docs/openapi.yaml is out of date. Regenerate it with:\n    {REGENERATE}"
    )


def test_every_operation_is_documented(schema):
    tag_names = {t["name"] for t in schema["tags"]}
    for name, op in operations(schema):
        assert op.get("summary"), f"{name}: no summary"
        assert op.get("description"), f"{name}: no description"
        assert op.get("tags") and set(op["tags"]) <= tag_names, f"{name}: unknown tag"


def test_common_errors_are_documented(schema):
    for name, op in operations(schema):
        codes = set(op["responses"])
        secured = any(op.get("security") or [{}])
        params = op.get("parameters", [])
        assert "429" in codes, name
        if secured:
            assert {"401", "403"} <= codes, name
        if "requestBody" in op or any(p["in"] == "query" for p in params):
            assert "400" in codes, name
        if any(p["in"] == "path" for p in params):
            assert "404" in codes, name


def test_every_error_uses_the_error_format(schema):
    for name, op in operations(schema):
        for status, response in op["responses"].items():
            if status.startswith(("4", "5")) and response.get("content"):
                body = response["content"]["application/json"]
                assert body["schema"] == {"$ref": ERROR_REF}, f"{name} {status}"
                assert body.get("examples"), f"{name} {status}: no example"


def test_only_jwt_login_is_offered(schema):
    assert list(schema["components"]["securitySchemes"]) == ["jwtAuth"]


def test_public_endpoints_need_no_token(schema):
    public = {n for n, op in operations(schema) if not any(op.get("security") or [{}])}
    assert public == {
        "GET /api/v1/health/",
        "POST /api/v1/auth/login/",
        "POST /api/v1/auth/token/refresh/",
    }


def test_roles_path_uses_role_names(schema):
    assert "/api/v1/roles/{role}/" in schema["paths"]
    param = schema["paths"]["/api/v1/roles/{role}/"]["get"]["parameters"][0]
    assert set(param["schema"]["enum"]) == {"OWNER", "MANAGER", "CASHIER", "EMPLOYEE"}


@pytest.mark.parametrize("url", ["/api/docs/", "/api/redoc/", "/api/schema/"])
def test_docs_pages_are_served(client, url):
    assert client.get(url).status_code == 200


@pytest.mark.parametrize("url", ["/api/docs/", "/api/redoc/"])
def test_docs_work_offline(client, url):
    """Swagger UI / ReDoc files are served by us, never from a CDN."""
    html = client.get(url).content.decode()
    assert "cdn.jsdelivr.net" not in html and "unpkg.com" not in html
    assert "/static/drf_spectacular_sidecar/" in html


@pytest.mark.django_db
def test_api_docs_schema_builds(client):
    res = client.get("/api/schema/")
    assert res.status_code == 200
    assert b"/api/v1/auth/login/" in res.content
