from django.conf import global_settings
from django.core.checks import Error
from pytest_django.fixtures import Settings

from django_logikal.apps import check_settings


def message_in_errors(message: str, errors: list[Error]) -> bool:
    return any(message in error.msg for error in errors)


def test_check_settings(settings: Settings) -> None:
    # Trigger E001
    settings.ROOT_URLCONF = None

    # Trigger E002
    settings.AUTH_USER_MODEL = global_settings.AUTH_USER_MODEL

    # Trigger E003
    settings.EMAIL_SUBJECT_PREFIX = global_settings.EMAIL_SUBJECT_PREFIX

    # Trigger E004
    settings.ACCOUNT_TEMPLATE_EXTENSION = 'html'
    settings.DEBUG = False

    # Trigger E005
    settings.SOCIALACCOUNT_ONLY = True
    settings.ALLAUTH_SOCIAL_PROVIDERS = {}

    # Check errors
    errors = check_settings()
    for index, error in enumerate(errors, start=1):
        assert error.id == f'django_logikal.E{index:03d}'

    assert message_in_errors('ROOT_URLCONF', errors)
    assert message_in_errors('AUTH_USER_MODEL', errors)
    assert message_in_errors('EMAIL_SUBJECT_PREFIX', errors)
    assert message_in_errors('You should not use the built-in account templates', errors)
    assert message_in_errors('SOCIALACCOUNT_ONLY', errors)
