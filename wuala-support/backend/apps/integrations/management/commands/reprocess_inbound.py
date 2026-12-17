"""Reprocesa pedidos de webhook `failed` (operación manual tras corregir la causa)."""

from django.core.management.base import BaseCommand, CommandError

from apps.integrations import inbox, ingest


class Command(BaseCommand):
    help = "Vuelve a encolar pedidos de webhook en estado failed (nunca toca los done)."

    def add_arguments(self, parser):
        parser.add_argument("request_ids", nargs="+", help="request_id (UUID) de cada pedido")

    def handle(self, *args, **opts):
        errors = 0
        for public_id in opts["request_ids"]:
            try:
                req = inbox.reset_for_reprocess(public_id)
            except Exception as exc:  # noqa: BLE001 - se informa por pedido y se sigue
                errors += 1
                self.stderr.write(f"{public_id}: {exc}")
                continue
            queued = ingest.enqueue(req.id)
            self.stdout.write(f"{public_id}: {'encolado' if queued else 'pendiente del barrido (broker caído)'}")
        if errors:
            raise CommandError(f"{errors} pedido(s) no se pudieron reprocesar")
