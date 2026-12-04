from urllib.parse import urlsplit

from django.conf import settings
from django.http import HttpRequest, HttpResponse
from django.urls import translate_url
from django.utils.translation import get_language_from_path, override
from django.views import i18n


def set_language(request: HttpRequest) -> HttpResponse:
    """
    Set a user's language preference.

    This is a wrapper of the :func:`django:django.views.i18n.set_language` function, including a
    workaround for the bugs described in https://code.djangoproject.com/ticket/28567. For the
    relevant code patch see https://github.com/django/django/pull/21240.
    """
    response = i18n.set_language(request)
    location = response.get('Location')
    language_cookie = response.cookies.get(settings.LANGUAGE_COOKIE_NAME)
    if not location or language_cookie is None:
        return response

    # Resolve the redirect in the language of the current URL path
    path_language = get_language_from_path(urlsplit(location).path)
    if path_language and path_language != language_cookie.value:
        with override(path_language):
            response['Location'] = translate_url(location, language_cookie.value)
    return response
