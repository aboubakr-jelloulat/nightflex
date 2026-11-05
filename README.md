*This project has been created as part of the 42 curriculum by ajelloul, aqrafi, achat, ael-krai.*

# Nightflex

## Description

Nightflex is a video-streaming website that allows users to search for and watch videos downloaded through the BitTorrent protocol. Users can start watching as soon as enough data is available while the rest of the video continues downloading in the background.

## Instructions

This deployment integrates team `main` at
`71a3862a03fddcf4177997624345e3390b2d1aa2` with the monitoring and cybersecurity
module. Use the root Makefile so the base, monitoring, cybersecurity and Vault
Compose files are combined consistently.

### Prerequisites

Linux is the primary deployment target.

- Docker Engine or Docker Desktop, with Docker Compose v2 supporting `!reset`
- Python 3 and Make
- A TMDB access token
- SMTP credentials for email features
- OAuth credentials for the providers you want to enable
- Enough free disk space for image builds, database writes and logs

### One-time setup for a new installation

Prepare the local WAF configuration:

```bash
cp infrastructure/waf/.env.example infrastructure/waf/.env
```

This ignored `.env` contains nonsecret WAF settings. It is separate from the
17 Vault-managed runtime input files.

1. Prepare the auth configuration:

   ```bash
   cp backend/services/auth-service/.env.example backend/services/auth-service/.env
   ```

2. Fill in `backend/services/auth-service/.env`. Configure the database, SMTP, frontend URL, OAuth providers, and 2FA settings for your environment.

   Use `https://localhost:8443` for the local frontend URL and matching provider
   callback/origin settings.

3. Prepare the separate Grafana login:

   ```bash
   cp infrastructure/monitoring/.env.example infrastructure/monitoring/.env
   ```

   Replace the placeholders privately. Grafana signup and anonymous access are
   disabled.

4. Create `infrastructure/secrets/` and supply the team's existing private inputs:

   ```text
   tmdb_access_token.txt                 redis_password.txt
   postgres_password.txt                 social_app_password.txt
   auth_jwt_secret.txt                   auth_db_password.txt
   auth_smtp_password.txt                google_client_secret.txt
   google_token_encryption_key.txt       facebook_client_secret.txt
   intra42_client_secret.txt             two_factor_enrollment_secret_key.txt
   two_factor_keys_local.txt             social_db_root_password.txt
   auth_csrf_secret.txt
   ```

   Keep environment values, secret files and operator material out of Git. Keep
   existing private inputs when upgrading an initialized installation.
   `social_db_root_password.txt` remains an input of the existing Vault runtime
   document for compatibility; PostgreSQL does not use it.

5. Generate the local TLS certificates:

   ```bash
   make certs
   ```

   This runs OpenSSL in a one-shot Docker container using the pinned WAF image,
   which Docker downloads if absent. Files are saved in the ignored
   `infrastructure/cybersec/tls/` directory. Valid certificates are reused;
   incomplete, invalid or expired state is rejected without replacing
   working files. Docker must be running and able to bind-mount the project.
   The command does not use `sudo`, install host packages or change trust stores.

   Run one certificate-generation command at a time. If the first generation
   is interrupted, partial files are preserved for inspection; later runs
   reject incomplete state instead of overwriting it.

   Trust `infrastructure/cybersec/tls/ca.crt` manually in your browser/client.
   On Linux, use the certificate authority settings supported by your browser
   or client. Installing the CA into the system-wide trust store is optional
   and may require administrator privileges.

   On macOS, import it into your **login** keychain using Keychain Access, then
   review its **Trust** settings for SSL. See Apple's
   [import instructions](https://support.apple.com/guide/keychain-access/kyca35961/mac)
   and [certificate trust settings](https://support.apple.com/guide/keychain-access/kyca11871/mac).
   School policies may restrict these changes or require administrator approval.

   Browsers must trust the CA for the stream-authentication service worker;
   bypassing a certificate warning is not a replacement for CA trust. Import
   only `ca.crt`, never a `.key` file. Keep the CA private key private. Trust
   normally needs to be configured once while the same CA is reused.

   After the stack is running, verify HTTPS without changing system trust:

   ```bash
   curl --cacert infrastructure/cybersec/tls/ca.crt https://localhost:8443/healthz
   ```

6. Prepare Vault and start the deployment:

   ```bash
   make
   ```

   `make` reuses the certificates, starts Vault, initializes a genuinely new
   store, unseals it, seeds the new Agent document from the 17 prepared inputs if absent,
   configures the Agent AppRole, renders the stored inputs and starts the apps.
   To prepare only Vault, use `make vault-ready`.

   Setup stops if Vault is uninitialized while old recovery records exist.
   Confirm or restore the intended storage before proceeding; do not delete
   recovery records to bypass this check. Unseal keys are not a backup of the
   stored secrets. Initialization output and AppRole credentials are saved privately;
   protect them and do not commit them. Export replacement is atomic
   per file, not across the whole set.

### Daily startup and an existing installation

Preserve existing Vault data, recovery material and private inputs, then run:

```bash
make
```

The bootstrap reuses the initialized store, uses the verified current
recovery record after a rekey when present, and unseals if needed. It issues
fresh AppRole credentials; Agent authenticates with them and renders the files. Local input edits are not imported automatically on later starts:
startup exports the stored Vault values. To update stored values, use `make vault-import` before starting the apps.
The bootstrap validates all 17 text inputs before a write. `make vault-check`
is a quicker file-presence check.
The temporary bootstrap container reads its operator credential privately;
no interactive login is required. Agent receives RoleID/SecretID files only. `make vault-status` reports state and
`make vault-shell` opens the container for advanced operator procedures.

- Application: [https://localhost:8443](https://localhost:8443)
- HTTP entry: [http://localhost:8080](http://localhost:8080), redirected to HTTPS
- Grafana: [https://localhost:8443/grafana/](https://localhost:8443/grafana/)

Useful commands:

```bash
make stop     # Stop consumers while keeping Vault available
make restart  # Restart consumers
make clean    # Bring the stack down while retaining named volumes
make fclean   # Remove the stack and named volumes, including databases and Vault
```

`make fclean` keeps local `.env` files, secret inputs and recovery records on disk.
The following startup will stop if its now-empty Vault volume conflicts with
those retained recovery records. Restore the intended storage or explicitly
prepare a separate fresh installation; `fclean` is not a Vault repair command.

Stopping Vault seals it again. Review optional local Compose overrides before
use. Upstream auth startup runs database migrations: back up existing databases
and review new migrations before starting a newer version. Changing source
files alone does not undo a migration.

### Local checks

```bash
make check
sh scripts/check-alerts.sh
```

These credential-free module checks validate Compose/TLS boundaries, proxy and
cAdvisor isolation and alert firing/recovery. CI
runs them; they do not substitute for peer application acceptance tests.

After building and starting this source version:

```bash
python3 scripts/security-smoke.py --output /tmp/nightflex-edge-checks.json
```

The smoke script uses the local CA and checks the gateway boundary. It does not
create accounts, send real email or start downloads, and does not certify all
application logic or peer torrent-source validation.

## Monitoring and security deployment

- WAF: `http://localhost:8080` redirects to `https://localhost:8443`.
- Traefik accepts traffic from the WAF on the private edge network. File routing
  clears client identity headers and applies forward authentication to protected
  API prefixes. Public catalogue routes remain public.
- Database/cache networks are separate from the edge. Exporters, application
  metrics and Grafana access have separate private monitoring networks.
- Discovery, social and torrent trust forwarded scheme information only from
  Traefik at its fixed application-network address. This keeps authenticated
  redirects on HTTPS without trusting client-supplied forwarding headers.
- Docker limits the torrent container to 2 CPUs, 2 GiB and 128 processes by
  default; CPU/memory limits can be set with `TORRENT_CPUS` and
  `TORRENT_MEMORY_LIMIT`. These are infrastructure limits, not changes to
  upstream torrent admission or download logic.
- Grafana: `https://localhost:8443/grafana/`, with its own login. Signup and
  anonymous access are disabled. Use a private `infrastructure/monitoring/.env`;
  `.env.example` contains placeholder input names only.
- Prometheus scrapes itself, node-exporter, cAdvisor, discovery and torrent.
  Existing `/livez` probes are excluded by the upstream application wrappers.
  The dashboard contains eight panels; HTTP duration is a mean. `TargetDown`,
  `HostMemoryHigh` and `ContainerMetricsMissing` rules are provisioned.
  External notification delivery
  is not configured by this module.
- Vault stores the flat `nightflex/agent-runtime` document and Agent renders
  the existing 17 input files. No new backend SDK is needed. Its API is HTTP on
  an isolated internal network; storage uses encrypted Raft persistence.
  Bootstrap issues a 24-hour reusable SecretID each startup; Agent obtains a
  one-hour read-only token. Older SecretIDs expire or can be revoked explicitly.

cAdvisor reads Docker names and container CPU/memory metrics directly. Grafana
uses its native `name` label; there is no custom Python metadata collector or
textfile volume. Node-exporter supplies host metrics separately.

cAdvisor connects to the Docker API as UID 0, drops all capabilities, uses a
read-only root filesystem and stays on the private monitoring network. Its
read-only Docker socket mount still grants Docker API authority. It mounts
sysfs and the host root read-only for cgroups and Docker container discovery.
This broader host access replaces the isolated helper design; no host ports,
extra capabilities, devices or privileged mode are enabled.
`ContainerMetricsMissing` detects a reachable cAdvisor without named memory
metrics. It replaces the old helper-specific freshness alert.

### Recovery and maintenance

Automatic local unsealing reads the matching key from the ignored private
recovery record. AppRole authenticates Agent after unsealing; it is not a
KMS/HSM auto-unseal provider. Keep recovery material private and backed up.

Unseal shares disclosed in chat, logs or screenshots require a controlled
`vault operator rekey` operation; refreshing AppRole credentials does not replace
them. Take a Raft snapshot, request verification, save the replacement shares
privately before completing verification, and retain historical shares with
their corresponding backups. Separately revoke any tokens that were exposed.
Keep current replacement shares in a separate ignored recovery record, such as
`infrastructure/cybersec/private/vault-current-recovery.json`. After a rekey,
use the current record to unseal; original `vault-init.json` shares belong to
historical backups. Its separate administrator token may still be active.
Do not commit or attach either file.

For an existing installation, preserve its data and initialization material.
The retained Vault input schema includes an unused legacy social-root-password
input for compatibility; it is not mounted into the upstream social database.
Do not reinitialize or delete Vault storage as a recovery shortcut.

A real deployment hostname requires its own certificate and matching
origin/OAuth settings. Certificate renewal is a deliberate operator procedure;
never automatically delete working keys on startup. External alert notification
delivery and disk-space alerts are not configured by this module.

Local runtime inputs, exported secrets, certificates, Vault data and private
operator material are excluded from Git. Review the public diff before a push;
older audit reports do not prove that peer application fixes are present.

## Team Information

| Login | Role | Responsibilities |
|---|---|---|
| `achat` | Product Owner, Developer | (achat pls fill in) |
| `ael-krai` | Project Manager, Scrum Master, Developer | Coordinate project planning, organize tasks, follow up on development progress, and facilitate team communication. Design and develop the authentication service, including user registration, email verification, login, OAuth 2.0, email-based two-factor authentication, session management, password recovery |
| `ajelloul` | Technical Lead, Developer | Take responsibility for choosing the tech stack and distributing task delivery responsibilities among team members. Develop the discovery streaming and social service.|
| `aqrafi` | Architect, Developer | (aqrafi pls fill in) |

## Project Management

Work is divided by service ownership and integrated through GitHub pull requests. The team uses **GitHub Issues** to track tasks and **Discord** for daily communication and technical discussion.

## Technical Stack

| Area | Technology | Use |
|---|---|---|
| Frontend | React, TypeScript, Vite, React Router | Browser interface and reusable components. |
| Backend | Python, FastAPI | Independent services. |
| Database | PostgreSQL, SQLAlchemy, Alembic | Persistent relational data and migrations. |
| Cache | Redis | Discovery-service cache. |
| Download | libtorrent | Torrent download. |
| Streaming | FFmpeg | Media processing and playback. |
| Deployment | Docker Compose, Traefik, Nginx | Local orchestration, routing, and frontend serving. |
| Security | Vault, ModSecurity/WAF | Secret management and edge protection. |
| Monitoring | Prometheus, Grafana | Monitoring and alerting. |

## Database Schema

You can see the database schema [here](https://dbdiagram.io/d/6a7728e2829f06bdc8ad2d95).
see auth database at: https://dbdiagram.io/d/Copy-of-Untitled-Diagram-6ae3cb6bed134e407e4814f8

## Features

| Feature | Description | Contributor(s) |
|---|---|---|
| Auth Service | Register users with email verification; sign in with a username or email and password; manage sessions; and recover passwords. Sign in and link accounts using Google, Facebook, or 42. Add email-based verification after sign-in. Manage account information, including deletion, updates, and avatar uploads. | ael-krai |
| Discovery Service | Get movies from TMDB to display on the home page. Search for movies from two torrent sources, Pirate Bay and YTS, and get the magnet link or torrent file. Handle large datasets with filtering and validation. | ajelloul |
| Torrent Service | (achat fill in). | achat |
| Streaming Service | Stream video to the browser while the remaining pieces download in the background. Support HTTP byte-range requests, allowing users to seek to any part of the video while it is still downloading. Serve MP4 files directly, convert MKV files to MP4 on the fly using FFmpeg, and stream them to the user. | ajelloul |
| Social Service | Allow users to save movies to their watchlist, track watch history, and leave comments on movies. | ajelloul |
| Security | Local CA/TLS, ModSecurity WAF and private Traefik routing with forward authentication; separate data/metrics networks; Vault Agent AppRole authentication and runtime-secret rendering; deployment resource and privilege controls. | aqrafi |
| Monitoring | Prometheus scrapes five targets; Grafana provisions eight panels; target, host-memory and missing-container-metric alerts; cAdvisor CPU/memory counters with native Docker names; local and CI regression checks. | aqrafi |

## Modules

| Category | Module | Points |
|---|---|---:|
| Web | Major: Use a framework for both the frontend and backend. | 2 |
| Web | Minor: Use a frontend framework. | 1 |
| Web | Minor: Use a backend framework. | 1 |
| Web | Minor: Use an ORM for the database. | 1 |
| Web | Minor: Custom-made design system with reusable components, including a color palette, typography, and icons (minimum: 10 reusable components). | 1 |
| Web | Minor: Implement advanced search functionality with filters, sorting, and pagination. | 1 |
| Accessibility and Internationalization | Major: Complete accessibility compliance (WCAG 2.1 AA) with screen-reader support, keyboard navigation, and assistive technologies. | 2 |
| Accessibility and Internationalization | Minor: Support additional browsers. | 1 |
| User Management | Minor: Implement remote authentication with OAuth 2.0. | 1 |
| User Management | Minor: Implement a complete 2FA system for users. | 1 |
| Cybersecurity | Major: Implement a hardened WAF/ModSecurity and HashiCorp Vault for secrets. | 2 |
| DevOps | Major: Monitoring system with Prometheus and Grafana. | 2 |
| DevOps | Major: Backend as microservices. | 2 |
| Modules of Choice | Major: Implement a custom module that is not listed above. | 2 |
|  | **Total** | **19** |

## Custom Module: MKV and WEBRip Support

### MKV

#### The streaming challenge

We want to start watching while the torrent is still downloading. If a player needs data from a part that has not arrived yet, playback or seeking can stall.

Matroska’s seek index, called Cues, may be near the end of the file. Missing Cues can make seeking harder, but MKV does not require the whole file or index before playback can start.

Nightflex sends an MP4 stream to the browser with compatible video and audio codecs.

#### How Nightflex solves it

Remuxing copies existing video and audio streams into a new container without re-encoding them. When both streams are compatible and copied, this is fast and preserves their quality.

In this pipeline, FFmpeg copies video with `-c:v copy` and re-encodes audio to AAC stereo with `-c:a aac -ac 2`. The video avoids re-encoding; the audio is not a lossless copy.

FFmpeg produces fragmented MP4 and sends it through standard output. The service reads chunks and streams them to the browser as they arrive.


#### The authentication challenge

Nightflex uses Argon2id to hash and verify passwords. However, Argon2id is computationally expensive, requiring significant CPU and memory resources.

FastAPI uses an asynchronous event loop to handle concurrent requests. Running password verification directly inside an asynchronous endpoint would block the event loop until verification finishes, potentially delaying other users requests.

#### How Nightflex solves it

Nightflex uses asyncio.to_thread() to execute Argon2id password verification in a separate worker thread.

This allows the event loop to continue processing other requests while password verification runs. Once verification completes, the authentication process resumes with the result.

This approach improves server responsiveness without weakening password security or changing the Argon2id verification process.

### WEBRip

#### The streaming challenge

For a WEBRip in MP4 format, the index, called the `moov` atom, is written at the end of the file during the initial raw-encoding process. If the `moov` atom is not present, the browser cannot start playback until the entire file is downloaded.

#### How Nightflex solves it

When the service starts streaming, it first gets the final chunk of the file and downloads it first.

## Resources

- [BitTorrent protocol](https://www.bittorrent.org/beps/bep_0003.html)
- [FFmpeg stream copy](https://ffmpeg.org/ffmpeg.html#Streamcopy)
- [Matroska streaming](https://www.matroska.org/technical/streaming.html)
- [Blog: How Does BitTorrent Work?](https://skerritt.blog/bit-torrent/#%F0%9F%93%91-high-level-overview)
- [Medium: Integrating Redis Caching in FastAPI](https://medium.com/@dronarajgyawali/integrating-redis-caching-in-fastapi-the-right-way-edb212183d45)

- [OAuth 2.0 — RFC 6749](https://www.rfc-editor.org/rfc/rfc6749)
- [JWT — RFC 7519](https://www.rfc-editor.org/rfc/rfc7519)
- [OWASP Authentication Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Authentication_Cheat_Sheet.html)

### AI Usage

AI was used as a learning and research assistant to clarify unfamiliar concepts, find documentation, and discuss implementation approaches. The team reviewed the results, made the technical decisions, and remained responsible for the code, testing, and security of the project.
