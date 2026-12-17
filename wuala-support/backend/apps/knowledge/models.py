"""
Catálogo del menú y base de conocimiento (diagrama "Base de conocimiento nivel 1").

Category       = las 5 opciones del menú principal (Técnica, Operativa, Legal,
                 Financiera, Información).
Topic          = cada caja azul debajo de una opción.
Article        = contenido informativo que alimenta a la IA.
CorrectionRule = reglas operativas: "si el caso cumple X → aplicar corrección Y
                 en la API de Wuala (OpenAPI)". Se editan en el admin.
"""

from django.core.exceptions import ValidationError
from django.db import models


class Category(models.Model):
    code = models.SlugField(unique=True)
    name = models.CharField(max_length=80)
    option_number = models.PositiveSmallIntegerField(unique=True)
    description = models.CharField(max_length=255, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["option_number"]
        verbose_name_plural = "categories"

    def __str__(self):
        return f"{self.option_number}. {self.name}"


class Topic(models.Model):
    class Handler(models.TextChoices):
        KNOWLEDGE = "kb", "IA + Base de conocimiento"
        CANCEL_ORDER = "op_cancel", "Operación: cancelación de pedido"
        CHANGE_SLOT = "op_change_slot", "Operación: cambio de franja horaria"
        FINISH_ORDER = "op_finish", "Operación: finalización de pedido"

    category = models.ForeignKey(Category, on_delete=models.CASCADE, related_name="topics")
    code = models.SlugField(unique=True)
    name = models.CharField(max_length=120)
    order = models.PositiveSmallIntegerField(default=0)
    handler = models.CharField(max_length=20, choices=Handler.choices, default=Handler.KNOWLEDGE)
    # Datos a consultar en Wuala antes de evaluar reglas. Ej.:
    # [{"name": "order", "operation": "getOrder", "params": {"orderId": "{order_id}"}}]
    facts = models.JSONField(default=list, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["category__option_number", "order", "id"]

    def __str__(self):
        return f"{self.category.name} / {self.name}"

    def clean(self):
        from apps.integrations.schemas import validate_facts

        try:
            validate_facts(self.facts)
        except ValidationError as exc:
            raise ValidationError({"facts": exc.messages}) from exc

    @property
    def is_operation(self):
        return self.handler != self.Handler.KNOWLEDGE

    @property
    def requires_order_id(self):
        return self.is_operation

    @property
    def requires_slot(self):
        return self.handler == self.Handler.CHANGE_SLOT


class Article(models.Model):
    topic = models.ForeignKey(Topic, on_delete=models.CASCADE, related_name="articles")
    title = models.CharField(max_length=200)
    body = models.TextField(help_text="Respuesta de cara al cliente / contexto para la IA")
    keywords = models.CharField(max_length=500, blank=True, help_text="Separadas por coma")
    is_active = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["topic", "id"]

    def __str__(self):
        return self.title

    def keyword_set(self):
        return {k.strip().lower() for k in self.keywords.split(",") if k.strip()}


class CorrectionRule(models.Model):
    """
    Regla de la base de conocimiento para temas operativos.

    Se evalúan en orden de `priority`; gana la primera cuyas `conditions`
    se cumplan TODAS (lista vacía = siempre). Formato de condición:
        {"fact": "grilla.managed_by_wualer", "op": "eq", "value": true}
    ops: eq, ne, in, not_in, exists, missing, gt, gte, lt, lte, contains

    Plantillas: en `params`, `body` y `customer_message` se puede usar
    {order_id}, {slot}, {conversation_id} o cualquier hecho: {order.status}.
    """

    class Action(models.TextChoices):
        API = "api", "Aplicar corrección en API Wuala"
        REPLY = "reply", "Solo responder al cliente"
        REDIRECT = "redirect", "Redirigir a otra opción del menú"
        ESCALATE = "escalate", "Escalar a agente"

    topic = models.ForeignKey(Topic, on_delete=models.CASCADE, related_name="rules")
    name = models.CharField(max_length=120)
    priority = models.PositiveSmallIntegerField(default=100, help_text="Menor = se evalúa primero")
    conditions = models.JSONField(default=list, blank=True)
    action = models.CharField(max_length=10, choices=Action.choices, default=Action.API)
    operation_id = models.CharField(max_length=80, blank=True, help_text="operationId del spec OpenAPI de Wuala")
    params = models.JSONField(default=dict, blank=True, help_text="Parámetros de ruta/query")
    body = models.JSONField(default=dict, blank=True, help_text="Cuerpo JSON de la petición")
    redirect_category = models.SlugField(blank=True, help_text="Código de categoría para action=redirect")
    requires_approval = models.BooleanField(
        default=False, help_text="Si está activo, un agente debe aprobar la corrección antes de ejecutarla"
    )
    customer_message = models.TextField(help_text="Mensaje al cliente cuando se aplica la regla")
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["topic", "priority", "id"]

    def __str__(self):
        return f"{self.topic.name} → {self.name}"

    def clean(self):
        from apps.integrations.schemas import validate_conditions, validate_object

        errors: dict[str, list[str]] = {}
        for field, check in (
            ("conditions", validate_conditions),
            ("params", lambda v: validate_object(v, "params")),
            ("body", lambda v: validate_object(v, "body")),
        ):
            try:
                check(getattr(self, field))
            except ValidationError as exc:
                errors[field] = exc.messages
        if self.action == self.Action.API and not self.operation_id:
            errors["operation_id"] = ["Obligatorio cuando la acción es 'api'."]
        if self.action == self.Action.REDIRECT and not self.redirect_category:
            errors["redirect_category"] = ["Obligatorio cuando la acción es 'redirect'."]
        if errors:
            raise ValidationError(errors)
