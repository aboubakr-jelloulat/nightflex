COMPOSE := docker compose \
	-f infrastructure/docker/docker-compose.yml \
	-f infrastructure/docker/docker-compose.monitoring.yml \
	-f infrastructure/docker/docker-compose.cybersec.yml \
	-f infrastructure/docker/docker-compose.vault.yml

VAULT := docker compose -f infrastructure/docker/docker-compose.vault.yml
PRIVATE := infrastructure/cybersec/private
MONITORING_DATA := infrastructure/monitoring/prometheus/data infrastructure/monitoring/grafana/data


MODE ?= rootless
ifeq ($(MODE),rootful)
export LOCAL_UID := $(shell id -u)
export LOCAL_GID := $(shell id -g)
export DOCKER_SOCKET_PATH := /var/run/docker.sock
export CONTAINERD_SOCKET_PATH := /run/containerd/containerd.sock
else


export LOCAL_UID := 0
export LOCAL_GID := 0
export DOCKER_SOCKET_PATH := /run/user/$(shell id -u)/docker.sock
export CONTAINERD_SOCKET_PATH := /run/user/$(shell id -u)/docker/containerd/containerd.sock
endif

export DOCKER_HOST := unix://$(DOCKER_SOCKET_PATH)

APPS := frontend auth-service auth-migrate auth-db discovery-cache discovery-service \
	postgres torrent-service social-db social-service prometheus grafana node-exporter cadvisor waf

all: certs
	@install -d -m 700 infrastructure/vault/data $(PRIVATE) $(MONITORING_DATA)
	$(VAULT) up -d --build vault
	$(VAULT) exec vault timeout 180 sh /work/setup.sh
	$(COMPOSE) up -d --build --force-recreate  $(APPS)

rootful:
	$(MAKE) MODE=rootful all

vault-import:
	$(VAULT) exec vault timeout 180 sh /work/setup.sh import

certs:
	sh infrastructure/cybersec/create-local-certs.sh

stop:
	$(COMPOSE) stop $(APPS)

restart:
	$(COMPOSE) restart $(filter-out auth-migrate,$(APPS))

clean:
	$(COMPOSE) down

fclean:
	$(COMPOSE) down -v
	rm -rf infrastructure/vault/data/*
	rm -rf -- $(MONITORING_DATA)
	rm -f $(PRIVATE)/vault-init.json
	rm -f $(PRIVATE)/*_role_id $(PRIVATE)/*_secret_id

re: stop
	$(MAKE) all

.PHONY: all rootful vault-import certs stop restart clean fclean re
