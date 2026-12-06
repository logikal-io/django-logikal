from http import HTTPStatus

from pytest import raises
from pytest_mock import MockerFixture
from rest_framework.views import APIView

from django_logikal.validation import ValidationMiddleware


def test_skipping(mocker: MockerFixture) -> None:
    request = mocker.Mock(
        headers={'Content-Type': 'text/html'},
        status_code=HTTPStatus.OK,
        content=b'',
        resolver_match=mocker.Mock(app_name='test', route='test/', func=None),
        path='/test/',
        htmx=False,
    )

    # No skipping
    middleware = ValidationMiddleware(get_response=lambda arg: arg)
    with raises(RuntimeError, match='Empty content'):
        middleware(request=request)

    # Skip htmx request
    request.htmx = True
    middleware(request=request)  # does not raise an error
    request.htmx = False

    # Skip API view
    request.resolver_match.func = mocker.Mock()
    request.resolver_match.func.cls = APIView
    middleware(request=request)  # does not raise an error
    request.resolver_match.func = None

    # Skip app
    mocker.patch('django_logikal.validation.tool_config', return_value={
        'validate': {'skipped_apps': ['test']},
    })
    middleware = ValidationMiddleware(get_response=lambda arg: arg)
    middleware(request=request)  # does not raise an error

    # Skip route
    mocker.patch('django_logikal.validation.tool_config', return_value={
        'validate': {'skipped_routes': ['^test/.*']},
    })
    middleware = ValidationMiddleware(get_response=lambda request: request)
    middleware(request=request)  # does not raise an error
