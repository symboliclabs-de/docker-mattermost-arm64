#!/usr/bin/env bash
# Downloads the official Team Edition tarball, verifies its GPG signature and unpacks it.
set -euo pipefail

root="${MM_INSTALL_ROOT:-/}"
mm="${root%/}/mattermost"

: "${MM_VERSION:?MM_VERSION is required, e.g. --build-arg MM_VERSION=12.1.0}"
: "${TARGETARCH:?TARGETARCH is not set (build with BuildKit / docker buildx)}"
: "${MM_RELEASES_URL:?}"
: "${MM_KEY_URL:?}"
: "${MM_KEY_FINGERPRINT:?}"

if [[ ! "${MM_VERSION}" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]]; then
  echo "error: MM_VERSION must look like 12.1.0, got '${MM_VERSION}'" >&2
  exit 1
fi

case "${TARGETARCH}" in
  amd64|arm64) ;;
  *) echo "error: unsupported architecture '${TARGETARCH}' (amd64 and arm64 only)" >&2; exit 1 ;;
esac

file="mattermost-team-${MM_VERSION}-linux-${TARGETARCH}.tar.gz"
url="${MM_RELEASES_URL%/}/${MM_VERSION}/${file}"
workdir="$(mktemp -d)"
export GNUPGHOME="${workdir}/gnupg"
mkdir -m 700 "${GNUPGHOME}"

echo "Downloading ${url}"
curl -fsSL --retry 3 -o "${workdir}/${file}" "${url}"
curl -fsSL --retry 3 -o "${workdir}/${file}.sig" "${url}.sig"
curl -fsSL --retry 3 -o "${workdir}/key.gpg" "${MM_KEY_URL}"

gpg --batch --quiet --import "${workdir}/key.gpg"

# VALIDSIG ends with the primary key fingerprint, so subkey signatures pass too
if ! gpg --batch --status-fd 1 --verify "${workdir}/${file}.sig" "${workdir}/${file}" 2>/dev/null \
    | grep -Eq "^\[GNUPG:\] VALIDSIG .* ${MM_KEY_FINGERPRINT}$"; then
  echo "error: GPG signature of ${file} could not be verified against key ${MM_KEY_FINGERPRINT}" >&2
  exit 1
fi
echo "Signature OK (key ${MM_KEY_FINGERPRINT})"

tar -xzf "${workdir}/${file}" -C "${root}"
test -x "${mm}/bin/mattermost"

mkdir -p "${mm}/data" "${mm}/logs" "${mm}/config" "${mm}/plugins" \
  "${mm}/client/plugins" "${mm}/bleve-indexes" "${mm}/.postgresql"
chmod 700 "${mm}/.postgresql"

rm -r "${workdir:?}"
