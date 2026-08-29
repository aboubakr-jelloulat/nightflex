# Database Schema - Auth + Profile Service

```sql
// ---------------- AUTH + PROFILE SERVICE (one DB) ----------------

Table auth.users {
  id UUID [primary key, default: `gen_random_uuid()`]
  username varchar [unique, not null]
  email varchar [unique, not null]
  password_hash varchar [note: 'nullable if OAuth-only account']
  is_verified boolean [default: false]
  is_2fa_enabled boolean [default: false]
  two_factor_secret text [note: 'encrypted TOTP secret, nullable until 2FA setup']
  first_name varchar [not null]
  last_name varchar [not null]
  bio text
  avatar_url varchar [note: 'default avatar path when null']
  created_at timestamp [default: `now()`]
  updated_at timestamp [default: `now()`]

  Note: 'AUTH SERVICE DB - user identity + profile (merged)'
}

Table auth.oauth_links {
  id UUID [primary key, default: `gen_random_uuid()`]
  user_id UUID [not null]
  provider varchar [not null, note: 'google | facebook | 42']
  provider_user_id varchar [not null]
  created_at timestamp [default: `now()`]

  indexes {
    (provider, provider_user_id) [unique]
    (user_id, provider) [unique]
  }
}

Table auth.refresh_tokens {
  id UUID [primary key, default: `gen_random_uuid()`]
  user_id UUID [not null]
  token_hash varchar [not null]
  expires_at timestamp [not null]
  revoked boolean [default: false]
  created_at timestamp [default: `now()`]

  indexes {
    token_hash [unique]
  }
}

Table auth.password_reset_tokens {
  id UUID [primary key, default: `gen_random_uuid()`]
  user_id UUID [not null]
  token_hash varchar [not null]
  expires_at timestamp [not null]
  used boolean [default: false]
  created_at timestamp [default: `now()`]

  indexes {
    token_hash [unique]
  }
}

Table auth.two_factor_recovery_codes {
  id UUID [primary key, default: `gen_random_uuid()`]
  user_id UUID [not null]
  code_hash varchar [not null, note: 'hashed, like tokens']
  used boolean [default: false]
  created_at timestamp [default: `now()`]

  indexes {
    code_hash [unique]
  }
}

Ref: auth.oauth_links.user_id > auth.users.id // real FK, same DB
Ref: auth.refresh_tokens.user_id > auth.users.id // real FK, same DB
Ref: auth.password_reset_tokens.user_id > auth.users.id // real FK, same DB
Ref: auth.two_factor_recovery_codes.user_id > auth.users.id // real FK, same DB
```
