from typing import Any

from pytest import CaptureFixture
from pytest_mock import MockerFixture

from django_logikal.manage import main
from django_logikal.settings import Settings
from django_logikal.settings.dynamic_site.base import BaseSettings


def test_main(mocker: MockerFixture, capsys: CaptureFixture[str]) -> None:
    mocker.patch('django_logikal.manage.sys.path')  # to avoid modifying it
    mocker.patch('django_logikal.manage.set_option')  # to avoid modifying it
    mocker.patch('django_logikal.manage.environ')  # to avoid modifying it

    execute = mocker.patch('django_logikal.manage.execute_from_command_line')
    assert not main(['makemigrations', '--debug', '--offline', '--cloud-logging'])
    execute.assert_called_with(['manage', 'makemigrations'])

    assert not main(['--help'])
    assert 'usage:' in capsys.readouterr().out


def test_collectstatic(mocker: MockerFixture) -> None:
    mocker.patch('django_logikal.manage.sys.path')  # to avoid modifying it
    mocker.patch('django_logikal.manage.environ')  # to avoid modifying it

    mocker.patch(
        'django_logikal.settings.dynamic_site.base.SecretManager',
        side_effect=AssertionError,  # ensure calls to Secret Manager fail
    )

    def load_settings(*_args: Any, **_kwargs: Any) -> None:
        Settings().update(BaseSettings)

    mocker.patch('django_logikal.manage.execute_from_command_line', side_effect=load_settings)
    assert not main(['collectstatic'])
