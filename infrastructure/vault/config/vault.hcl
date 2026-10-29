ui = false
disable_mlock = true
api_addr = "http://vault:8200"
# Raft's internal cluster TLS is managed by Vault, without our WAF certificate.
cluster_addr = "https://vault:8201"

storage "raft" {
  path = "/vault/file"
  node_id = "nightflex-vault"
}

listener "tcp" {
  address = "0.0.0.0:8200"
  tls_disable = true
}
