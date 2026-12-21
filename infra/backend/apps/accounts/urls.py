from django.urls import path
from rest_framework_simplejwt.views import TokenRefreshView

from .views import ThrottledTokenObtainPairView, me

urlpatterns = [
    path("token/", ThrottledTokenObtainPairView.as_view()),
    path("refresh/", TokenRefreshView.as_view()),
    path("me/", me),
]
