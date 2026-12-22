from django.db import models
from django.db.models import Q


class Customer(models.Model):
    name = models.CharField(max_length=120)
    email = models.EmailField(blank=True)
    phone = models.CharField(max_length=30, blank=True)
    external_id = models.CharField(max_length=64, blank=True, db_index=True, help_text="ID Wualer / usuario")
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name


class Conversation(models.Model):
    """Un caso de soporte ("Apertura de caso")."""

    class Status(models.TextChoices):
        BOT = "bot", "Atendido por bot"
        QUEUED = "queued", "En cola"
        ASSIGNED = "assigned", "Asignado a agente"
        RESOLVED = "resolved", "Resuelto"
        CLOSED = "closed", "Cerrado"

    OPEN_STATUSES = (Status.BOT, Status.QUEUED, Status.ASSIGNED)

    customer = models.ForeignKey(Customer, on_delete=models.PROTECT, related_name="conversations")
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.BOT)

    # Estado del motor de flujo (ver apps/knowledge/engine.py)
    bot_state = models.CharField(max_length=32, default="start")
    category = models.ForeignKey("knowledge.Category", null=True, blank=True, on_delete=models.SET_NULL)
    topic = models.ForeignKey("knowledge.Topic", null=True, blank=True, on_delete=models.SET_NULL)
    attempts = models.PositiveSmallIntegerField(default=0, help_text="Respuestas NO del cliente")
    context = models.JSONField(default=dict, blank=True)

    required_level = models.PositiveSmallIntegerField(default=1)
    priority = models.PositiveSmallIntegerField(default=3, help_text="1 = más urgente")
    assigned_agent = models.ForeignKey(
        "accounts.Agent", null=True, blank=True, on_delete=models.SET_NULL, related_name="conversations"
    )
    escalation_reason = models.CharField(max_length=255, blank=True)
    csat = models.PositiveSmallIntegerField(null=True, blank=True)
    # U2 (aditivo): canal de origen y su hilo externo (teléfono / PSID). null = widget sin clave (P10).
    channel = models.ForeignKey(
        "omnichannel.Channel", null=True, blank=True, on_delete=models.SET_NULL, related_name="conversations"
    )
    external_thread_id = models.CharField(max_length=64, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    last_message_at = models.DateTimeField(null=True, blank=True)
    queued_at = models.DateTimeField(null=True, blank=True)
    assigned_at = models.DateTimeField(null=True, blank=True)
    resolved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-last_message_at"]
        indexes = [
            models.Index(fields=["status", "priority", "queued_at"], name="conv_queue_idx"),
            models.Index(fields=["assigned_agent", "status"], name="conv_agent_idx"),
            models.Index(fields=["status", "last_message_at"], name="conv_activity_idx"),
            models.Index(fields=["channel", "external_thread_id", "status"], name="conv_thread_idx"),
        ]

    def __str__(self):
        return f"#{self.pk} {self.customer}"

    @property
    def is_open(self):
        return self.status in self.OPEN_STATUSES


class Message(models.Model):
    class Sender(models.TextChoices):
        CUSTOMER = "customer", "Cliente"
        BOT = "bot", "Bot"
        AGENT = "agent", "Agente"
        SYSTEM = "system", "Sistema"

    class Visibility(models.TextChoices):
        PUBLIC = "public", "Público"
        INTERNAL = "internal", "Nota interna"

    conversation = models.ForeignKey(Conversation, on_delete=models.CASCADE, related_name="messages")
    sender_type = models.CharField(max_length=10, choices=Sender.choices)
    agent = models.ForeignKey("accounts.Agent", null=True, blank=True, on_delete=models.SET_NULL)
    body = models.TextField()
    # p.ej. {"options": [{"label": "Técnica", "value": "cat:tecnica"}]}
    payload = models.JSONField(default=dict, blank=True)
    visibility = models.CharField(max_length=10, choices=Visibility.choices, default=Visibility.PUBLIC)
    # Idempotencia: el cliente puede reintentar el envío sin duplicar.
    client_msg_id = models.CharField(max_length=64, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["id"]
        indexes = [models.Index(fields=["conversation", "id"], name="msg_conv_idx")]
        constraints = [
            models.UniqueConstraint(
                fields=["conversation", "client_msg_id"],
                condition=Q(client_msg_id__isnull=False),
                name="uniq_client_msg_per_conv",
            )
        ]

    def __str__(self):
        return f"{self.sender_type}#{self.pk} conv={self.conversation_id}"


class ConversationEvent(models.Model):
    """Bitácora / línea de tiempo (escalamientos, asignaciones, pasos de integración)."""

    conversation = models.ForeignKey(Conversation, on_delete=models.CASCADE, related_name="events")
    kind = models.CharField(max_length=40)
    data = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["id"]

    def __str__(self):
        return f"{self.kind} conv={self.conversation_id}"


class CannedResponse(models.Model):
    """Macros para los agentes."""

    title = models.CharField(max_length=120)
    shortcut = models.SlugField(unique=True)
    body = models.TextField()

    def __str__(self):
        return f"/{self.shortcut}"


class Ticket(models.Model):
    """Ticket de soporte con trazabilidad completa."""

    class Status(models.TextChoices):
        OPEN = "open", "Abierto"
        IN_PROGRESS = "in_progress", "En progreso"
        PENDING = "pending", "Pendiente"
        RESOLVED = "resolved", "Resuelto"
        CLOSED = "closed", "Cerrado"

    class Priority(models.IntegerChoices):
        LOW = 1, "Baja"
        MEDIUM = 2, "Media"
        HIGH = 3, "Alta"
        URGENT = 4, "Urgente"

    title = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.OPEN)
    priority = models.IntegerField(choices=Priority.choices, default=Priority.MEDIUM)
    conversation = models.ForeignKey(
        Conversation, null=True, blank=True, on_delete=models.SET_NULL, related_name="tickets"
    )
    assigned_to = models.ForeignKey(
        "accounts.Agent", null=True, blank=True, on_delete=models.SET_NULL, related_name="assigned_tickets"
    )
    created_by = models.ForeignKey(
        "accounts.Agent", null=True, blank=True, on_delete=models.SET_NULL, related_name="created_tickets"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    resolved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["status", "priority", "created_at"], name="ticket_queue_idx"),
            models.Index(fields=["assigned_to", "status"], name="ticket_agent_idx"),
        ]

    def __str__(self):
        return f"#{self.pk} {self.title}"


class TicketNote(models.Model):
    """Nota o comentario interno en un ticket."""

    ticket = models.ForeignKey(Ticket, on_delete=models.CASCADE, related_name="notes")
    author = models.ForeignKey(
        "accounts.Agent", null=True, blank=True, on_delete=models.SET_NULL, related_name="ticket_notes"
    )
    body = models.TextField()
    is_internal = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["id"]

    def __str__(self):
        return f"note#{self.pk} ticket={self.ticket_id}"
