import asyncio
import dns.resolver

from email_validator import EmailUndeliverableError, validate_email
from fastapi import HTTPException


async def check_email_domain(email: str) -> None:
    """Reject domains known not to receive mail; DNS timeouts remain inconclusive."""
    try:
        resolver = dns.resolver.Resolver()
        resolver.lifetime = 3
        await asyncio.wait_for(
            asyncio.to_thread(validate_email, email, check_deliverability=True, dns_resolver=resolver),
            timeout=4,
        )
    except TimeoutError:
        return
    except EmailUndeliverableError as exc:
        if exc.__cause__ is not None and not isinstance(exc.__cause__, (dns.resolver.NXDOMAIN, dns.resolver.NoAnswer)):
            return
        raise HTTPException(422, "This email domain cannot receive mail. Check the address and try again.") from exc
