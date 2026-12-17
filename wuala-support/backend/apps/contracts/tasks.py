"""Tareas de contratos (cola `ingest`, AD-09)."""

from celery import shared_task

from apps.conversations.dispatch import run_resilient


@shared_task(bind=True)
def complete_validation(self, validation_id: int):
    """BR-CT-05: termina una validación que excedió el presupuesto síncrono."""
    from . import services

    def run():
        validation = services.complete_validation(validation_id)
        return validation.status if validation else "skipped"

    return run_resilient(self, run, on_exhausted=lambda: None, label=f"complete_validation {validation_id}")
