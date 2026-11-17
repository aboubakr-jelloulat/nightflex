*This project has been created as part of the 42 curriculum by ajelloul, aqrafi, achat, ael-krai.*

# Nightflex

## Description

Nightflex is a video-streaming website that allows users to search for and watch videos downloaded through the BitTorrent protocol. Users can start watching as soon as enough data is available while the rest of the video continues downloading in the background.

## Instructions

Use Linux with Docker Engine, Docker Compose and Make installed. Start the Docker daemon for the mode you choose, then run the commands below from the repository root.

### Setup

1. Copy the environment examples and create the secrets directory:

   ```bash
   cp backend/services/auth-service/.env.example backend/services/auth-service/.env
   cp infrastructure/waf/.env.example infrastructure/waf/.env
   mkdir -p infrastructure/secrets
   ```

   Fill in the auth service's database, SMTP and OAuth settings. Use `FRONTEND_URL=https://localhost:8443` and configure the OAuth callback URLs for that HTTPS origin.

2. Create these files in `infrastructure/secrets/`, each containing its required value:

   ```text
   auth_db_password.txt
   auth_app_password.txt
   auth_jwt_secret.txt
   auth_csrf_secret.txt
   auth_smtp_password.txt
   facebook_client_secret.txt
   google_client_secret.txt
   google_token_encryption_key.txt
   intra42_client_secret.txt
   two_factor_keys_local.txt
   redis_password.txt
   tmdb_access_token.txt
   postgres_password.txt
   social_app_password.txt
   grafana_admin_user.txt
   grafana_admin_password.txt
   ```

   All values must be nonempty. Use at least 32 characters for `auth_app_password.txt` and different secrets of at least 32 bytes for JWT and CSRF. The Google token encryption file needs a valid Fernet key; `two_factor_keys_local.txt` needs a JSON key map such as `{"v1":"<Fernet key>"}`, matching `TWO_FACTOR_ACTIVE_KEY` in the auth `.env`. Use the Gmail App Password for the SMTP account configured in auth and Grafana. Keep `.env` files and secrets out of Git.

3. Start the project using the appropriate command:

   | Docker mode | Command |
   |---|---|
   | Rootless Docker (default) | `make` or `make all` |
   | Regular Docker (rootful) | `make rootful` |

   Startup creates the local HTTPS certificates, prepares Vault and starts the services. The first run imports your secret files; later runs reuse the values stored in Vault.

4. Trust `infrastructure/cybersec/tls/ca.crt` in your browser, then open:

   - App: [https://localhost:8443](https://localhost:8443)
   - Grafana: [https://localhost:8443/grafana/](https://localhost:8443/grafana/)

   Grafana's initial login uses `grafana_admin_user.txt` and `grafana_admin_password.txt`.

### Updating secrets

After editing files in `infrastructure/secrets/`, import them into the running Vault, then restart through the normal startup command so services read the updated values.

For rootless Docker:

```bash
make vault-import
make
```

For regular Docker:

```bash
make MODE=rootful vault-import
make rootful
```

The import reads all listed secret files. Importing alone does not change passwords in existing PostgreSQL accounts or reset an existing Grafana administrator password; update those accounts separately when needed.

Use `make stop` to stop the applications or `make restart` to restart existing containers. For regular Docker, add `MODE=rootful`, for example `make MODE=rootful stop`. `make clean` removes containers while keeping data; `make fclean` also deletes application database/cache volumes and resets Vault.

### Security and monitoring

- **HTTPS and WAF:** Nginx routes requests to the services. ModSecurity and OWASP CRS inspect incoming traffic, while HTTPS and API rate limits protect access to the application.
- **Vault:** Store credentials and API keys encrypted. Each service uses its own AppRole credentials to read its secrets. Vault and database traffic use private Docker networks. Keep `infrastructure/vault/data/` together with the initialization record in `infrastructure/cybersec/private/`.
- **Monitoring:** Prometheus collects backend metrics, host metrics from node-exporter and container metrics from cAdvisor. Grafana displays request rates, latency, CPU and memory usage, and sends email alerts for failed targets, high host memory usage and missing container metrics. Monitoring data stays in the project-local Prometheus and Grafana `data/` directories.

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
| Frontend | React, TypeScript, Vite, React Router | Builds the single-page user interface, provides type-safe frontend code |
| Backend | Python, FastAPI |  Runs independent asynchronous microservices and exposes the application REST APIs |
| Database | PostgreSQL, SQLAlchemy, Alembic | Stores persistent relational data such as users, comments, saved movies, watch history, and torrent metadata; Alembic manages schema migrations. |
| Cache | Redis | Caches Discovery Service responses to reduce latency and unnecessary requests to external movie providers |
| Download | libtorrent | Connects to BitTorrent peers, downloads file pieces, tracks availability, and prioritizes pieces needed for playback.|
| Streaming | FFmpeg | Converts MKV content to browser compatible fragmented MP4 when required |
| Deployment | Docker Compose, Nginx | Local orchestration, HTTPS routing, and frontend serving. |
| Security | HashiCorp Vault, ModSecurity, OWASP CRS, OpenSSL | Secret management, WAF inspection, and local certificates. |
| Monitoring | Prometheus, Grafana, node-exporter, cAdvisor | Backend, host and container metrics, dashboards, and alerts. |

## Database Schema

You can see the database schema [here](https://dbdiagram.io/d/6afb10da4e0bad6598cf24bc).
see auth database at: https://dbdiagram.io/d/6afb10da4e0bad6598cf24bc

## Features

| Feature | Description | Contributor(s) |
|---|---|---|
| Auth Service | Register users with email verification; sign in with a username or email and password; manage sessions; and recover passwords. Sign in and link accounts using Google, Facebook, or 42. Add email-based verification after sign-in. Manage account information, including deletion, updates, and avatar uploads. | ael-krai |
| Dashboard | Show featured movies, category rows, and watch progress using reusable movie cards. | achat |
| Browse | Let users explore movie categories, view saved and unfinished movies, and search for titles. | achat |
| Torrent Service | Reuse existing downloads or start a new torrent job for a selected movie. Download pieces from peers and track job progress until the movie is ready to stream. | achat |
| Discovery Service | Get movies from TMDB to display on the home page. Search for movies from two torrent sources, Pirate Bay and YTS, and get the magnet link or torrent file. Handle large datasets with filtering and validation. | ajelloul |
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
| Modules of Choice | Major: Browser-compatible MKV streaming with FFmpeg. | 2 |
| Modules of Choice | Minor: Browser-compatible subtitles with SRT-to-WebVTT conversion. | 1 |
|  | **Total** | **21** |

## Custom Modules

### MKV Support (Major, 2 points)

#### What is MKV?

MKV (Matroska Video) is an open multimedia **container**. Like MP4, it can package video, audio, subtitles, and metadata in one file. It is not a codec: an MKV file can contain different video codecs, such as H.264, H.265/HEVC, or AV1.

#### The streaming challenge with MKV

- **Direct browser support is not guaranteed.** Browser and operating-system support differs by container and codec, so direct MKV playback cannot be relied on consistently in Chrome, Safari, or other players.
- **Codec compatibility varies.** An MKV may contain H.265/HEVC or AV1 video, or audio codecs that a browser does not support in its current environment.

#### Solution

Nightflex converts the MKV output to browser-compatible fragmented MP4; if the input video codec is not H.264, it transcodes the video to H.264.

#### How we implement it

Nightflex processes MKV files through FFmpeg and returns a browser-compatible fragmented MP4 stream. No converted MP4 file is written to disk: FFmpeg writes media bytes to standard output, and the Streaming Service forwards those bytes directly to the browser.

Before conversion, `ffprobe` identifies the source video codec:

- If the video is already **H.264**, FFmpeg copies the video stream into the MP4 container (`-c:v copy`). This is **remuxing**: it is fast and does not re-encode video frames.
- If the video uses another codec, such as **H.265/HEVC** or **AV1**, FFmpeg transcodes it to **H.264** (`libx264`, `yuv420p`). H.264 is a reliable baseline for web playback across modern browsers.
- FFmpeg encodes audio as **AAC** to provide a broadly compatible audio track.

### Subtitle Support (Minor, 1 point)

Torrent releases may include subtitles as .srt or .vtt files, but the native HTML video element expects the WebVTT format for its <track> captions. Nightflex adds an independent subtitle compatibility layer so viewers can use available English captions during playback.

When a stream becomes playable, the Streaming Service detects a nearby English `.srt` or `.vtt` file and exposes its availability through `has_english_subtitle`. The Watch page adds an English `<track kind="subtitles">` only when that flag is true. The subtitle endpoint returns `.vtt` files directly and converts `.srt` timestamps from commas to WebVTT-compatible dots before returning `text/vtt`.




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
