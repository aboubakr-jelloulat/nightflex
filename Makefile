COMPOSE := docker compose -f infrastructure/docker/docker-compose.yml -f infrastructure/docker/docker-compose.monitoring.yml -f infrastructure/docker/docker-compose.cybersec.yml -f infrastructure/docker/docker-compose.vault.yml
# Preserve upstream support for optional local Docker settings.
COMPOSE += $(foreach file,$(wildcard infrastructure/docker/docker-compose.override.yml),-f $(file))
VAULT := docker compose -f infrastructure/docker/docker-compose.vault.yml
PRIVATE := infrastructure/cybersec/private
APPS := frontend auth-service auth-db traefik discovery-cache discovery-service postgres torrent-service social-db social-service prometheus grafana node-exporter cadvisor container-metadata waf

# Export first; recreate consumers so their file mounts use the exported files.
# Vault stays running: recreating it would seal it again.
all: certs vault-export
		$(COMPOSE) up -d --build --force-recreate $(APPS)

certs:
		sh infrastructure/cybersec/create-local-certs.sh

config:
		$(COMPOSE) config --quiet

# Uses temporary fixtures instead of reading private runtime environment files.
check:
		python3 scripts/check-infrastructure.py

logs:
		$(COMPOSE) logs --tail=100 -f waf traefik vault

# Ordinary stop keeps Vault available and unsealed for the next make all.
stop:
		$(COMPOSE) stop $(APPS)

# Named volumes survive this cleanup.
clean:
		$(COMPOSE) down

restart:
		$(COMPOSE) restart $(APPS)

re: all

# This standalone file can start Vault before application env files exist.
vault-up:
		$(VAULT) up -d --build

vault-status:
		$(VAULT) exec vault vault status

# Only for a NEW Vault. Existing initialized Vaults keep their existing keys.
vault-init:
		@mkdir -p $(PRIVATE)
		@chmod 700 $(PRIVATE)
		@umask 077; set -C; $(VAULT) exec -T vault vault operator init -key-shares=1 -key-threshold=1 -format=json > $(PRIVATE)/vault-init.json
		@echo "Initialization saved privately. Open vault-init.json locally; do not commit it."

vault-unseal:
		$(VAULT) exec vault vault operator unseal

vault-login:
		$(VAULT) exec vault vault login -no-print

vault-bootstrap:
		$(VAULT) exec -T vault sh /vault/scripts/bootstrap.sh

vault-import:
		python3 infrastructure/vault/secrets.py import

# The token is written to a protected file, never printed in the terminal.
vault-token:
		@mkdir -p $(PRIVATE)
		@chmod 700 $(PRIVATE)
		@umask 077; $(VAULT) exec -T vault vault token create -policy=runtime-read -no-default-policy -ttl=24h -field=token > $(PRIVATE)/vault-reader.token.tmp && mv $(PRIVATE)/vault-reader.token.tmp $(PRIVATE)/vault-reader.token
		@echo "Restricted reader token saved privately; valid for at most 24 hours."

vault-export:
		python3 infrastructure/vault/secrets.py export

vault-logout:
		$(VAULT) exec -T vault rm -f /home/vault/.vault-token

vault-shell:
		$(VAULT) exec vault sh

.PHONY: all certs config check logs stop clean restart re vault-up vault-status vault-init vault-unseal vault-login vault-bootstrap vault-import vault-token vault-export vault-logout vault-shell
