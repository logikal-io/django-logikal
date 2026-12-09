from collections.abc import Callable
from functools import wraps
from typing import Any

from django.contrib.admin import AdminSite as DjangoAdminSite
from django.core.exceptions import PermissionDenied
from django.http import HttpRequest


class AdminSite(DjangoAdminSite):
    def admin_view(self, *args: Any, **kwargs: Any) -> Any:
        admin_view: Callable[..., Any] = super().admin_view(*args, **kwargs)

        @wraps(admin_view)
        def check_admin_view_permission(request: HttpRequest, *args: Any, **kwargs: Any) -> Any:
            if request.user.is_authenticated and not self.has_permission(request):
                raise PermissionDenied()
            return admin_view(request, *args, **kwargs)

        return check_admin_view_permission
