#!/bin/bash
DATE=\
BACKUP_DIR="/var/www/hkrelhr/backups"

pg_dump -U hkrelhr_user hkrelhr | gzip > \/db/hkrelhr_\.sql.gz
echo "Backup completado: \"
