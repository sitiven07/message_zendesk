import pytest
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.management import call_command

from apps.accounts.models import Agent


@pytest.fixture(autouse=True)
def _clear_cache():
    cache.clear()


@pytest.fixture
def seeded(db):
    call_command("seed_support", verbosity=0)


@pytest.fixture
def agent(db):
    user = get_user_model().objects.create_user("ana", password="x", first_name="Ana")
    return Agent.objects.create(user=user, level=3, status=Agent.Status.ONLINE)


def say(conv, body, value=None, client_msg_id=None):
    from apps.conversations import services

    services.post_customer_message(conv.id, body=body, value=value, client_msg_id=client_msg_id)
    conv.refresh_from_db()
    return conv


def bot_texts(conv):
    return list(conv.messages.filter(sender_type="bot").values_list("body", flat=True))
