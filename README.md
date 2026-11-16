*This project has been created as part of the 42 curriculum by ajelloul, aqrafi, achat, ael-krai.*

# Nightflex

## Description

Nightflex is a video-streaming website that allows users to search for and watch videos downloaded through the BitTorrent protocol. Users can start watching as soon as enough data is available while the rest of the video continues downloading in the background.

## Instructions

Run Nightflex with Docker Compose through the root Makefile. You need Docker
Engine, Docker Compose 2.24 or newer, Make, and private TMDB, SMTP and
OAuth credentials. The Docker images provide OpenSSL and the other runtime tools.

1. Create the local configuration files and add the required secret files to
   `infrastructure/secrets/`:

   ```bash
   cp backend/services/auth-service/.env.example backend/services/auth-service/.env
   cp infrastructure/waf/.env.example infrastructure/waf/.env
   ```

   Fill in the service configuration, set `FRONTEND_URL=https://localhost:8443`,
   and configure each OAuth provider's callback URL for that HTTPS origin.
   Provide the credential files listed in
   [the Vault import script](infrastructure/vault/import.sh), including
   `grafana_admin_user.txt` and `grafana_admin_password.txt`. Grafana gets these
   values from Vault and does not need a monitoring `.env` file.
   Create `auth_app_password.txt` manually as well; it supplies the password for
   the auth database's restricted application role. All credential files must
   contain valid, nonempty values before the first startup. Auth migrations run
   separately before the API starts.
   Never commit `.env` files, secrets, certificates, Vault data or initialization records.

2. Create the local certificate authority, then trust
   `infrastructure/cybersec/tls/ca.crt` in your browser:

   ```bash
   make certs
   ```

3. Start the project with one command:

   ```bash
   make
   ```

   On the first run, `make` initializes Vault and imports the credential files
   automatically before starting the services. Later runs unseal the existing
   Vault and reuse its saved values. The credential-update procedure below is only
   needed when you deliberately change secrets. Keep the existing passwords when
   connecting to existing databases.

   One Vault container runs the server and the setup commands. Each consumer
   authenticates with its own AppRole credentials and reads its permitted secret
   document. Python services use the shared hvac client; PostgreSQL, Redis and
   Grafana use a curl startup script. Docker secrets mount the RoleID and SecretID
   needed for login.

   Auth requests use the restricted PostgreSQL role `auth_app`. The separate
   `auth-migrate` container uses the existing database owner to run migrations
   and grant application permissions before auth starts. On the first startup,
   Vault imports the manually supplied application password; existing data is
   preserved. The auth container does not receive the owner password.

Open the app at [https://localhost:8443](https://localhost:8443), HTTP at
[http://localhost:8080](http://localhost:8080) (redirects to HTTPS), and Grafana
at [https://localhost:8443/grafana/](https://localhost:8443/grafana/).

### Makefile commands

Run these commands from the repository root. `make` and `make all` are equivalent.
The default target performs the full startup sequence:

1. Check or create the local HTTPS certificates.
2. Create the Vault/private and monitoring directories with host permissions `700`.
3. Start Vault, then initialize/import it on the first run or unseal and validate
   the saved installation on later runs. Prepare the service AppRole credentials.
4. Build and recreate the application and monitoring containers. Compose waits for
   the auth database and one-off `auth-migrate` container before starting the auth API.

If a startup step fails, Make stops before running the remaining steps. Vault
starts before its consumers so secrets are available when they launch. No separate
preparation or diagnostic Make targets are needed.

| Command | What it does |
|---|---|
| `make` / `make all` | Prepare certificates, local directories and secrets, start/unseal Vault, then build and recreate the application and monitoring services. |
| `make certs` | Generate or validate the local certificates so you can trust the CA before opening the site. Also runs automatically during `make`. |
| `make stop` | Stop application and monitoring services. Leave Vault running and preserve containers and data. |
| `make restart` | Restart existing application and monitoring containers, excluding the one-off auth migration. Does not rebuild images, unseal Vault or apply changed Compose settings. |
| `make re` | Stop application and monitoring services, then run the complete startup sequence again. Preserves stored data. |
| `make clean` | Remove the stack's containers and networks, including Vault, while retaining persistent data. |
| `make fclean` | Remove containers, networks and Compose-managed named volumes; delete active Vault data, its initialization record and service AppRole credential files. See the data table below before using it. |

Run `make` after changing application code, Compose settings or the WAF template.
It also prepares Vault after a direct Docker or machine restart. `make restart`
is for restarting existing application processes with their current configuration.

### Updating credentials

Changing a file in `infrastructure/secrets/` does not automatically update an
existing Vault installation. After placing the intended values in those files,
use the import operation inside the running Vault container:

```bash
docker compose -f infrastructure/docker/docker-compose.vault.yml \
  exec -T vault timeout 180 sh /work/setup.sh import
make
```

The import replaces secret fields with the local inputs; `make` then recreates
the consumers so they read those values. Importing a different database password
does not change the password inside an existing PostgreSQL database. Keep those
values consistent with existing databases.

### Docker configuration

The Makefile merges the base, monitoring, cybersecurity and Vault Compose files,
in that order. It also includes
`infrastructure/docker/docker-compose.override.yml` when present. This optional
override is ignored by Git and can hold machine-specific settings.

Use a local Linux Docker engine with Compose installed. The Makefile reads the
active Docker context and respects `DOCKER_CONTEXT` / `DOCKER_HOST` selection to
find the Unix socket used by cAdvisor. If necessary, override
`DOCKER_SOCKET_PATH` with the actual host socket path. cAdvisor also mounts Docker's
containerd socket at `/run/containerd/containerd.sock`. The Makefile defaults to
`/run/docker/containerd/containerd.sock` for rootful Docker and
`docker/containerd/containerd.sock` beside the Docker socket for rootless Docker.
Override `CONTAINERD_SOCKET_PATH` if your daemon uses another location.
You can inspect the context
with:

```bash
docker context show
docker context inspect --format '{{.Endpoints.docker.Host}}'
```

`LOCAL_UID` and `LOCAL_GID` are exported for Vault, Prometheus, Grafana and
certificate generation so their bind-mounted files use the local account's
permissions. With rootless Docker, the Makefile uses container UID/GID `0:0`,
which map to the host account running the rootless daemon. These lines are
needed for the local storage setup.

### Persistent data and cleanup

| Data | Location | `make clean` | `make fclean` |
|---|---|---|---|
| PostgreSQL databases and Redis cache | Docker-managed named volumes | Preserved | Deleted |
| Prometheus metrics | `infrastructure/monitoring/prometheus/data/` | Preserved | Preserved |
| Grafana database and settings | `infrastructure/monitoring/grafana/data/` | Preserved | Preserved |
| Encrypted Vault storage | `infrastructure/vault/data/` | Preserved | Deleted |
| Vault initialization record and service RoleID/SecretID files | `infrastructure/cybersec/private/` | Preserved | Active files deleted |
| Input credentials, local `.env` files and certificates | Local ignored files | Preserved | Preserved |

**`make fclean` deletes application data and resets Vault.** Back up anything you
need before using it. A fresh Vault import afterward requires the original input
credentials. Private archives and historical recovery records are not removed.

Monitoring uses project-local directories rather than Docker-managed volumes.
The directories are ignored by Git and prepared by `make`. Upgrading from a
version that used named monitoring volumes does not copy their contents into
these directories automatically. Back up and migrate the data with the affected
service stopped before recreating it; inspect any existing local data before
replacing it.

The stack uses one Nginx/ModSecurity gateway for HTTPS, WAF inspection, API routing
and rate limits. Vault stores secrets encrypted in
`infrastructure/vault/data/`, bind-mounted at `/vault/file`. Its initialization
record is kept in `infrastructure/cybersec/private/vault-init.json`. Keep that
record with the matching Vault data. Prometheus collects backend, host and
container metrics; Grafana loads the provisioned dashboards and datasource.

Grafana evaluates the three provisioned alert rules against Prometheus and sends
Gmail notifications from `nightflex049@gmail.com` to
`nightflexalerting@gmail.com`, including recovery notifications. It retrieves
the SMTP App Password through its existing Vault AppRole and secret document;
no separate alerting container or Vault role is required. Rules and email
routing are provisioned from `infrastructure/monitoring/grafana/provisioning/alerting/`.
Run `make` to apply monitoring changes. Related alerts are grouped for 30 seconds,
updates use a five-minute interval, and ongoing alerts repeat every four hours.

Grafana's initial administrator comes from `grafana_admin_user.txt` and
`grafana_admin_password.txt`; its Gmail App Password comes from
`auth_smtp_password.txt`. The import script stores these in Grafana's own Vault
document. During `make`, Vault setup also fills a missing Grafana SMTP field
from the existing auth-service secret. Grafana retrieves the values at startup, so it
must be recreated or restarted after a secret update. The admin values initialize
a new Grafana database; changing them in Vault does not reset an existing
Grafana account's password. Keep credential values out of Git and the README.

## Team Information

| Login | Role | Responsibilities |
|---|---|---|
| `achat` | Product Owner, Developer | Define product priorities and review features against user requirements. Develop the torrent service, including source validation, download jobs, peer-based downloading, progress tracking, and reuse of completed movies. |
| `ael-krai` | Project Manager, Developer | Coordinate project planning, organize tasks, follow up on development progress, and facilitate team communication. Design and develop the authentication service, including user registration, email verification, login, OAuth 2.0, email-based two-factor authentication, logout, password recovery and profile management |
| `ajelloul` | Technical Lead, Developer | Take responsibility for choosing the tech stack and distributing task delivery responsibilities among team members. Develop the discovery streaming and social service.|
| `aqrafi` | Architect, Developer | Design the infrastructure and private service networks. Develop the cybersecurity module with an Nginx/ModSecurity WAF, HTTPS certificates and Vault secret management. Set up Prometheus metrics, Grafana dashboards and alerts. |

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
| Deployment | Docker Compose, Nginx | Local orchestration, HTTPS routing, and frontend serving. |
| Security | HashiCorp Vault, ModSecurity, OWASP CRS, OpenSSL | Secret management, WAF inspection, and local certificates. |
| Monitoring | Prometheus, Grafana, node-exporter, cAdvisor | Backend, host and container metrics, dashboards, and alerts. |

## Database Schema

You can see the database schema [here](https://dbdiagram.io/d/6a7728e2829f06bdc8ad2d95).
see auth database at: https://dbdiagram.io/d/Copy-of-Untitled-Diagram-6ae3cb6bed134e407e4814f8

## Features

| Feature | Description | Contributor(s) |
|---|---|---|
| Auth Service | Register users with email verification; sign in with a username or email and password; manage sessions; and recover passwords. Sign in and link accounts using Google, Facebook, or 42. Add email-based verification after sign-in. Manage account information, including deletion, updates, and avatar uploads. | ael-krai |
| Dashboard | Show featured movies, category rows, and watch progress using reusable movie cards. | achat |
| Browse | Let users explore movie categories, view saved and unfinished movies, and search for titles. | achat |
| Discovery Service | Get movies from TMDB to display on the home page. Search for movies from two torrent sources, Pirate Bay and YTS, and get the magnet link or torrent file. Handle large datasets with filtering and validation. | ajelloul |
| Torrent Service | Reuse existing downloads or start a new torrent job for a selected movie. Download pieces from peers and track job progress until the movie is ready to stream. | achat |
| Streaming Service | Stream video to the browser while the remaining pieces download in the background. Support HTTP byte-range requests, allowing users to seek to any part of the video while it is still downloading. Serve MP4 files directly, convert MKV files to MP4 on the fly using FFmpeg, and stream them to the user. | ajelloul |
| Social Service | Allow users to save movies to their watchlist, track watch history, and leave comments on movies. | ajelloul |
| Security | Protect incoming requests with an Nginx/ModSecurity WAF, HTTPS and API rate limits. Store credentials and API keys encrypted in Vault, and let services fetch their own secrets using AppRole authentication. Keep Vault and database traffic on private Docker networks. | aqrafi |
| Monitoring | Collect metrics from seven Prometheus targets, including all four backend services, node-exporter and cAdvisor. Display eight Grafana panels for requests, latency, host and container resources. Grafana evaluates alerts for unavailable targets, high host memory usage and missing container metrics, and sends email notifications. | aqrafi |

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

- [NGINX reverse proxy](https://docs.nginx.com/nginx/admin-guide/web-server/reverse-proxy/)
- [OWASP CRS documentation](https://coreruleset.org/docs/)
- [Vault AppRole authentication](https://developer.hashicorp.com/vault/docs/auth/approle)
- [Prometheus overview](https://prometheus.io/docs/introduction/overview/)
- [Grafana provisioning](https://grafana.com/docs/grafana/latest/administration/provisioning/)

### AI Usage

AI was used as a learning and research assistant to clarify unfamiliar concepts, find documentation, and discuss implementation approaches. The team reviewed the results, made the technical decisions, and remained responsible for the code, testing, and security of the project.
