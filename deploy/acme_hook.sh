#!/usr/bin/env bash
# Хук certbot (--manual-auth-hook), запускается на сервере из deploy.sh cert.
# certbot зовёт его по разу на каждое имя сертификата и передаёт CERTBOT_DOMAIN и CERTBOT_VALIDATION.
# Хук кладёт запрос «нужна TXT-запись» в папку и ждёт, пока deploy.sh убедится, что запись видна
# на DNS-серверах домена, и создаст файл-ответ. Так человеку остаётся одно действие: добавить запись в DNS.
set -euo pipefail
D=${ACME_DIR:-/var/lib/miniweb-acme}
mkdir -p "$D"
printf '%s\n' "$CERTBOT_DOMAIN" > "$D/req.$CERTBOT_VALIDATION"
for _ in $(seq 1 720); do   # ждём до часа
  [ -e "$D/ok.$CERTBOT_VALIDATION" ] && exit 0
  sleep 5
done
echo "запись $CERTBOT_VALIDATION не появилась в DNS за час" >&2
exit 1
