#!/usr/bin/env bash
# despliegue/respaldar.sh (reto 4.11)
# Respalda la base de datos y las portadas de la Librería con la fecha en el nombre,
# y borra los respaldos de más de 7 días. En el servidor se copia a ~/respaldar.sh
# y cron lo ejecuta cada noche.
set -euo pipefail

PROYECTO=${PROYECTO:-/srv/libreria}
DESTINO=${DESTINO:-"$HOME/respaldos/libreria"}
FECHA=$(date +%F)

mkdir -p "$DESTINO"
chmod 700 "$DESTINO"  # los respaldos tienen datos de los usuarios
cd "$PROYECTO"

# -T: sin terminal de por medio, para que la salida llegue intacta al archivo.
docker compose exec -T db pg_dump -U postgres postgres > "$DESTINO/libreria-$FECHA.sql"
docker compose exec -T web tar -czf - -C /code media > "$DESTINO/media-$FECHA.tar.gz"

# Un respaldo vacío es peor que ninguno: si pg_dump no escribió nada, falla.
[ -s "$DESTINO/libreria-$FECHA.sql" ]

find "$DESTINO" -name "libreria-*.sql" -mtime +7 -delete
find "$DESTINO" -name "media-*.tar.gz" -mtime +7 -delete
echo "$(date '+%F %T') respaldo listo en $DESTINO"
