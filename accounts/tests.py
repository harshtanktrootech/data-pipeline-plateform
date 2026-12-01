import pytest
from django.urls import reverse
from django.contrib.auth.models import AnonymousUser, User
from accounts.permissions import (
    IsAdmin,
    IsOperator,
    CanManagePipeline,
    CanExecutePipeline,
)


# Helper fixture: creates a request with a user attached in 1 line

@pytest.fixture
def req(rf):
    """Helper fixture: returns a request with user attached (defaults to AnonymousUser)."""
    def _create(user=None):
        request = rf.get("/")
        request.user = user if user is not None else AnonymousUser()
        return request
    return _create


# 1. IsAdmin Permission (Admin / Superuser only)

def test_is_admin(req, admin_user, user):
    perm = IsAdmin()

    assert perm.has_permission(req(admin_user), None) is True
    assert perm.has_permission(req(user), None) is False
    assert perm.has_permission(req(), None) is False  # Anonymous


# 2. IsOperator Permission (Operator group only)

def test_is_operator(req, operator_user, admin_user, user):
    perm = IsOperator()

    assert perm.has_permission(req(operator_user), None) is True
    assert perm.has_permission(req(admin_user), None) is False
    assert perm.has_permission(req(user), None) is False


# 3. CanManagePipeline (Admin can create/edit pipelines, Operators cannot)

def test_can_manage_pipeline(req, admin_user, operator_user, sample_pipeline):
    perm = CanManagePipeline()

    # Admin is allowed
    assert perm.has_permission(req(admin_user), None) is True
    assert perm.has_object_permission(req(admin_user), None, sample_pipeline) is True

    # Operator is blocked
    assert perm.has_permission(req(operator_user), None) is False
    assert perm.has_object_permission(req(operator_user), None, sample_pipeline) is False


# 4. CanExecutePipeline (Both Admin and Operator can run pipelines)

def test_can_execute_pipeline(req, admin_user, operator_user, viewer_user, user):
    perm = CanExecutePipeline()

    # Allowed
    assert perm.has_permission(req(admin_user), None) is True
    assert perm.has_permission(req(operator_user), None) is True

    # Denied
    assert perm.has_permission(req(viewer_user), None) is False
    assert perm.has_permission(req(user), None) is False


# 5. Login & User Management API (/login/ and /api/accounts/users/)

def test_login_view(client, user):
    """Wrong password stays on login page; right password redirects to pipelines."""
    login_url = reverse("login-page")

    # Wrong password
    bad_resp = client.post(login_url, {"username": user.username, "password": "wrong"})
    assert bad_resp.status_code == 200

    # Correct password (from conftest.py)
    ok_resp = client.post(login_url, {"username": user.username, "password": "password123"})
    assert ok_resp.status_code == 302
    assert reverse("pipeline-list-page") in ok_resp.url


def test_user_api_blocks_non_admin(api_client, operator_user):
    """Non-admins cannot access user management API (403 Forbidden)."""
    api_client.force_authenticate(user=operator_user)

    response = api_client.get(reverse("user-list"))
    assert response.status_code == 403


def test_user_api_admin_creates_user(api_client, admin_user):
    """Admin can create a new user with an assigned role via API."""
    api_client.force_authenticate(user=admin_user)
    payload = {
        "username": "new_op",
        "email": "new_op@example.com",
        "password": "password123",
        "role": "Operator",
    }

    response = api_client.post(reverse("user-list"), payload, format="json")

    assert response.status_code == 201
    assert response.json()["role"] == "Operator"
    assert User.objects.filter(username="new_op", groups__name="Operator").exists()


def test_user_api_admin_cannot_delete_self(api_client, admin_user):
    """Safety rule: Admin cannot delete their own account (400)."""
    api_client.force_authenticate(user=admin_user)

    response = api_client.delete(reverse("user-detail", args=[admin_user.id]))

    assert response.status_code == 400
    assert User.objects.filter(id=admin_user.id).exists()


def test_user_api_admin_cannot_demote_self(api_client, admin_user):
    """Safety rule: Admin cannot downgrade their own Admin role (400)."""
    api_client.force_authenticate(user=admin_user)

    response = api_client.patch(
        reverse("user-detail", args=[admin_user.id]),
        {"role": "Viewer"},
        format="json",
    )

    assert response.status_code == 400


def test_jwt_login_api(api_client, user):
    """Valid user credentials return JWT access and refresh tokens."""
    response = api_client.post(
        reverse("token_obtain_pair"),
        {"username": user.username, "password": "password123"},
        format="json",
    )

    assert response.status_code == 200
    assert "access" in response.json()
    assert "refresh" in response.json()
