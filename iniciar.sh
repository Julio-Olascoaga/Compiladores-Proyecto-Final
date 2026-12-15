#!/usr/bin/env sh
# Inicia Prisma en macOS o Linux
cd "$(dirname "$0")"
exec python3 prisma.py "$@"
