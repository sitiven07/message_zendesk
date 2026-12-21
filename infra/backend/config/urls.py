from django.conf import settings
from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

from apps.widgets import views as widgets

from .health import health, ready

if settings.ADMIN_REQUIRE_MFA:
    # Admin solo con sesión verificada por TOTP (SECURITY-12). Los dispositivos
    # TOTP se dan de alta desde el propio admin (django_otp.plugins.otp_totp).
    from django_otp.admin import OTPAdminSite

    admin.site.__class__ = OTPAdminSite

urlpatterns = [
    path("admin/", admin.site.urls),
    path("health/", health),
    path("api/health/ready/", ready),
    path("api/auth/", include("apps.accounts.urls")),
    path("api/", include("apps.conversations.urls")),
    path("api/knowledge/", include("apps.knowledge.urls")),
    # API v1 (amendment-1) + documentación OpenAPI (en producción solo staff, NFR-S27).
    path("api/v1/", include("config.urls_v1")),
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="api-docs"),
    # U2: página del iframe del widget (publicada por el origen del widget vía proxy).
    path("embed/frame/<str:key>/", widgets.frame, name="widget-frame"),
]

if settings.DEBUG:
    # Solo desarrollo: uvicorn no sirve estáticos (admin). En producción: collectstatic + nginx/CDN.
    from django.contrib.staticfiles.urls import staticfiles_urlpatterns

    urlpatterns += staticfiles_urlpatterns()
