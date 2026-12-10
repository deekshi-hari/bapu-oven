import pytest
from django.core.cache import cache
from rest_framework.test import APIClient

from apps.accounts.models import Role, User

PASSWORD = "Str0ng-Pass!2025"


@pytest.fixture(autouse=True)
def _clear_cache():
    # Login throttling counts attempts in the cache; start each test fresh.
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def make_user(db):
    def _make(username="cashier1", role=Role.CASHIER, **kwargs):
        return User.objects.create_user(username=username, password=PASSWORD, role=role, **kwargs)

    return _make


@pytest.fixture
def user(make_user):
    return make_user()


@pytest.fixture
def tokens(api_client, user):
    res = api_client.post("/api/v1/auth/login/", {"username": user.username, "password": PASSWORD})
    assert res.status_code == 200, res.data
    return res.data


@pytest.fixture
def auth_client(api_client, tokens):
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens['access']}")
    return api_client


# ---------------------------------------------------------------------------
# Users for each role, and an API client logged in as any user
# ---------------------------------------------------------------------------
@pytest.fixture
def owner_user(make_user):
    return make_user("owner_user", role=Role.OWNER)


@pytest.fixture
def manager_user(make_user):
    return make_user("manager_user", role=Role.MANAGER)


@pytest.fixture
def cashier_user(make_user):
    return make_user("cashier_user", role=Role.CASHIER)


@pytest.fixture
def employee_user(make_user):
    return make_user("employee_user", role=Role.EMPLOYEE)


@pytest.fixture
def client_as():
    """client_as(user) → an APIClient with a fresh access token for `user`
    (tokens are issued directly, so login throttling isn't used up)."""
    from apps.accounts.services import issue_tokens

    def _client(user):
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {issue_tokens(user)['access']}")
        return client

    return _client
