#!/bin/sh
set -e

export VAULT_ADDR="http://127.0.0.1:8200"
export VAULT_TOKEN="$1"


vault secrets enable -path=secret kv-v2

vault auth enable approle 

vault policy write auth-service-policy /vault/policies/auth-service-policy.hcl

vault write auth/approle/role/auth-service-role \
	token_polices=auth-service-policy \
	token_ttl=1h \
	token_max_ttl=4h
