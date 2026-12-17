from rest_framework.routers import DefaultRouter

from .views import ArticleViewSet, CategoryViewSet, RuleViewSet

router = DefaultRouter()
router.register("categories", CategoryViewSet)
router.register("articles", ArticleViewSet)
router.register("rules", RuleViewSet)
urlpatterns = router.urls
