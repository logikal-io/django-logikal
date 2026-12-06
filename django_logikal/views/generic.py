# pylint: disable=too-many-ancestors
from collections.abc import Callable
from functools import wraps
from http import HTTPStatus
from typing import Any

from django.db import models
from django.forms import ModelForm
from django.forms.forms import BaseForm
from django.http import (
    HttpRequest, HttpResponse, HttpResponseBase, HttpResponseNotFound, HttpResponseServerError,
)
from django.shortcuts import render
from django.template.backends.utils import csrf_input
from django.views import View, defaults, generic
from django.views.generic.base import ContextMixin, TemplateResponseMixin
from django.views.generic.edit import BaseFormView

AUTH_RATE_LIMIT_KEY = 'auth'
VALIDATION_RATE_LIMIT_KEY = 'validation'
VALIDATION_REQUEST_ATTRIBUTE = 'htmx_validation'

ViewFunction = Callable[..., HttpResponseBase]


class PublicViewMixin:
    """
    Mark a class-based view public.
    """


class PublicView(PublicViewMixin, View):
    """
    Parent class for public views.
    """


def public(view: ViewFunction) -> ViewFunction:
    """
    Mark a view function public.
    """
    @wraps(view)
    def view_wrapper(*args: Any, **kwargs: Any) -> HttpResponseBase:
        return view(*args, **kwargs)
    view_wrapper.public_view = True  # type: ignore[attr-defined]
    return view_wrapper


class FormView[Form: BaseForm](generic.FormView[Form]):
    """
    Display an improved form and render a template response.
    """
    def get_form_kwargs(self) -> dict[str, Any]:  # noqa: D400, D415
        """
        :meta private:
        """
        kwargs = super().get_form_kwargs()
        kwargs['render_context'] = {
            'request': self.request,
            'csrf_input': csrf_input(self.request),
        }
        return kwargs


class HTMXTemplateMixin(TemplateResponseMixin, ContextMixin):
    """
    Provide htmx template context and partial rendering.
    """
    def render_block(self, name: str, context: dict[str, Any] | None = None) -> HttpResponse:
        """
        Render a given block of the template.
        """
        return render(
            request=self.request,
            template_name=f'{self.get_template_names()[0]}#{name}',
            context=context,
        )

    def get_context_data(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
        return {'htmx': True, **super().get_context_data(*args, **kwargs)}


class HTMXTemplateView(HTMXTemplateMixin, generic.TemplateView):
    """
    Render a htmx-enabled template.
    """


class HTMXFormMixin[Form: BaseForm](BaseFormView[Form]):
    """
    Handle field validation before ordinary form processing.
    """
    def dispatch(self, request: HttpRequest, *args: Any, **kwargs: Any) -> HttpResponseBase:
        # We're marking htmx requests as a validation request when coming from this view
        validation = request.htmx and request.method == 'POST'  # type: ignore[attr-defined]
        setattr(request, VALIDATION_REQUEST_ATTRIBUTE, validation)
        return super().dispatch(request, *args, **kwargs)

    def post(self, request: HttpRequest, *args: Any, **kwargs: Any) -> HttpResponse:
        """
        Process the form or validate the given form field.
        """
        if request.htmx:  # type: ignore[attr-defined]
            fields = list(request.POST)
            if len(fields) != 1:
                return HttpResponse(status=HTTPStatus.NO_CONTENT)  # incorrect request, do nothing
            form = self.get_form()
            if fields[0] not in form.fields:
                return HttpResponse(status=HTTPStatus.NO_CONTENT)  # incorrect request, do nothing
            return HttpResponse(form[fields[0]].errors.render())
        return super().post(request, *args, **kwargs)


class HTMXFormView[Form: BaseForm](HTMXFormMixin[Form], HTMXTemplateView, FormView[Form]):
    """
    Display a htmx-enabled improved form and render a template response.
    """


class HTMXUpdateView[Model: models.Model, Form: ModelForm[Any]](
    HTMXTemplateMixin,  # enable htmx in the template and support partial rendering
    FormView[Form],  # context for improved form rendering
    generic.UpdateView[Model, Form],  # object loading and model updating
    HTMXFormMixin[Form],  # enable field validation (after object loading, before form processing)
):
    """
    Update a model instance with htmx-enabled field validation.
    """


def redirect_to(viewname: str) -> Callable[..., HttpResponseBase]:
    """
    Redirect to the given view.
    """
    return generic.RedirectView.as_view(pattern_name=viewname, query_string=True)


@public
def page_not_found_view(*args: Any, **kwargs: Any) -> HttpResponseNotFound:
    """
    Render the ``404.html.j`` template.
    """
    kwargs.setdefault('template_name', '404.html.j')
    kwargs.setdefault('exception', None)
    return defaults.page_not_found(*args, **kwargs)


@public
def server_error_view(*args: Any, **kwargs: Any) -> HttpResponseServerError:
    """
    Render the ``500.html.j`` template.
    """
    kwargs.setdefault('template_name', '500.html.j')
    return defaults.server_error(*args, **kwargs)


#: Standard error handler views.
ERROR_HANDLERS = {
    HTTPStatus.BAD_REQUEST: server_error_view,
    HTTPStatus.FORBIDDEN: page_not_found_view,
    HTTPStatus.NOT_FOUND: page_not_found_view,
    HTTPStatus.INTERNAL_SERVER_ERROR: server_error_view,
}
