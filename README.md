# Mattermost Team Edition for ARM64

Multi-arch Docker images (`linux/arm64` and `linux/amd64`) of
[Mattermost Team Edition](https://mattermost.com/), built from the **official,
GPG-signed release tarballs** that Mattermost publishes on
`releases.mattermost.com`.

Mattermost only publishes amd64 container images. If you run Mattermost on an
ARM server (Ampere/Graviton/Hetzner CAX, Raspberry Pi, …), this image is a
drop-in replacement for `mattermost/mattermost-team-edition`.

```
ghcr.io/symboliclabs-de/docker-mattermost-arm64:<version>
```

> **Unofficial.** This project is not affiliated with or endorsed by
> Mattermost, Inc. Mattermost does not officially support arm64 for production
> use. The image contains the unmodified Team Edition binaries; nothing is
> patched or rebuilt from source.

## What's inside

- The official Team Edition tarball for the target architecture
  (`mattermost-team-<version>-linux-<arch>.tar.gz`), downloaded at build time
- GPG signature check against the pinned Mattermost build key
  (`A1B31D46F0F3A10B02CF2D44F8F2C31744774B28`). The build fails if the
  signature does not match.
- Ubuntu 24.04 (noble) base with the same runtime packages as the official
  image (document text extraction for search, MIME types, CA certificates,
  tzdata), plus `curl` for compose healthchecks
- Same layout as the official image: everything under `/mattermost`, runs as
  user `mattermost` with **UID/GID 2000**, same environment, ports
  (8065, 8067, 8074), volumes and health check

## Tags

| Tag | Meaning |
|---|---|
| `12.1.0` | exact version (recommended for production) |
| `12.1` | newest patch release of the 12.1 line |
| `12` | newest release of major version 12 |
| `latest` | newest release overall |

Every release line from `MIN_VERSION` (currently 11.7, the current ESR) onward
that Mattermost still maintains is kept up to date: a daily job publishes new
upstream releases, and a weekly job rebuilds the newest patch of each line to
pick up base image security updates. A line counts as maintained while
Mattermost has shipped a release for it within the last 60 days. Images of
older lines stay available but are no longer rebuilt.

Pin an exact version and upgrade on purpose. Mattermost migrates the database
on startup, so an unplanned jump between versions can't be undone without a
backup.

## Usage

### Docker Compose

```yaml
services:
  postgres:
    image: postgres:17-alpine
    restart: unless-stopped
    environment:
      POSTGRES_USER: mmuser
      POSTGRES_PASSWORD: change-me
      POSTGRES_DB: mattermost
    volumes:
      - postgres-data:/var/lib/postgresql/data

  mattermost:
    image: ghcr.io/symboliclabs-de/docker-mattermost-arm64:12.1.0
    restart: unless-stopped
    depends_on:
      - postgres
    ports:
      - "8065:8065"
    environment:
      TZ: Europe/Berlin
      MM_SQLSETTINGS_DRIVERNAME: postgres
      MM_SQLSETTINGS_DATASOURCE: postgres://mmuser:change-me@postgres:5432/mattermost?sslmode=disable&connect_timeout=10
      MM_BLEVESETTINGS_INDEXDIR: /mattermost/bleve-indexes
      MM_SERVICESETTINGS_SITEURL: https://chat.example.com
    volumes:
      - mattermost-config:/mattermost/config
      - mattermost-data:/mattermost/data
      - mattermost-logs:/mattermost/logs
      - mattermost-plugins:/mattermost/plugins
      - mattermost-client-plugins:/mattermost/client/plugins
      - mattermost-bleve:/mattermost/bleve-indexes

volumes:
  postgres-data:
  mattermost-config:
  mattermost-data:
  mattermost-logs:
  mattermost-plugins:
  mattermost-client-plugins:
  mattermost-bleve:
```

Bind-mounted host directories must be owned by UID/GID 2000:

```sh
sudo chown -R 2000:2000 ./volumes/mattermost
```

### Switching from another image

Replace the image reference and keep your volumes. If the previous image ran
Mattermost under a different UID, fix the ownership of the Mattermost volumes
once (config, data, logs, plugins, client/plugins, bleve-indexes):

```sh
docker run --rm -u 0 -v <volume>:/v alpine chown -R 2000:2000 /v
```

Before upgrading, back up the database and the `config` and `data` volumes,
and follow Mattermost's
[upgrade notes](https://docs.mattermost.com/upgrade/important-upgrade-notes.html).
Upgrading from one ESR to the next is the tested path.

## Building locally

```sh
docker buildx build \
  --platform linux/arm64 \
  --build-arg MM_VERSION=12.1.0 \
  -t mattermost-arm64:12.1.0 \
  --load .
```

Build arguments:

| Argument | Default | Description |
|---|---|---|
| `MM_VERSION` | (required) | Mattermost version, e.g. `12.1.0` |
| `MM_KEY_FINGERPRINT` | `A1B31D46…44774B28` | expected signing key fingerprint |
| `MM_RELEASES_URL` | `https://releases.mattermost.com` | download base URL |
| `MM_KEY_URL` | `https://deb.packages.mattermost.com/pubkey.gpg` | signing key URL |
| `PUID` / `PGID` | `2000` | user and group ID inside the container |
| `UBUNTU_VERSION` | `noble` | Ubuntu base image tag |

## How releases are built

`.github/workflows/build.yml` runs `scripts/plan.py`, which reads the stable
releases of [mattermost/mattermost](https://github.com/mattermost/mattermost/releases),
picks the newest patch of every maintained line at or above `MIN_VERSION` and
builds the ones that aren't published yet. You can also run the workflow manually for a
single version or to force a rebuild.

To stop building an old line, raise `MIN_VERSION`.

## License

The files in this repository are released under the [MIT License](LICENSE).

Mattermost Team Edition itself is distributed by Mattermost, Inc. under its
own license terms (see `/mattermost/LICENSE.txt` and
`/mattermost/NOTICE.txt` inside the image). "Mattermost" is a trademark of
Mattermost, Inc.
