COMPOSE := docker compose -f infrastructure/docker/docker-compose.yml -f infrastructure/docker/docker-compose.monitoring.yml -f infrastructure/docker/docker-compose.cybersec.yml -f infrastructure/docker/docker-compose.vault.yml
COMPOSE += $(foreach file,$(wildcard infrastructure/docker/docker-compose.override.yml),-f $(file))
VAULT := docker compose -f infrastructure/docker/docker-compose.vault.yml
PRIVATE := infrastructure/cybersec/private
# Rootless container root maps to the host account that owns the bind mounts.
DOCKER_ROOTLESS := $(findstring rootless,$(shell docker info --format '{{json .SecurityOptions}}' 2>/dev/null))
export LOCAL_UID := $(if $(DOCKER_ROOTLESS),0,$(shell id -u))
export LOCAL_GID := $(if $(DOCKER_ROOTLESS),0,$(shell id -g))

# Use the active Docker connection; callers can override either socket path.
DOCKER_CONTEXT_HOST := $(shell docker context inspect --format '{{.Endpoints.docker.Host}}' 2>/dev/null)
DOCKER_ENDPOINT := $(if $(DOCKER_CONTEXT),$(DOCKER_CONTEXT_HOST),$(or $(DOCKER_HOST),$(DOCKER_CONTEXT_HOST)))
export DOCKER_SOCKET_PATH ?= $(patsubst unix://%,%,$(filter unix://%,$(DOCKER_ENDPOINT)))
export CONTAINERD_SOCKET_PATH ?= $(firstword $(wildcard $(dir $(DOCKER_SOCKET_PATH))docker/containerd/containerd.sock /run/containerd/containerd.sock))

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

alerting-up: vault-ready
	$(COMPOSE) up -d --build --no-deps --force-recreate grafana
	$(COMPOSE) up -d --no-deps --force-recreate prometheus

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

.PHONY: all certs auth-db-secret vault-up vault-private vault-unseal vault-import vault-ready alerting-up vault-status vault-shell config reload logs stop restart clean fclean re
