from dataclasses import dataclass, field
from typing import Any

from django.utils import translation
from django_stubs_ext import StrOrPromise


@dataclass
class MenuItem:
    """
    An item in a menu rendered as a menu button.

    Args:
        title: The button label to use.
        view_name: The name of the view to link to.
        view_kwargs: The keywords arguments to pass to the view.
        submenu: The submenu items to use.
        id: The button ID to use. Defaults to the title in kebab case.
        classes: Additional classes to use.

    .. important:: The auto-generated ``id`` values are going to be language-specific when using
        translated strings as titles. Make sure to use lazy-translated strings or define the ``id``
        explicitly if you want to have a consistent ``id`` value in all languages.

    """
    title: StrOrPromise
    view_name: str | None = None
    view_kwargs: dict[str, Any] = field(default_factory=dict)
    submenu: list['MenuItem | MenuCustomItem'] = field(default_factory=list)
    id: str | None = None
    classes: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        if self.id is None:
            title = self.title
            if not isinstance(title, str):
                with translation.override(None):  # use the original untranslated string
                    title = str(title)  # resolve lazy-translated strings
            self.id = title.lower().replace(' ', '-').replace('_', '-')


@dataclass
class MenuCustomItem:
    """
    An item in a menu rendered as custom content.
    """
    content: str
