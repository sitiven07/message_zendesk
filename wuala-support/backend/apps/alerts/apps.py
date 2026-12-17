from django.apps import AppConfig


class AlertsConfig(AppConfig):
    name = "apps.alerts"
    verbose_name = "Alertas"

    def ready(self):
        from . import hooks

        hooks.register()
