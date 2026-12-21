import os

from celery import Celery
from celery.signals import before_task_publish, task_postrun, task_prerun

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

app = Celery("wuala_support")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()

# Propaga el request_id (correlación) de quien encola a la tarea.
_TOKENS = {}


@before_task_publish.connect
def _inject_request_id(headers=None, **_):
    from .logging import get_request_id

    if headers is not None:
        headers.setdefault("request_id", get_request_id())


@task_prerun.connect
def _bind_request_id(task_id=None, task=None, **_):
    from .logging import set_request_id

    rid = getattr(task.request, "request_id", None) if task else None
    _TOKENS[task_id] = set_request_id(rid if rid and rid != "-" else None)


@task_postrun.connect
def _unbind_request_id(task_id=None, **_):
    from .logging import reset_request_id

    token = _TOKENS.pop(task_id, None)
    if token is not None:
        try:
            reset_request_id(token)
        except ValueError:  # contexto distinto (eager anidado): se ignora
            pass
