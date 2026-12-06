from typing import Any

from allauth.account.adapter import DefaultAccountAdapter, get_adapter
from allauth.account.utils import user_field
from allauth.core.exceptions import ImmediateHttpResponse
from allauth.socialaccount.adapter import DefaultSocialAccountAdapter
from allauth.socialaccount.models import SocialLogin
from allauth.socialaccount.providers.base import AuthError, AuthProcess, Provider
from django.contrib import messages
from django.http import HttpRequest
from django.shortcuts import redirect
from django.urls import reverse

from django_logikal.models.base import BaseUser


class AccountAdapter(DefaultAccountAdapter):  # pylint: disable=abstract-method
    def get_password_change_redirect_url(self, request: HttpRequest) -> str:
        return reverse('account')


class SocialAccountAdapter(DefaultSocialAccountAdapter):
    def populate_user(
        self, request: HttpRequest, sociallogin: SocialLogin, data: dict[str, Any],
    ) -> BaseUser:
        user = super().populate_user(request=request, sociallogin=sociallogin, data=data)

        # Populate full name
        if not (name := data.get('name')):
            first_name = data.get('first_name')
            last_name = data.get('last_name')
            if first_name and last_name:
                name = f'{first_name} {last_name}'
            else:
                name = first_name or last_name

        user_field(user, 'name', name)
        return user  # type: ignore[no-any-return]

    def on_authentication_error(
        self, request: HttpRequest, provider: Provider, error: str | None = None,
        exception: Exception | None = None, extra_context: dict[str, Any] | None = None,
    ) -> None:
        state = (extra_context or {}).get('state') or {}
        if (
            error == AuthError.CANCELLED  # codespell:ignore cancelled
            and state.get('process', AuthProcess.LOGIN) == AuthProcess.LOGIN
        ):
            adapter = get_adapter()
            next_url = state.get('next')
            query = {'next': next_url} if next_url and adapter.is_safe_url(next_url) else None

            adapter.add_message(
                request=request, level=messages.ERROR,
                message_template='socialaccount/messages/login_canceled.txt',
            )
            raise ImmediateHttpResponse(redirect(reverse('account_auth', query=query)))

        super().on_authentication_error(
            request=request, provider=provider,
            error=error, exception=exception, extra_context=extra_context,
        )
