import os
from pathlib import Path
import secrets

path = Path(__file__).resolve().parents[1] / 'infrastructure/secrets/auth_app_password.txt'
path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
try:
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
except FileExistsError:
    if not path.is_file() or not path.stat().st_size:
        raise SystemExit('auth_app_password.txt exists but is empty or not a regular file.')
else:
    with os.fdopen(descriptor, 'w') as output:
        output.write(secrets.token_urlsafe(48) + '\n')
    os.chmod(path, 0o644)
