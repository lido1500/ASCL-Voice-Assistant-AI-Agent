#!/usr/bin/env bash
# Build SQLite >= 3.35 for ChromaDB on Ubuntu 20.04 (ships 3.31).
set -euo pipefail

SQLITE_VERSION="${SQLITE_VERSION:-3450200}"   # 3.45.2
PREFIX="${PREFIX:-/opt/sqlite}"

echo ">> Building SQLite $SQLITE_VERSION -> $PREFIX"

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
cd "$TMP"

wget "https://www.sqlite.org/2024/sqlite-autoconf-${SQLITE_VERSION}.tar.gz"
tar xzf "sqlite-autoconf-${SQLITE_VERSION}.tar.gz"
cd "sqlite-autoconf-${SQLITE_VERSION}"

./configure --prefix="$PREFIX" --enable-shared --enable-fts5 --enable-json1
make -j"$(nproc)"
sudo make install

echo ">> SQLite installed to $PREFIX"
echo ">> Add to shell profile or .env:"
echo ">>   export LD_LIBRARY_PATH=$PREFIX/lib:\$LD_LIBRARY_PATH"
