"""Tareas de contratos (cola `ingest`, AD-09)."""

from celery import shared_task

from apps.conversations.dispatch import run_resilient


@shared_task(bind=True, max_retries=2)
def complete_validation(self, validation_id: int):
    """BR-CT-05: termina una validación que excedió el presupuesto síncrono.

    Es idempotente: `services.complete_validation` solo toca validaciones en `pending`.
    """
    from . import services

    def run():
        validation = services.complete_validation(validation_id)
        return validation.status if validation else "skipped"

    return run_resilient(self, run, on_exhausted=lambda: None, label=f"complete_validation {validation_id}")


@shared_task
def purge_contract_data() -> int:
    """BR-RT-01: retención de validaciones (30 días). Es idempotente: solo toca las no purgadas."""
    from . import services

    return services.purge()
