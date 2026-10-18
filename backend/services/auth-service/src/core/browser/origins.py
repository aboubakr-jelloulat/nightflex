"""Frontend-origin validation shared by settings and browser request checks."""
from urllib.parse import urlsplit


def validate_frontend_origin(value: str, *, allow_http_loopback: bool) -> str:
    try:
        origin = urlsplit(value)
        local = origin.hostname in {"localhost", "127.0.0.1", "::1"}
        valid = (origin.hostname and origin.netloc and origin.port != 0
                 and not origin.username and not origin.password
                 and not origin.query and not origin.fragment and origin.path in {"", "/"}
                 and (origin.scheme == "https" or (allow_http_loopback and local and origin.scheme == "http")))
    except ValueError:
        valid = False
    if not valid:
        raise ValueError("Invalid frontend origin")
    return f"{origin.scheme}://{origin.netloc}"
