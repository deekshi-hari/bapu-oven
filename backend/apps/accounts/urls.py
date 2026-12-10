"""
Routes for the accounts app, included at /api/v1/ by config/urls.py.

/api/v1/auth/...      login, tokens, own profile and password, Owner sign-up/reset
/api/v1/users/...     the Owner's staff screen (router)
/api/v1/roles/...     the Owner's roles & permission switches (router)

Who may call each route is documented on its view in views.py.
"""

from django.urls import include, path
from rest_framework.routers import SimpleRouter

from . import views

auth_patterns = [
    path("login/", views.LoginView.as_view(), name="login"),
    path("token/refresh/", views.RefreshView.as_view(), name="token_refresh"),
    path("logout/", views.LogoutView.as_view(), name="logout"),
    path("profile/", views.ProfileView.as_view(), name="profile"),
    path("change-password/", views.ChangePasswordView.as_view(), name="change_password"),
    path("signup/", views.SignupView.as_view(), name="signup"),
    path("forgot-password/", views.ForgotPasswordView.as_view(), name="forgot_password"),
    path("permissions/", views.PermissionCatalogView.as_view(), name="permission_catalogue"),
]

# users/            GET list                users/{id}/              GET, PATCH
# users/{id}/deactivate/  activate/  unlock/          POST
# roles/            GET list                roles/{role}/            GET, PATCH
# roles/{role}/reset/                                                POST
router = SimpleRouter()
router.register("users", views.UserViewSet, basename="user")
router.register("roles", views.RoleViewSet, basename="role")

urlpatterns = [
    path("auth/", include(auth_patterns)),
    *router.urls,
]
