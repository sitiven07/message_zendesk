from django.contrib import admin

from .models import Article, Category, CorrectionRule, Topic


class TopicInline(admin.TabularInline):
    model = Topic
    extra = 0
    fields = ("order", "code", "name", "handler", "is_active")


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("option_number", "name", "code", "is_active")
    inlines = [TopicInline]


class ArticleInline(admin.StackedInline):
    model = Article
    extra = 0


class RuleInline(admin.StackedInline):
    model = CorrectionRule
    extra = 0
    fields = (
        ("priority", "name", "is_active"),
        "conditions",
        ("action", "requires_approval"),
        ("operation_id", "redirect_category"),
        "params",
        "body",
        "customer_message",
    )


@admin.register(Topic)
class TopicAdmin(admin.ModelAdmin):
    list_display = ("name", "category", "handler", "order", "is_active")
    list_filter = ("category", "handler")
    inlines = [ArticleInline, RuleInline]


@admin.register(Article)
class ArticleAdmin(admin.ModelAdmin):
    list_display = ("title", "topic", "is_active", "updated_at")
    list_filter = ("topic__category", "is_active")
    search_fields = ("title", "body", "keywords")


@admin.register(CorrectionRule)
class CorrectionRuleAdmin(admin.ModelAdmin):
    list_display = ("topic", "priority", "name", "action", "operation_id", "requires_approval", "is_active")
    list_filter = ("topic", "action", "requires_approval")
