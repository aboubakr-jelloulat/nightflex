from src.app.oauth.google import Google
from src.app.oauth.fortytwo import FortyTwo
from src.app.oauth.facebook import Facebook

PROVIDERS = {provider.key: provider for provider in (Google(), FortyTwo(), Facebook())}
