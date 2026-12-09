"""Phase 5.5 step 1: the Celery app is wired into the Django project.

None of these tests need Redis or a worker: they only check the configuration.
The live check (worker + debug_task) is done by hand, see the step guide.
"""
from celery import Celery
from django.conf import settings


def test_config_package_exposes_the_celery_app():
    # config/__init__.py imports the app, so it exists as soon as Django starts
    import config

    assert isinstance(config.celery_app, Celery)


def test_the_app_is_defined_in_config_celery():
    from config import celery_app
    from config.celery import app

    assert celery_app is app


def test_the_app_is_named_after_the_project_package():
    from config import celery_app

    # Celery('config'): task names and the worker command (-A config) use it
    assert celery_app.main == 'config'


def test_broker_url_is_a_redis_url_from_settings():
    assert settings.CELERY_BROKER_URL.startswith('redis://')


def test_celery_reads_its_settings_from_django_with_the_celery_prefix():
    from config import celery_app

    # config_from_object('django.conf:settings', namespace='CELERY'):
    # CELERY_BROKER_URL in settings.py becomes broker_url in Celery
    assert celery_app.conf.broker_url == settings.CELERY_BROKER_URL


def test_celery_uses_the_django_time_zone():
    from config import celery_app

    # Beat schedules (step 3) are read in this time zone
    assert celery_app.conf.timezone == settings.TIME_ZONE


def test_env_example_lists_the_broker_url():
    text = (settings.BASE_DIR / '.env.example').read_text(encoding='utf-8')

    assert 'CELERY_BROKER_URL=redis://' in text


def test_debug_task_is_registered():
    from config import celery_app

    # the task from the Celery docs, used to check the worker by hand
    assert 'config.celery.debug_task' in celery_app.tasks
