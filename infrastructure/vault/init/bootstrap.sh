#!/bin/sh
set -e
export VAULT_ADDR="http://vault:8200"
if ! vault status | grep -q "Initialized.*true"; then
  vault operator init -key-shares=1 -key-threshold=1 -format=json > /vault/init/init.json
fi
UNSEAL_KEY=$(jq -r '.unseal_keys_b64[0]' /vault/init/init.json)
ROOT_TOKEN=$(jq -r '.root_token' /vault/init/init.json)
vault operator unseal "$UNSEAL_KEY"
export VAULT_TOKEN="$ROOT_TOKEN"
vault secrets enable -path=secret kv-v2 || true
vault auth enable approle || true
vault policy write auth-service-policy /vault/policies/auth-service-policy.hcl
vault write auth/approle/role/auth-service-role \
        token_policies=auth-service-policy \
        token_ttl=1h \
        token_max_ttl=4h
