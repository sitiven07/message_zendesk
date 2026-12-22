from django.conf import settings
from django.db import models


class Agent(models.Model):
    """Perfil de agente de soporte (reemplaza el rol de Zendesk)."""

    class Status(models.TextChoices):
        ONLINE = "online", "Disponible"
        AWAY = "away", "Ausente"
        OFFLINE = "offline", "Desconectado"

    class Level(models.IntegerChoices):
        N1 = 1, "Nivel 1"
        N2 = 2, "Nivel 2"
        N3 = 3, "Nivel 3"

    class Role(models.TextChoices):
        ADMIN = "admin", "Administrador"
        OPERATOR = "operator", "Operador"

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="agent")
    level = models.PositiveSmallIntegerField(choices=Level.choices, default=Level.N3)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.OFFLINE, db_index=True)
    max_concurrent = models.PositiveSmallIntegerField(default=5)
    # Vacío = atiende todas las categorías.
    categories = models.ManyToManyField("knowledge.Category", blank=True, related_name="agents")
    is_supervisor = models.BooleanField(default=False)
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.OPERATOR)
    last_seen_at = models.DateTimeField(null=True, blank=True)
    last_assigned_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = [models.Index(fields=["status", "level"])]

    def __str__(self):
        return self.display_name

    @property
    def display_name(self):
        return self.user.get_full_name() or self.user.get_username()
