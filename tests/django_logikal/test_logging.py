import logging
import sys
from http import HTTPStatus
from typing import Any

from django_logikal.logging import ConsoleLogFormatter


def record(
    level: int,
    status_code: int | None = None,
    message: str | None = None,
    exc_info: Any = None,
    stack: str | None = None,
) -> logging.LogRecord:
    log_record = logging.LogRecord(
        name='test_name', level=level, pathname='test_path', lineno=1,
        msg=message or f'Status {status_code}', args={}, exc_info=exc_info, sinfo=stack,
    )
    if status_code is not None:
        log_record.status_code = status_code
    return log_record


# Note: this test needs to be observed in live mode to check colors and formatting
def test_colored_message() -> None:
    formatter = ConsoleLogFormatter()
    print('Example log entries')

    # Debug messages
    print(formatter.format(record(logging.DEBUG)))

    # Normal responses
    print(formatter.format(record(logging.INFO, HTTPStatus.CONTINUE)))
    print(formatter.format(record(logging.INFO, HTTPStatus.OK)))
    print(formatter.format(record(logging.INFO, HTTPStatus.FOUND)))
    print(formatter.format(record(logging.INFO, HTTPStatus.NOT_MODIFIED)))

    # Error responses
    print(formatter.format(record(logging.WARNING, HTTPStatus.NOT_FOUND)))
    print(formatter.format(record(logging.ERROR, HTTPStatus.BAD_REQUEST)))
    print(formatter.format(record(logging.ERROR, HTTPStatus.INTERNAL_SERVER_ERROR)))

    # Exceptions
    try:
        raise RuntimeError('Test')
    except RuntimeError:
        print(formatter.format(record(
            level=logging.ERROR, status_code=HTTPStatus.INTERNAL_SERVER_ERROR,
            message='Internal Server Error',
            exc_info=sys.exc_info(), stack='Stack Trace')
        ))

    # Warnings
    print(formatter.warning_formatter()(
        message=UserWarning('Test\nThis'), category=UserWarning,
        filename='test_file', lineno=1,
    ))
