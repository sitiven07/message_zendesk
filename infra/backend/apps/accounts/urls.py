from django.urls import path
from rest_framework_simplejwt.views import TokenRefreshView

from .views import AgentListView, AgentRoleView, ThrottledTokenObtainPairView, me

urlpatterns = [
    path("token/", ThrottledTokenObtainPairView.as_view()),
    path("refresh/", TokenRefreshView.as_view()),
    path("me/", me),
    path("agents/", AgentListView.as_view(), name="auth-agents"),
    path("agents/<int:pk>/role", AgentRoleView.as_view(), name="auth-agent-role"),
]
