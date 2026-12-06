from collections.abc import Collection, Iterator, Mapping
from io import BytesIO
from typing import BinaryIO

from babel.messages.extract import extract_python
from django.utils.translation.template import templatize


def babel_extract(
    fileobj: BinaryIO,
    keywords: Collection[str],
    comment_tags: Collection[str],
    options: Mapping[str, str],
) -> Iterator[tuple[int, str | tuple[str, ...], list[str], str | None]]:
    # Translate Django translation tags into standard gettext function invocations
    source = templatize(fileobj.read().decode(encoding=options.get('encoding', 'utf-8')))

    # Ignore indentation
    source = '\n'.join(line.lstrip() for line in source.split('\n'))

    yield from extract_python(
        fileobj=BytesIO(source.encode(encoding='utf-8')),
        keywords=keywords,  # type: ignore[arg-type]
        comment_tags=comment_tags,
        options={'encoding': 'utf-8'},
    )
