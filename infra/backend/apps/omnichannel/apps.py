from django.apps import AppConfig


class OmnichannelConfig(AppConfig):
    name = "apps.omnichannel"
    verbose_name = "Omnicanal"

    def ready(self):
        from . import services

        services.register()
