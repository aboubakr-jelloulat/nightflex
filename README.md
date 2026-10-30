*This project has been created as part of the 42 curriculum by ajelloul, aqrafi, achat, ael-krai.*

# Nightflex

## Description

Nightflex is a video-streaming website that allows users to search for and watch videos downloaded through the BitTorrent protocol. Users can start watching as soon as enough data is available while the rest of the video continues downloading in the background.

## Instructions

### Prerequisites

- Docker Engine and Docker Compose v2
- A TMDB access token
- SMTP credentials for email features
- OAuth credentials for the providers you want to enable

### Configuration

1. Create the auth service configuration:

   ```bash
   cp backend/services/auth-service/.env.example backend/services/auth-service/.env
   ```

2. Fill in `backend/services/auth-service/.env`. Configure the database, SMTP, frontend URL, OAuth providers, and 2FA settings for your environment.

3. Create `infrastructure/secrets/` and add the files used by Docker Compose:

   ```text
   tmdb_access_token.txt                 redis_password.txt
   postgres_password.txt                 social_app_password.txt
   auth_jwt_secret.txt                   auth_db_password.txt
   auth_smtp_password.txt                google_client_secret.txt
   google_token_encryption_key.txt       facebook_client_secret.txt
   intra42_client_secret.txt             two-factor_enrollment_secret_key.txt
   two_factor_keys_local.txt
   ```

### Run

From the repository root:

```bash
docker compose -f infrastructure/docker/docker-compose.yml up --build
```

Open [https://localhost:8008](https://localhost:8008).

Useful commands:

```bash
# Stop services
docker compose -f infrastructure/docker/docker-compose.yml down

# Remove services and volumes
docker compose -f infrastructure/docker/docker-compose.yml down -v
```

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
| Security | (aqrafi pls fill in). | aqrafi |
| Monitoring | (aqrafi pls fill in). | aqrafi |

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
