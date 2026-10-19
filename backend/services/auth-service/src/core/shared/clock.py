"""UTC timestamps shared by session and verification lifecycles."""
from datetime import datetime, timezone

def now():
    return datetime.now(timezone.utc)


def utc(value):
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value
