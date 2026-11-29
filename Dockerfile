# syntax=docker/dockerfile:1

ARG UBUNTU_VERSION=noble

FROM ubuntu:${UBUNTU_VERSION} AS download

SHELL ["/bin/bash", "-o", "pipefail", "-c"]

RUN apt-get update \
  && DEBIAN_FRONTEND=noninteractive apt-get install --no-install-recommends -y \
    ca-certificates \
    curl \
    gnupg \
  && rm -rf /var/lib/apt/lists/*

ARG MM_VERSION
ARG TARGETARCH
ARG MM_RELEASES_URL=https://releases.mattermost.com
ARG MM_KEY_URL=https://deb.packages.mattermost.com/pubkey.gpg
# The build fails unless the tarball is signed by exactly this key
ARG MM_KEY_FINGERPRINT=A1B31D46F0F3A10B02CF2D44F8F2C31744774B28

COPY --chmod=0755 scripts/fetch-mattermost.sh /usr/local/bin/fetch-mattermost
RUN fetch-mattermost

FROM ubuntu:${UBUNTU_VERSION}

SHELL ["/bin/bash", "-o", "pipefail", "-c"]

ARG PUID=2000
ARG PGID=2000

RUN apt-get update \
  && DEBIAN_FRONTEND=noninteractive apt-get install --no-install-recommends -y \
    ca-certificates \
    curl \
    media-types \
    mailcap \
    unrtf \
    wv \
    poppler-utils \
    tidy \
    tzdata \
  && rm -rf /var/lib/apt/lists/* \
  && groupadd --gid "${PGID}" mattermost \
  && useradd --uid "${PUID}" --gid "${PGID}" --comment "" --home-dir /mattermost --no-create-home --shell /usr/sbin/nologin mattermost

COPY --from=download --chown=${PUID}:${PGID} /mattermost /mattermost

ENV PATH="/mattermost/bin:${PATH}" \
    MM_SERVICESETTINGS_ENABLELOCALMODE="true" \
    MM_INSTALL_TYPE="docker"

USER mattermost
WORKDIR /mattermost

HEALTHCHECK --interval=30s --timeout=10s \
  CMD ["/mattermost/bin/mmctl", "system", "status", "--local"]

EXPOSE 8065 8067 8074

VOLUME ["/mattermost/data", "/mattermost/logs", "/mattermost/config", "/mattermost/plugins", "/mattermost/client/plugins"]

CMD ["/mattermost/bin/mattermost"]
