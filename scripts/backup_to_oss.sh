#!/bin/sh
set -eu

: "${DATABASE_URL:?DATABASE_URL is required}"
: "${OSS_BUCKET:?OSS_BUCKET is required}"
: "${BACKUP_ENCRYPTION_PASSWORD:?BACKUP_ENCRYPTION_PASSWORD is required}"

timestamp=$(TZ=Asia/Shanghai date +%Y%m%dT%H%M%S%z)
target="/tmp/roleplay-${timestamp}.sql.gz.enc"
pg_dump "$DATABASE_URL" | gzip | openssl enc -aes-256-cbc -pbkdf2 -salt -pass env:BACKUP_ENCRYPTION_PASSWORD -out "$target"
ossutil cp "$target" "oss://${OSS_BUCKET}/roleplay-backups/$(basename "$target")"
rm -f "$target"
