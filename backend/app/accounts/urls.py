from django.urls import path
from rest_framework_simplejwt.views import TokenRefreshView

from app.accounts.views import (
    UserListView,
    RegisterView,
    ProfileView,
    LoginView,
    SSOLoginView,
    SSOCallbackView,
    SSOCompleteView,
    SSOLogoutView,
)

urlpatterns = [
    path("users/", UserListView.as_view(), name="user-list"),
    path("register/", RegisterView.as_view()),
    path("profile/", ProfileView.as_view()),
    path("login/", LoginView.as_view()),
    path("token/refresh/", TokenRefreshView.as_view(), name="token-refresh"),
    path("sso/login/", SSOLoginView.as_view(), name="sso-login"),
    path("sso/callback/", SSOCallbackView.as_view(), name="sso-callback"),
    path("sso/complete/", SSOCompleteView.as_view(), name="sso-complete"),
    path("sso/logout/", SSOLogoutView.as_view(), name="sso-logout"),
]
