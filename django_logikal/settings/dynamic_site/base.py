import json
from typing import Any

from django.http import HttpRequest
from django.utils.csp import CSP
from logikal_utils.imports import installed
from logikal_utils.project import tool_config
from stormware.amazon.auth import AWSAuth
from stormware.google.secrets import SecretManager

from django_logikal.env import option_is_set
from django_logikal.settings import Settings
from django_logikal.settings.common.base import CommonBaseSettings
from django_logikal.views.generic import (
    AUTH_RATE_LIMIT_KEY, VALIDATION_RATE_LIMIT_KEY, VALIDATION_REQUEST_ATTRIBUTE,
)


class BaseSettings(CommonBaseSettings):
    MIDDLEWARE = [
        'django.middleware.security.SecurityMiddleware',  # required for HTTPS redirection & others
        'whitenoise.middleware.WhiteNoiseMiddleware',  # static file serving
        'django.contrib.sessions.middleware.SessionMiddleware',  # required by Django admin
        'django.middleware.locale.LocaleMiddleware',  # required for localization
        'django.middleware.common.CommonMiddleware',  # performs URL rewriting and sets headers
        'django.middleware.csrf.CsrfViewMiddleware',  # adds hidden form fields to POST forms
        'django.contrib.auth.middleware.AuthenticationMiddleware',  # required by Django admin
        'django_logikal.security.LoginRequiredByDefaultMiddleware',  # force login by default
        'django.contrib.messages.middleware.MessageMiddleware',  # required by Django admin
        'django.contrib.sites.middleware.CurrentSiteMiddleware',  # adds site attribute to requests
        'django.middleware.clickjacking.XFrameOptionsMiddleware',  # defense against clickjacking
        'django.middleware.csp.ContentSecurityPolicyMiddleware',  # CSP header and nonce support
    ]

    # Security
    SECURE_CSP = {'default-src': [CSP.SELF, CSP.NONCE]}
    SECURE_REFERRER_POLICY = ['same-origin', 'origin-when-cross-origin']
    SESSION_COOKIE_AGE = 7 * 24 * 60 * 60  # 7 days (default: 14 days)

    # Internationalization
    LANGUAGE_COOKIE_NAME = 'language'
    LANGUAGE_COOKIE_AGE = 365 * 24 * 60 * 60  # 1 year (default: session)
    LANGUAGE_COOKIE_SAMESITE = 'Lax'

    # Authentication
    LOGIN_URL = 'admin:login'
    LOGIN_REDIRECT_URL = 'admin:index'
    LOGOUT_REDIRECT_URL = 'admin:login'
    AUTH_MIN_PASSWORD_LENGTH = 10
    AUTH_PASSWORD_VALIDATORS = [{
        'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
        'OPTIONS': {'min_length': AUTH_MIN_PASSWORD_LENGTH},
    }]
    PASSWORD_RESET_TIMEOUT = 1 * 24 * 60 * 60  # 1 day (default: 3 days)
    ALLAUTH_SOCIAL_PROVIDER_SECRET_PATH_PREFIX = 'auth-secret'  # nosec: only path to secret

    # API
    REST_FRAMEWORK = {
        'DEFAULT_AUTHENTICATION_CLASSES': ['rest_framework.authentication.SessionAuthentication'],
        'DEFAULT_PERMISSION_CLASSES': ['rest_framework.permissions.IsAuthenticated'],
    }

    # Email
    MAILERS = {'default': {'BACKEND': 'anymail.backends.amazon_ses.EmailBackend'}}
    ANYMAIL: dict[str, Any] = {
        'REQUESTS_TIMEOUT': 10,  # default: 30s
        'AMAZON_SES_SESSION_PARAMS': {'profile_name': AWSAuth().profile()},
    }

    # Static files
    STORAGES = {**CommonBaseSettings.STORAGES, **{
        'staticfiles': {'BACKEND': 'whitenoise.storage.CompressedManifestStaticFilesStorage'},
    }}
    WHITENOISE_KEEP_ONLY_HASHED_FILES = True

    @staticmethod
    def _patch_allauth_ratelimit() -> None:
        """
        Patch allauth rate limiting to use a separate limit for htmx validation requests.

        Note that we must patch allauth internals because allauth currently does not provide an
        extension point for assigning a separate rate limit to partial form validation requests.
        See https://codeberg.org/allauth/django-allauth/issues/4735.
        """
        from allauth.core.internal import ratelimit  # pylint: disable=import-outside-toplevel

        patch_attribute = '_django_logikal_patched'
        if getattr(ratelimit.consume, patch_attribute, False):  # ensure we're only patching once
            return

        consume = ratelimit.consume

        def consume_with_validation(
            request: HttpRequest, *, app: str, action: str, **kwargs: Any,
        ) -> ratelimit.RateLimitUsage | None:
            if app == 'allauth.account' and getattr(request, VALIDATION_REQUEST_ATTRIBUTE, False):
                action = VALIDATION_RATE_LIMIT_KEY

            return consume(request, app=app, action=action, **kwargs)

        setattr(consume_with_validation, patch_attribute, True)
        ratelimit.consume = consume_with_validation

    @classmethod
    def _configure_auth(cls, settings: Settings) -> None:
        cls._patch_allauth_ratelimit()

        # Update Django auth settings
        settings.setdefault('ACCOUNT_TEMPLATE_EXTENSION', 'html.j')
        if settings['ACCOUNT_TEMPLATE_EXTENSION'] == 'html.j':
            settings['ACCOUNT_ADAPTER'] = 'django_logikal.auth.AccountAdapter'
            settings['ACCOUNT_FORMS'] = {  # nosec: not passwords, just module paths
                'login': 'django_logikal.forms.allauth.LoginForm',
                'signup': 'django_logikal.forms.allauth.SignupForm',
                'reset_password': 'django_logikal.forms.allauth.ResetPasswordForm',
                'reset_password_from_key': 'django_logikal.forms.allauth.ResetPasswordKeyForm',
                'set_password': 'django_logikal.forms.allauth.SetPasswordForm',
                'change_password': 'django_logikal.forms.allauth.ChangePasswordForm',
            }
            settings['LOGIN_URL'] = 'account_auth'
            settings['LOGIN_REDIRECT_URL'] = 'account'
            settings['LOGOUT_REDIRECT_URL'] = 'account_auth'
        else:  # pragma: no cover, only used during module development
            settings['LOGIN_URL'] = 'account_login'
            settings['LOGIN_REDIRECT_URL'] = 'socialaccount_connections'
            settings['LOGOUT_REDIRECT_URL'] = 'account_login'

        # See https://docs.allauth.org/en/dev/installation/quickstart.html
        backend = 'allauth.account.auth_backends.AuthenticationBackend'
        settings['AUTHENTICATION_BACKENDS'] = [backend]
        cls.extend(settings['INSTALLED_APPS'], ['allauth', 'allauth.account'])
        cls.append(settings['MIDDLEWARE'], 'allauth.account.middleware.AccountMiddleware')

        # Allauth: overall
        # Note that ACCOUNT_RATE_LIMITS can be the boolean `False` (in addition to a dictionary)
        if (rate_limits := settings.setdefault('ACCOUNT_RATE_LIMITS', {})) is not False:
            rate_limits.setdefault(AUTH_RATE_LIMIT_KEY, '30/m/ip')
            rate_limits.setdefault(VALIDATION_RATE_LIMIT_KEY, '10/s/ip')
        settings['ACCOUNT_SESSION_REMEMBER'] = True

        # Allauth: signup
        settings['ACCOUNT_SIGNUP_FIELDS'] = ['email*', 'password1*']

        # Allauth: login
        settings['ACCOUNT_LOGIN_METHODS'] = {'email'}
        settings['ACCOUNT_LOGIN_ON_EMAIL_CONFIRMATION'] = True

        # Allauth: email verification
        settings['ACCOUNT_CONFIRM_EMAIL_ON_GET'] = True
        settings['ACCOUNT_EMAIL_CONFIRMATION_EXPIRE_DAYS'] = 1
        settings['ACCOUNT_EMAIL_VERIFICATION'] = 'mandatory'
        settings['ACCOUNT_EMAIL_VERIFICATION_SUPPORTS_RESEND'] = True

        # Allauth: routing
        settings['ACCOUNT_EMAIL_CONFIRMATION_AUTHENTICATED_REDIRECT_URL'] = 'account'

        # Allauth: user model
        settings['ACCOUNT_USER_MODEL_USERNAME_FIELD'] = None

        # Allauth: social account providers
        settings.setdefault('SOCIALACCOUNT_ONLY', False)
        if settings['SOCIALACCOUNT_ONLY']:  # pragma: no cover, defensive line
            settings['ACCOUNT_EMAIL_VERIFICATION'] = 'none'  # system check fails otherwise

        auth_config = tool_config('django_logikal').get('auth', {})
        settings['ALLAUTH_SOCIAL_PROVIDERS'] = auth_config.get('social_providers', {})
        if not settings['ALLAUTH_SOCIAL_PROVIDERS']:
            return

        cls.append(settings['INSTALLED_APPS'], 'allauth.socialaccount')
        settings['SOCIALACCOUNT_ADAPTER'] = 'django_logikal.auth.SocialAccountAdapter'
        settings['SOCIALACCOUNT_EMAIL_AUTHENTICATION_AUTO_CONNECT'] = True
        settings['SOCIALACCOUNT_PROVIDERS'] = {}
        for provider in settings['ALLAUTH_SOCIAL_PROVIDERS']:
            provider_package = f'allauth.socialaccount.providers.{provider}'
            if not installed(provider_package):
                raise RuntimeError(f'Invalid auth provider "{provider}"')
            cls.append(settings['INSTALLED_APPS'], provider_package)

        # Configure social providers
        if option_is_set('collectstatic'):  # skip during static file collection
            return

        with SecretManager() as secrets:
            for provider in settings['ALLAUTH_SOCIAL_PROVIDERS']:
                secret_path = '-'.join([
                    settings['SECRET_PATH_PREFIX'],
                    settings['ALLAUTH_SOCIAL_PROVIDER_SECRET_PATH_PREFIX'],
                    provider,
                ])
                settings['SOCIALACCOUNT_PROVIDERS'][provider] = json.loads(secrets[secret_path])

    @classmethod
    def apply(cls, settings: Settings) -> None:
        cls.extend(settings['INSTALLED_APPS'], [
            'django_logikal.apps.AdminConfig',  # customized Django admin site
            'django.contrib.messages',  # required by Django admin and django-allauth
            'django.contrib.sessions',  # required by Django admin
            'anymail',
        ])

        if installed('allauth'):
            cls._configure_auth(settings)

        if installed('django_htmx'):
            # See https://django-htmx.readthedocs.io/en/latest/installation.html
            cls.append(settings['INSTALLED_APPS'], 'django_htmx')
            cls.append(settings['MIDDLEWARE'], 'django_htmx.middleware.HtmxMiddleware')
