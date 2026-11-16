COMPOSE := docker compose \
	-f infrastructure/docker/docker-compose.yml \
	-f infrastructure/docker/docker-compose.monitoring.yml \
	-f infrastructure/docker/docker-compose.cybersec.yml \
	-f infrastructure/docker/docker-compose.vault.yml
COMPOSE += $(if $(wildcard infrastructure/docker/docker-compose.override.yml),-f infrastructure/docker/docker-compose.override.yml)
VAULT := docker compose -f infrastructure/docker/docker-compose.vault.yml
PRIVATE := infrastructure/cybersec/private
MONITORING_DATA := infrastructure/monitoring/prometheus/data infrastructure/monitoring/grafana/data

# Rootless container root maps to the host account that owns the bind mounts.
DOCKER_ROOTLESS := $(findstring rootless,$(shell docker info --format '{{json .SecurityOptions}}' 2>/dev/null))
export LOCAL_UID := $(if $(DOCKER_ROOTLESS),0,$(shell id -u))
export LOCAL_GID := $(if $(DOCKER_ROOTLESS),0,$(shell id -g))

# Use the active Docker connection; callers can override the socket path.
DOCKER_CONTEXT_HOST := $(shell docker context inspect --format '{{.Endpoints.docker.Host}}' 2>/dev/null)
DOCKER_ENDPOINT := $(if $(DOCKER_CONTEXT),$(DOCKER_CONTEXT_HOST),$(or $(DOCKER_HOST),$(DOCKER_CONTEXT_HOST)))
export DOCKER_SOCKET_PATH ?= $(patsubst unix://%,%,$(filter unix://%,$(DOCKER_ENDPOINT)))
export CONTAINERD_SOCKET_PATH ?= $(if $(DOCKER_ROOTLESS),$(dir $(DOCKER_SOCKET_PATH))docker/containerd/containerd.sock,/run/docker/containerd/containerd.sock)

APPS := frontend auth-service auth-migrate auth-db discovery-cache discovery-service \
	postgres torrent-service social-db social-service prometheus grafana node-exporter cadvisor waf

all: certs
	@mkdir -p infrastructure/vault/data $(PRIVATE) $(MONITORING_DATA)
	@chmod 700 infrastructure/vault/data $(PRIVATE) $(MONITORING_DATA)
	$(VAULT) up -d --build vault
	$(VAULT) exec -T vault timeout 180 sh /work/setup.sh ready
	$(COMPOSE) up -d --build --force-recreate --remove-orphans $(APPS)

certs:
	sh infrastructure/cybersec/create-local-certs.sh

stop:
	$(COMPOSE) stop $(APPS)

restart:
	$(COMPOSE) restart $(filter-out auth-migrate,$(APPS))

clean:
	$(COMPOSE) down --remove-orphans

fclean:
	$(COMPOSE) down -v --remove-orphans
	rm -rf infrastructure/vault/data/*
	rm -f $(PRIVATE)/vault-init.json
	rm -f $(PRIVATE)/*_role_id $(PRIVATE)/*_secret_id

re: stop
	$(MAKE) all

.PHONY: all certs stop restart clean fclean re
