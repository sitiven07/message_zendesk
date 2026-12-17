from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers, viewsets
from rest_framework.permissions import SAFE_METHODS, BasePermission

from .models import Article, Category, CorrectionRule, Topic


class SupervisorWrite(BasePermission):
    """Agentes leen; supervisores (o staff) editan la base de conocimiento."""

    def has_permission(self, request, view):
        user = request.user
        if not (user and user.is_authenticated):
            return False
        if request.method in SAFE_METHODS:
            return True
        agent = getattr(user, "agent", None)
        return user.is_staff or bool(agent and agent.is_supervisor)


class FullCleanMixin:
    """Ejecuta `Model.clean()` también desde la API (no solo en el admin)."""

    def validate(self, attrs):
        attrs = super().validate(attrs)
        model = self.Meta.model
        plain = {f.name for f in model._meta.concrete_fields if not f.is_relation}
        values = {n: getattr(self.instance, n) for n in plain} if self.instance is not None else {}
        values.update({k: v for k, v in attrs.items() if k in plain})
        try:
            model(**values).clean()
        except DjangoValidationError as exc:
            detail = exc.message_dict if hasattr(exc, "error_dict") else exc.messages
            raise serializers.ValidationError(detail) from exc
        return attrs


class TopicSerializer(FullCleanMixin, serializers.ModelSerializer):
    class Meta:
        model = Topic
        fields = ["id", "code", "name", "order", "handler", "facts", "is_active", "category"]


class CategorySerializer(serializers.ModelSerializer):
    topics = TopicSerializer(many=True, read_only=True)

    class Meta:
        model = Category
        fields = ["id", "code", "name", "option_number", "description", "is_active", "topics"]


class ArticleSerializer(serializers.ModelSerializer):
    class Meta:
        model = Article
        fields = ["id", "topic", "title", "body", "keywords", "is_active", "updated_at"]


class RuleSerializer(FullCleanMixin, serializers.ModelSerializer):
    class Meta:
        model = CorrectionRule
        fields = "__all__"


class CategoryViewSet(viewsets.ModelViewSet):
    queryset = Category.objects.prefetch_related("topics")
    serializer_class = CategorySerializer
    permission_classes = [SupervisorWrite]
    pagination_class = None


class ArticleViewSet(viewsets.ModelViewSet):
    queryset = Article.objects.select_related("topic")
    serializer_class = ArticleSerializer
    permission_classes = [SupervisorWrite]


class RuleViewSet(viewsets.ModelViewSet):
    queryset = CorrectionRule.objects.select_related("topic")
    serializer_class = RuleSerializer
    permission_classes = [SupervisorWrite]
