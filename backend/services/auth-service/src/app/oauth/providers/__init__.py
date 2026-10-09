from src.app.oauth.providers.google import Google
from src.app.oauth.providers.fortytwo import FortyTwo
from src.app.oauth.providers.facebook import Facebook

PROVIDERS = {provider.key: provider for provider in (Google(), FortyTwo(), Facebook())}
