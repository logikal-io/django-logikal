from datetime import date, datetime, timezone
from decimal import Decimal
from http import HTTPStatus
from typing import Any

from django.conf.urls.i18n import i18n_patterns
from django.urls import include, path
from django.utils.translation import gettext_lazy  # not using underscore to test extraction
from rest_framework import urls as rest_framework_auth_urls
from rest_framework.routers import DefaultRouter as APIRouter

from django_logikal.sitemap import StaticSitemap
from django_logikal.templates import Template
from django_logikal.urls import utility_paths
from django_logikal.views.generic import ERROR_HANDLERS, public, redirect_to
from django_logikal.views.i18n import set_language
from tests.dynamic_site import models, views


class TemplateWithContext(Template):
    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        request = self.request  # type: ignore[attr-defined] # pylint: disable=no-member
        return {
            'class_get_context_data': 'class',
            'class_get_context_data_request': request,
        }


app_name = 'dynamic_site'
template = TemplateWithContext(app=app_name, extra_context={'template_extra_context': 'template'})
template_localized = Template(app=f'{app_name}_localized')

handler400 = ERROR_HANDLERS[HTTPStatus.BAD_REQUEST]
handler403 = ERROR_HANDLERS[HTTPStatus.FORBIDDEN]
handler404 = ERROR_HANDLERS[HTTPStatus.NOT_FOUND]
handler500 = ERROR_HANDLERS[HTTPStatus.INTERNAL_SERVER_ERROR]

api_router = APIRouter()
api_router.register('projects', models.ProjectViewSet)

urlpatterns = [
    # Non-localized URLs
    path('', template.include([
        template.path('', name='home', public=True, priority='1'),
        path('rendering/', include([  # type: ignore[list-item]
            template.path(
                'templates/<url_path_arg>/', name='templates', public=True,
                extra_context={'template_path_extra_context': 'template_path'},
            ),
            path('models/', views.ListProjects.as_view(), name='models'),
            path('partials/', views.PartialsView.as_view(), name='partials'),
            template.path('invalid-html/', name='invalid_html', public=True),
        ])),
        path('components/', include([  # type: ignore[list-item]
            template.path('text/', name='components/text', public=True),
        ])),
        template.path('internal/', name='internal'),
        path('redirect/', public(redirect_to('dynamic_site:home')), name='redirect'),
        path('email/', views.EmailView.as_view(), name='email'),
    ])),
    # Localized URLs
    path('set-language/', public(set_language), name='set_language'),
    *i18n_patterns(
        path('', template_localized.include([
            template_localized.path(
                gettext_lazy('localization/'), name='localization', public=True, priority='0.5',
                extra_context={
                    'date': date(2023, 7, 1),
                    'timestamp': datetime(2023, 7, 1, 14, 34, 56, tzinfo=timezone.utc),
                    'number': Decimal('42010.12345'),
                    'currency': Decimal('105432.12345'),
                    # Note: we use a lambda to make sure the active language is used
                    # Translators: This is a view test comment for translators
                    'localized_view_data': lambda: gettext_lazy('localized %(word)s') % {
                        'word': gettext_lazy('marvelous'),
                    }
                },
            ),
        ])),
    ),
    # API
    path('api/', include(api_router.urls)),
    path('api/auth/', include(rest_framework_auth_urls)),
    # Utilities
    *utility_paths(sitemaps={
        'template': template.sitemap(),
        'template_localized': template_localized.sitemap(),
        'models': StaticSitemap({'dynamic_site:models': '0.75'})
    }),
]
