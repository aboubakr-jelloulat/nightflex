exit_after_auth = true

vault {
  address = "http://vault:8200"
  retry {
    num_retries = 1
  }
}

auto_auth {
  method "approle" {
    mount_path = "auth/approle"
    exit_on_err = true
    config {
      role_id_file_path = "/run/approle/role-id"
      secret_id_file_path = "/run/approle/secret-id"
      remove_secret_id_file_after_reading = false
    }
  }
}

template_config {
  exit_on_retry_failure = true
}

template {
  contents = "{{ with secret \"secret/data/nightflex/agent-runtime\" }}{{ .Data.data.tmdb_access_token }}{{ end }}"
  destination = "/rendered/tmdb_access_token"
  perms = "0644"
  error_on_missing_key = true
  backup = false
}

template {
  contents = "{{ with secret \"secret/data/nightflex/agent-runtime\" }}{{ .Data.data.social_db_root_password }}{{ end }}"
  destination = "/rendered/social_db_root_password"
  perms = "0644"
  error_on_missing_key = true
  backup = false
}

template {
  contents = "{{ with secret \"secret/data/nightflex/agent-runtime\" }}{{ .Data.data.social_app_password }}{{ end }}"
  destination = "/rendered/social_app_password"
  perms = "0644"
  error_on_missing_key = true
  backup = false
}

template {
  contents = "{{ with secret \"secret/data/nightflex/agent-runtime\" }}{{ .Data.data.redis_password }}{{ end }}"
  destination = "/rendered/redis_password"
  perms = "0644"
  error_on_missing_key = true
  backup = false
}

template {
  contents = "{{ with secret \"secret/data/nightflex/agent-runtime\" }}{{ .Data.data.postgres_password }}{{ end }}"
  destination = "/rendered/postgres_password"
  perms = "0644"
  error_on_missing_key = true
  backup = false
}

template {
  contents = "{{ with secret \"secret/data/nightflex/agent-runtime\" }}{{ .Data.data.auth_jwt_secret }}{{ end }}"
  destination = "/rendered/auth_jwt_secret"
  perms = "0644"
  error_on_missing_key = true
  backup = false
}

template {
  contents = "{{ with secret \"secret/data/nightflex/agent-runtime\" }}{{ .Data.data.auth_db_password }}{{ end }}"
  destination = "/rendered/auth_db_password"
  perms = "0644"
  error_on_missing_key = true
  backup = false
}

template {
  contents = "{{ with secret \"secret/data/nightflex/agent-runtime\" }}{{ .Data.data.auth_app_password }}{{ end }}"
  destination = "/rendered/auth_app_password"
  perms = "0644"
  error_on_missing_key = true
  backup = false
}

template {
  contents = "{{ with secret \"secret/data/nightflex/agent-runtime\" }}{{ .Data.data.auth_smtp_password }}{{ end }}"
  destination = "/rendered/auth_smtp_password"
  perms = "0644"
  error_on_missing_key = true
  backup = false
}

template {
  contents = "{{ with secret \"secret/data/nightflex/agent-runtime\" }}{{ .Data.data.facebook_client_secret }}{{ end }}"
  destination = "/rendered/facebook_client_secret"
  perms = "0644"
  error_on_missing_key = true
  backup = false
}

template {
  contents = "{{ with secret \"secret/data/nightflex/agent-runtime\" }}{{ .Data.data.google_client_secret }}{{ end }}"
  destination = "/rendered/google_client_secret"
  perms = "0644"
  error_on_missing_key = true
  backup = false
}

template {
  contents = "{{ with secret \"secret/data/nightflex/agent-runtime\" }}{{ .Data.data.google_token_encryption_key }}{{ end }}"
  destination = "/rendered/google_token_encryption_key"
  perms = "0644"
  error_on_missing_key = true
  backup = false
}

template {
  contents = "{{ with secret \"secret/data/nightflex/agent-runtime\" }}{{ .Data.data.intra42_client_secret }}{{ end }}"
  destination = "/rendered/intra42_client_secret"
  perms = "0644"
  error_on_missing_key = true
  backup = false
}

template {
  contents = "{{ with secret \"secret/data/nightflex/agent-runtime\" }}{{ .Data.data.two_factor_enrollment_secret_key }}{{ end }}"
  destination = "/rendered/two_factor_enrollment_secret_key"
  perms = "0644"
  error_on_missing_key = true
  backup = false
}

template {
  contents = "{{ with secret \"secret/data/nightflex/agent-runtime\" }}{{ .Data.data.two_factor_keys_local }}{{ end }}"
  destination = "/rendered/two_factor_keys_local"
  perms = "0644"
  error_on_missing_key = true
  backup = false
}

template {
  contents = "{{ with secret \"secret/data/nightflex/agent-runtime\" }}{{ .Data.data.auth_csrf_secret }}{{ end }}"
  destination = "/rendered/auth_csrf_secret"
  perms = "0644"
  error_on_missing_key = true
  backup = false
}

template {
  contents = "{{ with secret \"secret/data/nightflex/agent-runtime\" }}{{ .Data.data.auth_env }}{{ end }}"
  destination = "/rendered/auth_env"
  perms = "0600"
  error_on_missing_key = true
  backup = false
}

template {
  contents = "{{ with secret \"secret/data/nightflex/agent-runtime\" }}{{ .Data.data.monitoring_env }}{{ end }}"
  destination = "/rendered/monitoring_env"
  perms = "0600"
  error_on_missing_key = true
  backup = false
}
