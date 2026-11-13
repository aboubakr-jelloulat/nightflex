COMPOSE := docker compose -f infrastructure/docker/docker-compose.yml -f infrastructure/docker/docker-compose.monitoring.yml -f infrastructure/docker/docker-compose.cybersec.yml -f infrastructure/docker/docker-compose.vault.yml
COMPOSE += $(foreach file,$(wildcard infrastructure/docker/docker-compose.override.yml),-f $(file))
VAULT := docker compose -f infrastructure/docker/docker-compose.vault.yml
PRIVATE := infrastructure/cybersec/private
export LOCAL_UID := $(shell id -u)
export LOCAL_GID := $(shell id -g)
APPS := frontend auth-service auth-migrate auth-db discovery-cache discovery-service postgres torrent-service social-db social-service prometheus grafana node-exporter cadvisor waf

all: certs vault-ready
	$(COMPOSE) up -d --build --force-recreate --remove-orphans $(APPS)

certs:
	sh infrastructure/cybersec/create-local-certs.sh

vault-up: vault-private
	@mkdir -p infrastructure/vault/data
	@chmod 700 infrastructure/vault/data
	$(VAULT) up -d --build vault

vault-private:
	@mkdir -p $(PRIVATE)
	@chmod 700 $(PRIVATE)

vault-unseal:
	$(VAULT) exec vault vault operator unseal

auth-db-secret:
	python3 scripts/prepare-auth-db-secret.py

vault-import: auth-db-secret vault-up
	$(VAULT) exec -T vault timeout 180 sh /work/setup.sh import

vault-ready: auth-db-secret vault-up
	$(VAULT) exec -T vault timeout 180 sh /work/setup.sh ready

vault-status:
	$(VAULT) exec -T vault vault status

vault-shell:
	$(VAULT) exec vault sh

config:
	$(COMPOSE) config --quiet

reload:
	$(COMPOSE) exec -T waf sh -c 'cp /etc/nginx/templates/conf.d/default.conf.template /etc/nginx/conf.d/default.conf && nginx -t && nginx -s reload'

logs:
	$(COMPOSE) logs --tail=100 -f waf vault

stop:
	$(COMPOSE) stop $(APPS)

restart:
	$(COMPOSE) restart $(filter-out auth-migrate,$(APPS))

clean:
	$(COMPOSE) down --remove-orphans

fclean:
	$(COMPOSE) down -v --remove-orphans
	rm -rf infrastructure/vault/data/*
	rm -f $(PRIVATE)/vault-init.json $(PRIVATE)/vault-current-recovery.json
	rm -rf $(PRIVATE)/vault-approle $(PRIVATE)/vault-roles
	rm -f $(PRIVATE)/*_role_id $(PRIVATE)/*_secret_id

re: stop
	$(MAKE) all

.PHONY: all certs auth-db-secret vault-up vault-private vault-unseal vault-import vault-ready vault-status vault-shell config reload logs stop restart clean fclean re
