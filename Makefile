COMPOSE := docker compose -f infrastructure/docker/docker-compose.yml -f infrastructure/docker/docker-compose.monitoring.yml -f infrastructure/docker/docker-compose.cybersec.yml -f infrastructure/docker/docker-compose.vault.yml
COMPOSE += $(foreach file,$(wildcard infrastructure/docker/docker-compose.override.yml),-f $(file))
VAULT := docker compose -f infrastructure/docker/docker-compose.vault.yml
PRIVATE := infrastructure/cybersec/private
export LOCAL_UID := $(shell id -u)
export LOCAL_GID := $(shell id -g)
APPS := frontend auth-service auth-migrate auth-db traefik discovery-cache discovery-service postgres torrent-service social-db social-service prometheus grafana node-exporter cadvisor waf

all: certs vault-ready
	$(COMPOSE) up -d --build --force-recreate $(APPS)

certs:
	sh infrastructure/cybersec/create-local-certs.sh

vault-up:
	$(VAULT) up -d vault

vault-private:
	@mkdir -p $(PRIVATE)
	@chmod 700 $(PRIVATE)

vault-unseal:
	$(VAULT) exec vault vault operator unseal

auth-db-secret:
	python3 scripts/prepare-auth-db-secret.py

vault-check: auth-db-secret
	@while read -r key path; do \
		test -f "$$path" && test -s "$$path" || { echo "Prepare $$path" >&2; exit 1; }; \
	done < infrastructure/vault/agent/files.list

vault-import: vault-up vault-check vault-private
	$(VAULT) run --rm --build --no-deps vault-tools import

vault-credentials: auth-db-secret vault-up vault-private
	$(VAULT) run --rm --build --no-deps vault-tools ready

vault-ready: auth-db-secret vault-up vault-private
	$(VAULT) run --rm --build -T --no-deps vault-tools ready
	sh infrastructure/vault/export.sh

vault-export:
	sh infrastructure/vault/export.sh

vault-status:
	$(VAULT) exec -T vault vault status

vault-shell:
	$(VAULT) exec vault sh

config:
	$(COMPOSE) config --quiet

check:
	python3 scripts/check-infrastructure.py

logs:
	$(COMPOSE) logs --tail=100 -f waf traefik vault

stop:
	$(COMPOSE) stop $(APPS)

restart:
	$(COMPOSE) restart $(filter-out auth-migrate,$(APPS))

clean:
	$(COMPOSE) down

fclean:
	$(COMPOSE) down -v

re: stop
	$(MAKE) all

.PHONY: all certs auth-db-secret vault-up vault-private vault-unseal vault-check vault-import vault-credentials vault-ready vault-export vault-status vault-shell config check logs stop restart clean fclean re
