#!/usr/bin/env bash
# Build a release tarball from a git tag, including the prebuilt frontend.
# Usage: scripts/package-release.sh v0.1.0
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TAG="${1:-}"

[ -n "$TAG" ] || { printf 'usage: %s vX.Y.Z\n' "$0" >&2; exit 1; }
git -C "$ROOT" rev-parse -q --verify "refs/tags/$TAG" >/dev/null || { printf 'Tag not found: %s\n' "$TAG" >&2; exit 1; }

VERSION="${TAG#v}"
PREFIX="assistant-ai-time-$VERSION"
OUT="$ROOT/dist-release"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
mkdir -p "$OUT"

echo "Exporting $TAG..."
git -C "$ROOT" archive --prefix="$PREFIX/" "$TAG" -o "$TMP/source.tar"
tar xf "$TMP/source.tar" -C "$TMP"

if command -v npm >/dev/null 2>&1; then
  echo "Building frontend..."
  (cd "$ROOT/frontend" && npm ci && npm run build)
elif [ -d "$ROOT/frontend/dist" ]; then
  echo "npm not found; using existing frontend/dist"
else
  echo "ERROR: npm is required to build the frontend (or provide frontend/dist)." >&2
  exit 1
fi

mkdir -p "$TMP/$PREFIX/frontend"
cp -a "$ROOT/frontend/dist" "$TMP/$PREFIX/frontend/dist"
printf '%s\n' "$VERSION" > "$TMP/$PREFIX/VERSION"

echo "Packaging..."
tar czf "$OUT/${PREFIX}.tar.gz" -C "$TMP" "$PREFIX"
(cd "$OUT" && sha256sum "${PREFIX}.tar.gz" > "${PREFIX}.tar.gz.sha256")

echo "Created:"
ls -lh "$OUT/${PREFIX}.tar.gz" "$OUT/${PREFIX}.tar.gz.sha256"
echo "Verify with: cd $OUT && sha256sum -c ${PREFIX}.tar.gz.sha256"
