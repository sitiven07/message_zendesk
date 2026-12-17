from django.apps import AppConfig


class ContractsConfig(AppConfig):
    name = "apps.contracts"
    verbose_name = "Contratos de validación"

    def ready(self):
        from . import handlers

        handlers.register()
