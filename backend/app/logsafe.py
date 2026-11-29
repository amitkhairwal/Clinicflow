"""Keeps patient details out of the logs.

Web servers log the address of every request, query string included, and HTTP clients log the
addresses they call. A search for ?family=Rivera would put that name in the log. The fixes are
small: cut the query string off access-log lines, and keep the HTTP client quiet.
"""

import logging


class DropQueryString(logging.Filter):
    """For uvicorn's access log. Its arguments are client, method, path, http version, status."""

    def filter(self, record: logging.LogRecord) -> bool:
        args = record.args
        if isinstance(args, tuple) and len(args) >= 3 and isinstance(args[2], str):
            record.args = (*args[:2], args[2].split("?", 1)[0], *args[3:])
        return True


def install() -> None:
    logging.getLogger("uvicorn.access").addFilter(DropQueryString())
    # httpx logs "HTTP Request: GET <full address>" at INFO, and our FHIR calls have names in them.
    for name in ("httpx", "httpcore"):
        logging.getLogger(name).setLevel(logging.WARNING)
