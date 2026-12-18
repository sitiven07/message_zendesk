from django.urls import path

from . import views

urlpatterns = [
    path("widget/session/", views.widget_session),
    path("chat/anon/", views.anon_chat, name="anon-chat"),
    path("widget/customer/", views.widget_identify),
    path("conversations/", views.conversation_list),
    path("conversations/<int:pk>/messages/", views.conversation_messages),
    path("conversations/<int:pk>/events/", views.conversation_events),
    path("canned-responses/", views.CannedResponseList.as_view()),
    path("agents/", views.agents),
    path("stats/", views.stats),
]
