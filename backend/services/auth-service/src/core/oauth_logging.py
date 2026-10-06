"""Do not write OAuth callback authorization code into Uvicorn access logs."""
import logging


class RedactOAuthCallback(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.args, tuple) and len(record.args) == 5:
            args = list(record.args)
            if isinstance(args[2], str) and args[2].split("?", 1)[0] in {"/api/v1/auth/google/callback", "/api/v1/auth/42/callback", "/api/v1/auth/facebook/callback"}:
                args[2] = args[2].split("?", 1)[0]
                record.args = tuple(args)
        return True


class RedactOAuthHTTP(logging.Filter):
    """HTTPX logs request URLs at INFO; provider queries can carry credentials."""
    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.args, tuple) and len(record.args) == 5 and record.msg == 'HTTP Request: %s %s "%s %d %s"':
            from urllib.parse import urlsplit, urlunsplit
            args = list(record.args)
            url = urlsplit(str(args[1]))
            if url.hostname in {"graph.facebook.com", "api.intra.42.fr", "oauth2.googleapis.com"}:
                args[1] = urlunsplit((url.scheme, url.netloc, url.path, "", ""))
                record.args = tuple(args)
        return True
