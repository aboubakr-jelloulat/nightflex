"""Do not write OAuth callback authorization code into Uvicorn access logs."""
import logging


class RedactGoogleCallback(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.args, tuple) and len(record.args) == 5:
            args = list(record.args)
            if isinstance(args[2], str) and args[2].split("?", 1)[0] in {"/api/v1/auth/google/callback", "/api/v1/auth/42/callback"}:
                args[2] = args[2].split("?", 1)[0]
                record.args = tuple(args)
        return True
