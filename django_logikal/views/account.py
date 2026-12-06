from typing import Any

from allauth.core import ratelimit
from django.conf import settings
from django.contrib.auth import get_user_model
from django.http import HttpRequest, HttpResponse, HttpResponseNotAllowed
from django.shortcuts import redirect
from django.views.generic import TemplateView

from django_logikal.forms.account import AuthForm
from django_logikal.templates.functions import url
from django_logikal.views.generic import (
    AUTH_RATE_LIMIT_KEY, VALIDATION_RATE_LIMIT_KEY, HTMXFormView, PublicViewMixin,
)


class AuthView(PublicViewMixin, HTMXFormView[AuthForm]):  # pylint: disable=too-many-ancestors
    """
    Show the user authentication form.
    """
    template_name = 'account/auth.html.j'  #: The template to use.
    form_class = AuthForm

    def post(self, request: HttpRequest, *args: Any, **kwargs: Any) -> HttpResponse:
        if settings.SOCIALACCOUNT_ONLY:  # type: ignore[misc]
            return HttpResponseNotAllowed(permitted_methods=['GET', 'HEAD', 'OPTIONS'])
        htmx = request.htmx  # type: ignore[attr-defined]
        action = VALIDATION_RATE_LIMIT_KEY if htmx else AUTH_RATE_LIMIT_KEY
        if response := ratelimit.consume_or_429(request, action=action):
            return response  # type: ignore[no-any-return]
        return super().post(request, *args, **kwargs)

    def get_context_data(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
        if settings.SOCIALACCOUNT_ONLY:  # type: ignore[misc]
            kwargs['form'] = None
        return {
            **super().get_context_data(*args, **kwargs),
            'provider_login_urls': {
                provider: url(
                    provider_module + '_login', request=self.request,
                    request_get_update={'process': 'login'},
                )
                for provider_module, provider
                in settings.ALLAUTH_SOCIAL_PROVIDERS.items()  # type: ignore[misc]
            }
        }

    def form_valid(self, form: AuthForm) -> HttpResponse:
        email = form.cleaned_data['email']
        self.request.session['email'] = email
        user_model = get_user_model()
        try:
            user = user_model.objects.get(email=email)
            if user.has_usable_password():
                return redirect(url('account_login', request=self.request))
        except user_model.DoesNotExist:
            user = None

        return redirect(url('account_signup', request=self.request))


class AccountView(TemplateView):
    """
    Show user account information.
    """
    template_name = 'account/account.html.j'  #: The template to use.

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        """
        Return the template context.

        Includes the ``social_accounts`` field (containing all connected social account instances
        of the user) and the ``social_providers`` field (mapping provider IDs to display names).
        """
        social_accounts = self.request.user.socialaccount_set.all()  # type: ignore[union-attr]
        return {
            **super().get_context_data(**kwargs),
            'social_accounts': social_accounts,
            'social_providers': settings.ALLAUTH_SOCIAL_PROVIDERS,  # type: ignore[misc]
        }
