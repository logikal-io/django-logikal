import re
from http import HTTPStatus
from time import time
from urllib.parse import parse_qs, urlsplit

import jwt
from anymail.message import AnymailMessage
from django.conf import settings
from django.core.cache import cache
from django.http import HttpResponse
from django.test import Client, override_settings
from django.urls import reverse
from pytest import mark
from pytest_logikal import Browser, LiveURL, set_browser
from pytest_mock import MockerFixture
from requests_mock import Mocker as RequestsMocker
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions
from selenium.webdriver.support.wait import WebDriverWait

from django_logikal.views.generic import VALIDATION_RATE_LIMIT_KEY
from tests.django_logikal import factories, scenarios
from tests.django_logikal.factories import USER_PASSWORD, UserFactory
from tests.dynamic_site.models import User

TEST_USER = 'test-user-temporary@django-logikal.org'
TEST_USER_NEW_PASSWORD = 'test_user_new_password'  # nosec: only used for testing


def login(live_url: LiveURL, browser: Browser, user: User, password: str) -> None:
    browser.get(live_url('account_auth'))
    email_input = browser.find_element(By.ID, 'form-auth-email')
    email_input.send_keys(user.email)
    browser.find_element(By.ID, 'form-auth-action').click()
    browser.wait_for_element(By.ID, 'form-login-password')
    password_input = browser.find_element(By.ID, 'form-login-password')
    password_input.send_keys(password)
    browser.find_element(By.ID, 'form-login-action').click()


def reset_password(browser: Browser, user: User, mailoutbox: list[AnymailMessage]) -> None:
    # Go to "Forgot your password?"
    email_input = browser.find_element(By.ID, 'form-auth-email')
    email_input.send_keys(user.email)
    browser.find_element(By.ID, 'form-auth-action').click()
    browser.wait_for_element(By.ID, 'form-login-password')
    browser.find_element(By.CSS_SELECTOR, '.helptext a').click()
    browser.check('reset_password')

    browser.find_element(By.ID, 'form-reset-password-action').click()
    browser.check('reset_password_email')

    # Get password reset link
    email = mailoutbox[1].body
    link = re.search(r'(http://localhost:[^\n]+)', email).group(0)  # type: ignore[union-attr]
    browser.get(link)
    browser.check('reset_password_email_link')

    # Set new password
    password = browser.find_element(By.ID, 'form-reset-password-key-password1')
    password.send_keys(TEST_USER_NEW_PASSWORD)
    browser.find_element(By.ID, 'form-reset-password-key-action').click()
    browser.check('reset_password_successful')

    # Log in with the new password
    password = browser.find_element(By.ID, 'form-login-password')
    password.send_keys(TEST_USER_NEW_PASSWORD)
    browser.find_element(By.ID, 'form-login-action').click()


@set_browser(scenarios.desktop)
def test_form_errors(live_url: LiveURL, browser: Browser) -> None:
    invalid_email = 'name@example'  # value is valid in the browser but invalid in Django
    browser.get(live_url('account_auth'))
    browser.find_element(By.ID, 'form-auth-email').send_keys(invalid_email)
    browser.find_element(By.ID, 'form-auth-action').click()
    browser.wait_for_element(By.CSS_SELECTOR, '#form-auth .form-errors')
    browser.check()

    # Make sure the error message disappears when the error is corrected
    valid_email = 'name@example.com'
    email = browser.find_element(By.ID, 'form-auth-email')
    email.clear()
    email.send_keys(valid_email)
    browser.wait_for_element(By.CSS_SELECTOR, '#form-auth:not(:has(.errors li))')
    browser.check('no_errors')


@set_browser(scenarios.desktop)
def test_field_validation(live_url: LiveURL, browser: Browser) -> None:
    # See https://github.com/pytest-dev/pytest-factoryboy/issues/269
    user: User = UserFactory()  # type: ignore[assignment]

    # Load auth page
    browser.get(live_url('account_auth'))
    browser.check('auth')

    # Click on the email field
    email = browser.find_element(By.ID, 'form-auth-email')
    email.click()
    browser.check('auth_focus')

    # Start typing the email
    user_email = user.email.split('@')
    email.send_keys(user_email[0])
    browser.wait_for_element(By.CSS_SELECTOR, '#form-auth-email-error li')
    browser.check('auth_invalid_email')

    # Finish typing the email
    email.send_keys(f'@{user_email[1]}')
    browser.wait_for_element(By.CSS_SELECTOR, '#form-auth:not(:has(.errors li))')
    browser.check('auth_valid_email')

    # Click "Next" button
    browser.find_element(By.ID, 'form-auth-action').click()
    browser.check('login')

    # Start typing the password
    password = browser.find_element(By.ID, 'form-login-password')
    password.send_keys(USER_PASSWORD[:5])
    browser.wait_for_element(By.CSS_SELECTOR, '#form-login-password-error li')
    browser.check('login_invalid_password')

    # Check toggle hover
    browser.hover(browser.find_element(By.ID, 'form-login-password-toggle'))
    browser.check('toggle_hover')

    # Finish typing the password
    password.send_keys(USER_PASSWORD[5:] + '-invalid')
    browser.wait_for_element(By.CSS_SELECTOR, '#form-login:not(:has(.errors li))')
    browser.check('login_valid_password')

    # Login error message
    browser.find_element(By.ID, 'form-login-action').click()
    browser.check('login_error')


@mark.django_db
@mark.parametrize('data', [{}, {'unknown': 'value'}])
def test_invalid_field_validation(client: Client, data: dict[str, str]) -> None:
    response = client.post(reverse('account_auth'), data=data, headers={'HX-Request': 'true'})
    assert response.status_code == HTTPStatus.NO_CONTENT


@mark.django_db
@mark.parametrize(
    ['view_name', 'headers'],
    [('account_auth', {}), ('account_reset_password', {'HX-Request': 'true'})],
)
def test_rate_limited(
    client: Client,
    mocker: MockerFixture,
    view_name: str,
    headers: dict[str, str],
) -> None:
    consume = mocker.patch('allauth.core.ratelimit.consume_or_429')
    consume.return_value = HttpResponse(status=HTTPStatus.TOO_MANY_REQUESTS)
    response = client.post(reverse(view_name), headers=headers)
    assert response.status_code == HTTPStatus.TOO_MANY_REQUESTS
    consume.assert_called_once()


@mark.django_db
@override_settings(
    ACCOUNT_RATE_LIMITS={
        'login': '1/m/ip',
        VALIDATION_RATE_LIMIT_KEY: '2/m/ip',
    },
    CACHES={'default': {
        'BACKEND': 'django.core.cache.backends.locmem.LocMemCache',
        'LOCATION': 'test-validation-rate-limit',
    }},
)
def test_validation_rate_limit(client: Client) -> None:
    url = reverse('account_login')
    data = {'login': 'invalid-email'}

    cache.clear()
    try:
        # Validation can be used twice before exhausting its quota in this test
        headers = {'HX-Request': 'true'}
        for expected_status_code in [HTTPStatus.OK, HTTPStatus.OK, HTTPStatus.TOO_MANY_REQUESTS]:
            assert client.post(url, data=data, headers=headers).status_code == expected_status_code

        # Validation has not consumed the login quota, so login can be called once
        for expected_status_code in [HTTPStatus.OK, HTTPStatus.TOO_MANY_REQUESTS]:
            assert client.post(url, data=data).status_code == expected_status_code
    finally:
        cache.clear()


@set_browser(scenarios.desktop)
def test_login(live_url: LiveURL, browser: Browser, mailoutbox: list[AnymailMessage]) -> None:
    user: User = UserFactory()  # type: ignore[assignment]

    # Go through the login flow
    login(live_url=live_url, browser=browser, user=user, password=USER_PASSWORD)
    browser.check('email_verification')

    # Click on email verification link
    email = mailoutbox[0].body
    link = re.search(r'(http://localhost:[^\n]+)', email).group(0)  # type: ignore[union-attr]
    browser.get(link)
    browser.check('email_verification_successful')

    # Dismiss info message
    browser.find_element(By.ID, 'messages-dismiss').click()
    browser.check('after_login')

    # Log out
    browser.find_element(By.ID, 'logout').click()
    browser.check('after_logout')

    # Go through the reset password flow
    reset_password(browser=browser, user=user, mailoutbox=mailoutbox)
    browser.check('after_login_with_new')


@set_browser(scenarios.desktop)
def test_signup(live_url: LiveURL, browser: Browser, mailoutbox: list[AnymailMessage]) -> None:
    browser.get(live_url('account_auth'))
    email_input = browser.find_element(By.ID, 'form-auth-email')
    email_input.send_keys(TEST_USER)
    browser.find_element(By.ID, 'form-auth-action').click()
    browser.get(live_url('account_signup'))

    password_input = browser.find_element(By.ID, 'form-signup-password1')
    password_input.send_keys(USER_PASSWORD)
    browser.find_element(By.ID, 'form-signup-action').click()
    browser.check('email_verification')

    email = mailoutbox[0].body
    link = re.search(r'(http://localhost:[^\n]+)', email).group(0)  # type: ignore[union-attr]
    browser.get(link)
    browser.check('email_verification_successful')


@set_browser(scenarios.desktop)
def test_password_change(live_url: LiveURL, browser: Browser) -> None:
    user: User = UserFactory()  # type: ignore[assignment]

    # Change the password
    browser.get(live_url('account_auth'))
    browser.login(user)
    browser.get(live_url('account'))
    browser.check('account')

    browser.find_element(By.ID, 'change-password-link').click()
    browser.check('change_password')

    old_password = browser.find_element(By.ID, 'form-change-password-oldpassword')
    old_password.send_keys(f'{USER_PASSWORD}-invalid')
    browser.wait_for_element(By.CSS_SELECTOR, '#form-change-password-oldpassword-error li')
    browser.check('change_password_invalid')

    old_password.clear()
    old_password.send_keys(USER_PASSWORD)
    new_password = browser.find_element(By.ID, 'form-change-password-password1')
    new_password.send_keys(TEST_USER_NEW_PASSWORD)
    new_password_errors = browser.find_element(
        By.CSS_SELECTOR,
        '.input-field:has(#form-change-password-password1) .errors',
    )
    WebDriverWait(browser, 10).until(expected_conditions.staleness_of(new_password_errors))
    browser.wait_for_element(By.CSS_SELECTOR, '#form-change-password:not(:has(.errors li))')
    browser.check('change_password_valid')

    browser.find_element(By.ID, 'form-change-password-action').click()
    browser.check('after_change_password')

    # Log out and log in again with the new password
    browser.find_element(By.ID, 'logout').click()
    login(live_url=live_url, browser=browser, user=user, password=TEST_USER_NEW_PASSWORD)
    browser.check('after_login_with_new')


def social_login(  # pylint: disable=too-many-arguments
    *,
    mocker: MockerFixture,
    requests_mock: RequestsMocker,
    live_url: LiveURL,
    browser: Browser,
    first_name: str,
    last_name: str | None = None,
) -> None:
    factories.site_factory()

    # Generate a valid ID token
    providers = settings.SOCIALACCOUNT_PROVIDERS  # type: ignore[misc]
    client_id = providers['google']['APPS'][0]['client_id']
    payload = {
        'iss': 'https://accounts.google.com',
        'aud': client_id,
        'exp': int(time()) + 3600,
        'sub': 'mock-google-user-id',
        'email': TEST_USER,
        'email_verified': True,
    }
    if first_name:
        payload['given_name'] = first_name
    if last_name:
        payload['family_name'] = last_name

    id_token_key = 'django-logikal-secret-key-32-bytes'  # nosec: only used for testing
    id_token = jwt.encode(payload, key=id_token_key, algorithm='HS256')

    # Bypass state check
    mocker.patch(
        'allauth.socialaccount.providers.oauth2.views.statekit.unstash_state',
        return_value={'next': live_url('account')},
    )

    # Intercept Google token request
    requests_mock.real_http = True
    requests_mock.post(
        'https://oauth2.googleapis.com/token',
        json={
            'access_token': 'mock-access-token',  # nosec: only used for testing
            'id_token': id_token,
            'expires_in': 3600,
        },
        headers={'content-type': 'application/json'},
    )

    # Trigger OAuth callback
    browser.get(live_url('google_callback') + '?code=mock_code&state=mock_state')


@mark.parametrize(
    ['first_name', 'last_name', 'expected_name'],
    [['Mock', 'User', 'Mock User'], ['Mock', None, 'Mock'], [None, None, None]],
)
@set_browser(scenarios.desktop)
def test_social_auth(  # pylint: disable=too-many-arguments
    *,
    live_url: LiveURL,
    browser: Browser,
    mocker: MockerFixture,
    requests_mock: RequestsMocker,
    first_name: str,
    last_name: str | None,
    expected_name: str,
) -> None:
    social_login(
        mocker=mocker,
        requests_mock=requests_mock,
        live_url=live_url,
        browser=browser,
        first_name=first_name,
        last_name=last_name,
    )
    user = User.objects.get(email=TEST_USER)
    assert user.name == expected_name


@set_browser(scenarios.desktop)
def test_social_only_auth(live_url: LiveURL, browser: Browser, client: Client) -> None:
    with override_settings(SOCIALACCOUNT_ONLY=True):
        browser.get(live_url('account_auth'))
        browser.check()

        # POST requests to the auth URL are not allowed
        response = client.post(reverse('account_auth'))
        assert response.status_code == HTTPStatus.METHOD_NOT_ALLOWED


@mark.django_db
@mark.parametrize('error', ['access_denied', 'server_error'])
def test_social_auth_error(client: Client, error: str) -> None:
    factories.site_factory()
    auth_url = reverse(
        'account_auth',
        query={'next': reverse('dynamic_site:internal', query={'parameter': 'value'})},
    )

    # Get the social provider login URL
    response = client.get(auth_url)
    login_url = response.context_data['provider_login_urls']['Google']  # type: ignore[index]

    # POST to the social provider login URL redirects to the social provider
    response = client.post(login_url)
    assert response.status_code == HTTPStatus.FOUND

    # Extract the callback URL from the returned social provider redirect
    state = parse_qs(urlsplit(response['Location']).query)['state'][0]
    callback_url = reverse('google_callback', query={'error': error, 'state': state})

    if error == 'access_denied':
        # The `access_denied` response causes a redirect to the original auth URL
        response = client.get(callback_url)
        assert response.status_code == HTTPStatus.FOUND
        assert response['Location'] == auth_url

        # The resulting page after the redirect contains an appropriate error message
        response = client.get(auth_url)
        assert 'Sign-in was canceled' in response.content.decode()

    if error == 'server_error':
        # The `server_error` response causes a standard allauth error template to render
        with override_settings(ACCOUNT_TEMPLATE_EXTENSION='html'):
            response = client.get(callback_url)
        assert response.status_code == HTTPStatus.UNAUTHORIZED


@set_browser(scenarios.desktop)
def test_set_password(
    live_url: LiveURL,
    browser: Browser,
    mocker: MockerFixture,
    requests_mock: RequestsMocker,
) -> None:
    # Go through the social login flow
    social_login(
        mocker=mocker,
        requests_mock=requests_mock,
        live_url=live_url,
        browser=browser,
        first_name='Test',
    )
    browser.check('after_login')

    # Set new password
    browser.find_element(By.ID, 'set-password-link').click()
    browser.check('set_password')

    new_password = browser.find_element(By.ID, 'form-set-password-password1')
    new_password.send_keys(TEST_USER_NEW_PASSWORD)
    new_password_errors = browser.find_element(
        By.CSS_SELECTOR,
        '.input-field:has(#form-set-password-password1) .errors',
    )
    WebDriverWait(browser, 10).until(expected_conditions.staleness_of(new_password_errors))
    browser.wait_for_element(By.CSS_SELECTOR, '#form-set-password:not(:has(.errors li))')
    browser.check('set_password_valid')

    browser.find_element(By.ID, 'form-set-password-action').click()
    browser.check('after_set_password')

    # Log out and log in again with the new password
    browser.find_element(By.ID, 'logout').click()
    user = User.objects.get(email=TEST_USER)
    login(live_url=live_url, browser=browser, user=user, password=TEST_USER_NEW_PASSWORD)
    browser.check('after_login_with_new')
