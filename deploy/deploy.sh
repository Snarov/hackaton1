#!/usr/bin/env bash
# Развёртывание мини-веба на сервер одной командой. Повторный запуск безопасен: что уже сделано, пропускается.
#
#   deploy/deploy.sh              всё по порядку: check, server, code, world, cert, up, verify
#   deploy/deploy.sh check        сервер доступен по ключу, отпечаток верный, DNS смотрит на сервер
#   deploy/deploy.sh server       на сервере: Docker, rsync, certbot, пользователь miniweb, папки, firewall
#   deploy/deploy.sh code         залить код (deploy/, шлюз, лимиты, config.toml) без ключей и сертификатов
#   deploy/deploy.sh world        залить мир (rsync, можно прерывать и запускать снова)
#   deploy/deploy.sh cert         сертификат: CERT=selfsigned (свой центр) или Let's Encrypt wildcard (нужна TXT-запись в DNS)
#   deploy/deploy.sh up           .env на сервере и docker compose up -d --force-recreate
#   deploy/deploy.sh verify       проверка снаружи: редирект, 401, поиск, сайт, картинка, гость, задержка
#   deploy/deploy.sh task2        второе задание «Сметчик»: сайт с архивом и оценщик на hackathon2.<BASE>, бот — на ключи задания
#   deploy/deploy.sh task2-verify проверка второго задания снаружи
#   deploy/deploy.sh keys ...     выдать ключи на сервере: keys --count 100 | keys файл-с-именами.txt
#   deploy/deploy.sh mcp-token    токен сервера ключей (MCP на 127.0.0.1:9100 сервера; с ноутбука: ssh -L 9100:127.0.0.1:9100)
#   deploy/deploy.sh submissions  сдачи заданий: участник, репозиторий, время (MCP submitTask и телеграм-бот)
#   deploy/deploy.sh status       контейнеры, ключи, диск, последние строки журнала
#   deploy/deploy.sh logs [N]     последние N строк журнала nginx (по умолчанию 50)
#
# Настройки — в deploy/server.env (образец server.env.example). SCHEME=http — без HTTPS: шаг cert пропускается. Вход по ключу, пароль нигде не хранится.
# TELEGRAM_BOT_TOKEN в server.env — телеграм-бот участников: up переносит токен в .env сервера и запускает бота.
# Второе задание: TASK2_ETALON — эталон на этой машине (только у организаторов), TASK2_HOST — домен сайта (hackathon2.<BASE>).
# Список ключей участников живёт на сервере (deploy/keys/keys.tsv) и этим скриптом не перезаписывается.
set -euo pipefail

HERE=$(cd "$(dirname "$0")" && pwd)
ROOT=$(dirname "$HERE")
CONF=${SERVER_ENV:-$HERE/server.env}
[ -f "$CONF" ] || { echo "нет $CONF: скопируйте server.env.example в server.env и заполните" >&2; exit 1; }
set -a; . "$CONF"; set +a
: "${HOST:?в server.env нет HOST}" "${BASE:?в server.env нет BASE}" "${WORLD:?в server.env нет WORLD}"
SSH_USER=${SSH_USER:-root}
SSH_KEY=${SSH_KEY:-$HOME/.ssh/miniweb_deploy}
REMOTE=${REMOTE:-/srv/miniweb}
SCHEME=${SCHEME:-https}   # http — без HTTPS и сертификата (nginx слушает только 80)
SMOKE_UID="проверка-деплоя"   # одним словом: ssh склеивает аргументы пробелами
TASK2_HOST=${TASK2_HOST:-hackathon2.$BASE}
SSH_OPTS=(-i "$SSH_KEY" -o IdentitiesOnly=yes -o BatchMode=yes -o ServerAliveInterval=30 -o ServerAliveCountMax=20)

# DIRECT=1: идти мимо VPN. У VPN на этой машине своя таблица маршрутов для соединений без заданного адреса;
# соединение, привязанное к адресу основной сети (провайдера), идёт по основной таблице. Настройки системы не меняются.
BIND=
case ${DIRECT:-0} in
  0|"") ;;
  1) dev=$(ip -4 route show table main default | awk '{print $5; exit}')
     BIND=$(ip -4 -o addr show dev "$dev" scope global | awk '{sub(/\/.*/, "", $4); print $4; exit}')
     [ -n "$BIND" ] || { echo "DIRECT=1, но адрес основной сети не найден" >&2; exit 1; } ;;
  *) BIND=$DIRECT ;;
esac
[ -z "$BIND" ] || SSH_OPTS+=(-o "BindAddress=$BIND")

say() { printf '\n\033[1m== %s\033[0m\n' "$*"; }
die() { printf '\033[31mошибка:\033[0m %s\n' "$*" >&2; exit 1; }
ssh_() { ssh "${SSH_OPTS[@]}" "$SSH_USER@$HOST" "$@"; }

# ---------------------------------------------------------------------------------------------- check
check() {
  say "check: $SSH_USER@$HOST"
  [ -f "$SSH_KEY" ] || { ssh-keygen -q -t ed25519 -N "" -C miniweb-deploy -f "$SSH_KEY"; echo "создан ключ $SSH_KEY"; }
  [ -z "$BIND" ] || echo "идём мимо VPN: соединения привязаны к $BIND"
  if [ -n "${HOSTKEY_SHA256:-}" ]; then
    # отпечаток берём из рукопожатия, без входа; сервер вне known_hosts принимаем только после сверки
    got=$(ssh -v -o BatchMode=yes -o ConnectTimeout=10 -o IdentitiesOnly=yes -o HostKeyAlgorithms=ssh-ed25519 \
          -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null ${BIND:+-o BindAddress=$BIND} \
          -i "$SSH_KEY" "$SSH_USER@$HOST" true 2>&1 | sed -n 's/.*Server host key: ssh-ed25519 //p' | tr -d '\r' | head -1 || true)
    [ "$got" = "$HOSTKEY_SHA256" ] || die "отпечаток сервера «$got» не совпадает с HOSTKEY_SHA256 ($HOSTKEY_SHA256). Не входим."
    echo "отпечаток сервера совпал"
    SSH_OPTS+=(-o StrictHostKeyChecking=accept-new)
  fi
  if ! ssh_ true 2>/dev/null; then
    cat >&2 <<EOF
по ключу войти не удалось. Поставьте ключ на сервер один раз, вручную, в своём терминале (спросит пароль):

  ssh-copy-id ${BIND:+-o BindAddress=$BIND }-o IdentitiesOnly=yes -o PubkeyAuthentication=no -i $SSH_KEY.pub $SSH_USER@$HOST

и запустите deploy.sh снова.
EOF
    exit 1
  fi
  echo "вход по ключу работает: $(ssh_ '. /etc/os-release; echo "$PRETTY_NAME, $(nproc) vCPU, $(free -g | awk "/Mem/{print \$2}") ГБ памяти, свободно на диске $(df -h --output=avail / | tail -1)"')"
  for h in "$BASE" "проверка.$BASE"; do
    ip=$(getent hosts "$(printf '%s' "$h" | python3 -c 'import sys;print(sys.stdin.read().encode("idna").decode())')" | awk '{print $1; exit}' || true)
    [ "$ip" = "$HOST" ] && echo "DNS: $h -> $ip" || die "DNS: $h -> ${ip:-нет записи}, ждём $HOST (нужны записи A для $BASE и *.$BASE)"
  done
}

# ---------------------------------------------------------------------------------------------- server
server() {
  say "server: Docker, rsync, certbot, пользователь, папки"
  ssh_ bash -s -- "$REMOTE" <<'EOF'
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive
apt-get -o DPkg::Lock::Timeout=600 update -qq
apt-get -o DPkg::Lock::Timeout=600 install -y -qq docker.io docker-compose-v2 rsync certbot dnsutils curl openssl ca-certificates >/dev/null
systemctl enable --now docker >/dev/null 2>&1
id miniweb >/dev/null 2>&1 || useradd --system --create-home --shell /usr/sbin/nologin miniweb
install -d "$1" "$1/app" "$1/web10k"
cat > /etc/sysctl.d/90-miniweb.conf <<'CONF'
net.core.somaxconn = 4096
net.ipv4.tcp_max_syn_backlog = 8192
CONF
sysctl -q --system >/dev/null
if command -v ufw >/dev/null && ufw status | grep -q 'Status: active'; then
  ufw allow 22/tcp >/dev/null; ufw allow 80/tcp >/dev/null; ufw allow 443/tcp >/dev/null
  echo "ufw: открыты 22, 80, 443"
fi
echo "docker: $(docker --version)"
echo "compose: $(docker compose version)"
echo "miniweb: uid $(id -u miniweb), gid $(id -g miniweb)"
EOF
}

# ---------------------------------------------------------------------------------------------- code
code() {
  say "code: на сервер идёт только то, без чего он не работает -> $REMOTE/app"
  cd "$ROOT"
  local st; st=$(mktemp -d)
  mkdir -p "$st/deploy" "$st/generator" "$st/задание-2/autoresearch"
  cp deploy/docker-compose.yml deploy/nginx.conf deploy/locations.conf deploy/keys_mcp.py deploy/make_keys.py \
     deploy/submissions.py deploy/telegram_bot.py deploy/score_server.py "deploy/server-$SCHEME.conf" "$st/deploy/"
  cp generator/gateway.py generator/limits.py generator/landing.html "$st/generator/"
  cp задание-2/autoresearch/evaluate.py "$st/задание-2/autoresearch/"   # функция сопоставления оценщика второго задания
  if [ "$SCHEME" = https ]; then
    case ${CERT:-letsencrypt} in selfsigned) cp deploy/local_cert.sh "$st/deploy/" ;; *) cp deploy/acme_hook.sh "$st/deploy/" ;; esac
  fi
  # из config.toml на сервер идут только разделы сервера (замедлялки и гость): число сайтов, кейсов и прочее про мир там не нужно
  python3 - config.toml "$st/config.toml" <<'PY'
import re, sys, tomllib
KEEP = {'["сервер"]', '["гость"]', '["оценщик"]'}
out, keep = ["# Замедлялки сервера мини-веба.\n"], False
for line in open(sys.argv[1], encoding="utf-8"):
    m = re.match(r"\s*\[.*\]\s*(#.*)?$", line)
    if m:
        keep = line.split("#")[0].strip() in KEEP
    if keep:
        out.append(line)
text = "".join(out)
assert set(tomllib.loads(text)) <= {"сервер", "гость", "оценщик"} and "сервер" in tomllib.loads(text), "в урезанном config.toml должны остаться только разделы сервера"
open(sys.argv[2], "w", encoding="utf-8").write(text)
PY
  rsync -az --delete --no-owner --no-group --chmod=D755,F644 -e "ssh ${SSH_OPTS[*]}" \
    --exclude '/deploy/certs/' --exclude '/deploy/keys/' --exclude '/deploy/logs/' --exclude '/deploy/.env' \
    --exclude '/deploy/sites/' --exclude '/deploy/etalons/' --exclude '/deploy/task2-site/' \
    "$st"/ "$SSH_USER@$HOST:$REMOTE/app/"
  rm -rf "$st"
  ssh_ bash -s -- "$REMOTE" "$SCHEME" <<'EOF'
set -e
cd "$1/app/deploy"
chmod +x *.sh 2>/dev/null || true
install -d -o miniweb -g miniweb logs
install -d keys certs sites
# без HTTPS сертификаты и ключи центра на сервере не нужны
[ "$2" = http ] && find certs -mindepth 1 -delete
echo "на сервере в app: $(cd .. && find . -type f -not -path './deploy/keys/*' -not -path './deploy/logs/*' | sort | tr '\n' ' ')"
EOF
}

# ---------------------------------------------------------------------------------------------- world
world() {
  say "world: $WORLD -> $REMOTE/web10k (без служебных index.html и .miniweb из корня мира)"
  [ -s "$WORLD/.search.sqlite" ] || die "в $WORLD нет .search.sqlite: это не собранный мир (или без индекса поисковика)"
  n=$(find "$WORLD" -maxdepth 1 -name '*.example' | wc -l)
  [ "$n" -ge 100 ] || die "в $WORLD только $n папок *.example, это не мир; --delete отменён"
  rsync -az --partial --delete --delete-excluded --exclude '/index.html' --exclude '/.miniweb' --no-owner --no-group --chmod=D755,F644 --info=progress2,stats1 -e "ssh ${SSH_OPTS[*]}" \
    "$WORLD"/ "$SSH_USER@$HOST:$REMOTE/web10k/"
}

# ---------------------------------------------------------------------------------------------- cert
cert_selfsigned() {
  say "cert: самоподписанный на $BASE и *.$BASE (свой удостоверяющий центр, local_cert.sh)"
  ssh_ bash -s -- "$BASE" "$REMOTE" <<'EOF'
set -e
cd "$2/app/deploy"
f=certs/fullchain.pem
if [ -s "$f" ] && openssl x509 -in "$f" -noout -checkend 1296000 >/dev/null \
   && openssl x509 -in "$f" -noout -ext subjectAltName | grep -qF "DNS:*.$1" \
   && openssl x509 -in "$f" -noout -issuer | grep -q 'miniweb local CA'; then
  echo "сертификат на $1 и *.$1 уже есть и действует больше 15 дней"; exit 0
fi
chmod +x local_cert.sh
./local_cert.sh "$1"
EOF
  # клиентам, которые ходят в мини-веб, нужно доверять этому центру: curl --cacert, Python SSL_CERT_FILE
  mkdir -p "$HERE/certs"
  scp -q "${SSH_OPTS[@]}" "$SSH_USER@$HOST:$REMOTE/app/deploy/certs/ca.pem" "$HERE/certs/$BASE-ca.pem"
  echo "центр сертификации для клиентов: deploy/certs/$BASE-ca.pem"
}

cert() {
  [ "$SCHEME" = http ] && { say "cert: не нужен, SCHEME=http (без HTTPS)"; return; }
  [ "${CERT:-letsencrypt}" = selfsigned ] && { cert_selfsigned; return; }
  say "cert: *.$BASE"
  if ssh_ bash -s -- "$BASE" "$REMOTE" <<'EOF'
f=$2/app/deploy/certs/fullchain.pem
[ -s "$f" ] && openssl x509 -in "$f" -noout -checkend 1296000 >/dev/null \
  && openssl x509 -in "$f" -noout -ext subjectAltName | grep -qF "DNS:*.$1" \
  && ! openssl x509 -in "$f" -noout -issuer | grep -q 'miniweb local CA'
EOF
  then echo "сертификат на $BASE и *.$BASE уже есть и действует больше 15 дней"; return; fi

  ssh_ bash -s -- "$BASE" "$REMOTE" <<'EOF'
set -e
rm -rf /var/lib/miniweb-acme; mkdir -p /var/lib/miniweb-acme
chmod +x "$2/app/deploy/acme_hook.sh"
nohup certbot certonly --manual --preferred-challenges dns --manual-auth-hook "$2/app/deploy/acme_hook.sh" \
  --cert-name miniweb -d "$1" -d "*.$1" --agree-tos --register-unsafely-without-email --non-interactive \
  >/var/lib/miniweb-acme/certbot.log 2>&1 </dev/null &
EOF
  local shown=" " out line v seen t0=$SECONDS
  while [ $((SECONDS - t0)) -lt 3600 ]; do
    out=$(ssh_ bash -s -- "$BASE" <<'EOF'
D=/var/lib/miniweb-acme
z=$1; ns=
while [ -z "$ns" ] && [[ $z == *.* ]]; do ns=$(dig +short NS "$z" | head -1); z=${z#*.}; done
for r in "$D"/req.*; do
  [ -e "$r" ] || continue
  v=${r##*/req.}
  [ -e "$D/ok.$v" ] && continue
  seen=no
  dig +short TXT "_acme-challenge.$1" "@${ns%.}" | tr -d '"' | grep -qx "$v" && seen=yes
  echo "TXT $v $seen"
done
if pgrep -f 'certbot certonly' >/dev/null; then echo RUNNING; else echo DONE; fi
EOF
    )
    while read -r line; do
      case $line in
        "TXT "*)
          v=$(echo "$line" | awk '{print $2}'); seen=$(echo "$line" | awk '{print $3}')
          if [ "$seen" = yes ]; then
            ssh_ "touch /var/lib/miniweb-acme/ok.$v"; echo "запись $v видна на DNS-серверах домена, продолжаем"
          elif [[ $shown != *" $v "* ]]; then
            shown="$shown$v "
            cat <<EOF

Добавьте в DNS домена TXT-запись (ждём её, до часа):
    имя:       _acme-challenge.$BASE
    значение:  $v
Для $BASE и *.$BASE нужны две записи с одним и тем же именем: когда добавите вторую, первую не удаляйте.
EOF
          fi ;;
        DONE)
          if ssh_ "test -s /etc/letsencrypt/live/miniweb/fullchain.pem"; then
            ssh_ bash -s -- "$REMOTE" <<'EOF'
set -e
L=/etc/letsencrypt/live/miniweb
install -d "$1/app/deploy/certs"
install -m 644 "$L/fullchain.pem" "$1/app/deploy/certs/fullchain.pem"
install -m 600 "$L/privkey.pem" "$1/app/deploy/certs/privkey.pem"
EOF
            echo "сертификат получен и лежит в $REMOTE/app/deploy/certs"
            ssh_ "openssl x509 -in /etc/letsencrypt/live/miniweb/fullchain.pem -noout -subject -enddate -ext subjectAltName | sed 's/^/    /'"
            return
          fi
          ssh_ "tail -30 /var/lib/miniweb-acme/certbot.log" >&2
          die "certbot закончил без сертификата" ;;
      esac
    done <<< "$out"
    sleep 6
  done
  die "ждали TXT-запись больше часа; certbot остановлен, запустите cert снова"
}

# ---------------------------------------------------------------------------------------------- up
up() {
  say "up: docker compose up"
  # токен бота идёт через stdin, а не аргументом: аргументы видны в списке процессов сервера
  if [ -n "${TELEGRAM_BOT_TOKEN:-}" ]; then
    printf '%s\n' "$TELEGRAM_BOT_TOKEN" | ssh_ "umask 077; cat > $REMOTE/app/deploy/.bot-token"
  fi
  ssh_ bash -s -- "$REMOTE" "$BASE" "$SCHEME" "$TASK2_HOST" <<'EOF'
set -euo pipefail
umask 077
cd "$1/app/deploy"
[ -s "$1/web10k/.search.sqlite" ] || { echo "нет индекса поисковика $1/web10k/.search.sqlite: запустите world" >&2; exit 1; }
if [ "$3" = https ]; then
  [ -s certs/fullchain.pem ] && [ -s certs/privkey.pem ] || { echo "нет сертификата в $1/app/deploy/certs: запустите cert" >&2; exit 1; }
  server=./server-https.conf
else
  server=./server-http.conf
fi
touch keys/keys.tsv keys/keys-vok.tsv keys/submissions-vok.tsv
chown -R miniweb:miniweb keys   # сервер ключей (MCP) и бот пишут в keys/ от имени miniweb; шлюз и оценщик только читают
tok=$(grep '^KEYS_MCP_TOKEN=.' .env 2>/dev/null || true)
[ -n "$tok" ] || tok="KEYS_MCP_TOKEN=$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')"
if [ -s .bot-token ]; then bot="TELEGRAM_BOT_TOKEN=$(head -1 .bot-token)"; rm -f .bot-token
else bot=$(grep '^TELEGRAM_BOT_TOKEN=.' .env 2>/dev/null || true); fi
printf 'WORLD=%s/web10k\nBASE=%s\nSCHEME=%s\nNGINX_SERVER=%s\nUID=%s\nGID=%s\nTASK2_HOST=%s\nSCORE_ETALONS=./etalons\n%s\n%s\n' \
  "$1" "$2" "$3" "$server" "$(id -u miniweb)" "$(id -g miniweb)" "$4" "$tok" "$bot" > .env
chmod 600 .env   # токены сервера ключей и бота; umask не меняет права уже существующего файла
profiles=(--profile mcp)
[ -s etalons/vok.json ] && profiles+=(--profile score)   # второе задание выложено (deploy.sh task2)
[ -n "$bot" ] && profiles+=(--profile bot) || docker compose --profile bot rm -sf telegram-bot >/dev/null 2>&1 || true
docker compose "${profiles[@]}" up -d --force-recreate 2>&1 | tail -8
for _ in $(seq 1 30); do
  n=$(docker compose logs gateway 2>/dev/null | grep -c 'шлюз мини-веба' || true)
  [ "$n" -ge 8 ] && break
  sleep 1
done
echo "процессов шлюза поднялось: $n из 8; сервер ключей (MCP): $(docker compose --profile mcp ps --status running --services | grep -c keys-mcp) из 1"
if [ -n "$bot" ]; then
  for _ in $(seq 1 20); do docker compose --profile bot logs telegram-bot 2>/dev/null | grep -q 'запущен' && break; sleep 1; done
  echo "телеграм-бот: $(docker compose --profile bot logs telegram-bot 2>&1 | grep -o 'бот @[^ ]* запущен' | tail -1 || echo 'не запустился')"
else echo "телеграм-бот: нет TELEGRAM_BOT_TOKEN, не запущен"; fi
[ "$n" -ge 8 ] || { docker compose logs --tail 30 gateway >&2; exit 1; }
EOF
}

# ---------------------------------------------------------------------------------------------- verify
smoke_key() {
  ssh_ bash -s -- "$REMOTE" "$SMOKE_UID" <<'EOF'
cd "$1/app/deploy"
k=$(awk -F'\t' -v u="$2" '$2==u{print $1; exit}' keys/keys.tsv)
if [ -z "$k" ]; then
  printf '%s\n' "$2" > /tmp/smoke-name.txt
  python3 make_keys.py /tmp/smoke-name.txt >/dev/null 2>&1
  rm -f /tmp/smoke-name.txt
  k=$(awk -F'\t' -v u="$2" '$2==u{print $1; exit}' keys/keys.tsv)
fi
echo "$k"
EOF
}

verify() {
  say "verify: $SCHEME://$BASE/"
  local key code body site url img fails=0
  ok() { printf '  \033[32mok\033[0m   %s\n' "$*"; }
  bad() { printf '  \033[31mFAIL\033[0m %s\n' "$*"; fails=$((fails + 1)); }
  expect() { # описание, ожидаемый код, фактический
    if [ "$2" = "$3" ]; then ok "$1: $3"; else bad "$1: ждали $2, получили $3"; fi
  }
  local ca=
  [ "$SCHEME" = https ] && [ "${CERT:-letsencrypt}" = selfsigned ] && ca=$HERE/certs/$BASE-ca.pem
  curl_() { curl -s --max-time 40 ${BIND:+--interface "$BIND"} ${ca:+--cacert "$ca"} "$@"; }
  key=$(smoke_key)
  [ "$SCHEME" = https ] && expect "http -> https (редирект)" 308 "$(curl_ -o /dev/null -w '%{http_code}' "http://$BASE/")"
  body=$(curl_ -H 'Accept: text/html' "$SCHEME://$BASE/")
  grep -q 'Перейти в мир' <<< "$body" && ok "главная страница без ключа" || bad "на корне без ключа нет главной страницы"
  expect "без ключа" 401 "$(curl_ -o /dev/null -w '%{http_code}' "$SCHEME://$BASE/search")"
  expect "чужой ключ" 401 "$(curl_ -o /dev/null -w '%{http_code}' -H 'Authorization: Bearer 00000000zzzzzzzz' "$SCHEME://$BASE/")"
  expect "каталог" 200 "$(curl_ -o /tmp/mw-catalog.html -w '%{http_code}' -H "Authorization: Bearer $key" "$SCHEME://$BASE/?q=")"
  grep -q 'Все сайты' /tmp/mw-catalog.html && ok "в каталоге есть «Все сайты»" || bad "каталог без «Все сайты»"
  body=$(curl_ -G --data-urlencode 'q=БагоКорп' -H "Authorization: Bearer $key" "$SCHEME://$BASE/")
  grep -q 'Найдено: [1-9]' <<< "$body" && ok "поиск «БагоКорп»: $(grep -o 'Найдено: [0-9]*' <<< "$body" | head -1)" || bad "поиск «БагоКорп» ничего не нашёл"
  local q2 b2
  for q2 in отель рыболка; do   # по близости: в мире «отели» и «Hotel», «рыбалка» — опечатка
    b2=$(curl_ -G --data-urlencode "q=$q2" -H "Authorization: Bearer $key" "$SCHEME://$BASE/")
    grep -q 'Найдено: [1-9]' <<< "$b2" && ok "поиск «$q2» (по близости): $(grep -o 'Найдено: [0-9]*' <<< "$b2" | head -1)" \
      || bad "поиск «$q2» ничего не нашёл: поиск по близости не работает"
  done
  url=$(grep -o "$SCHEME://[a-z0-9-]*\.$BASE/[^\"' <]*" <<< "$body" | head -1)
  if [ -n "$url" ]; then
    expect "страница сайта $url" 200 "$(curl_ -o /tmp/mw-page.html -w '%{http_code}' -H "Authorization: Bearer $key" "$url")"
    site=$(sed -E 's#(https?://[^/]+)/.*#\1#' <<< "$url")
    img=$(grep -o 'src="[^"]*\.\(jpg\|png\)"' /tmp/mw-page.html | head -1 | sed 's/^src="//; s/"$//' || true)
    if [ -z "$img" ]; then   # на первой странице картинок нет: ищем на других страницах выдачи
      local u
      for u in $(grep -o "$SCHEME://[a-z0-9-]*\.$BASE/[^\"' <]*" <<< "$body" | awk '!s[$0]++' | sed -n '2,12p'); do
        curl_ -o /tmp/mw-page2.html -H "Authorization: Bearer $key" "$u"
        img=$(grep -o 'src="[^"]*\.\(jpg\|png\)"' /tmp/mw-page2.html | head -1 | sed 's/^src="//; s/"$//' || true)
        [ -z "$img" ] || { site=$(sed -E 's#(https?://[^/]+)/.*#\1#' <<< "$u"); break; }
      done
    fi
    if [ -n "$img" ]; then
      case $img in /*) img=$site$img ;; esac
      expect "картинка $img" 200 "$(curl_ -o /dev/null -w '%{http_code}' -H "Authorization: Bearer $key" "$img")"
    else echo "  --   в первых 12 страницах выдачи нет картинок, картинку не проверяли"; fi
  else bad "в выдаче нет ссылки на сайт"; fi
  # гостевой доступ из браузера: страница-проверка, гостевой ключ в cookie, 1 страница в секунду
  body=$(curl_ -H 'Accept: text/html' "$SCHEME://$BASE/search")
  grep -q 'Проверяем браузер' <<< "$body" && ok "браузеру без ключа — страница-проверка" || bad "браузеру без ключа нет страницы-проверки"
  expect "гостевой ключ без заголовков браузера" 403 "$(curl_ -o /dev/null -w '%{http_code}' -X POST "$SCHEME://$BASE/.mw-guest")"
  local guest
  # как браузер: Origin есть всегда, Sec-Fetch-* — только по HTTPS
  local sf=(); [ "$SCHEME" = https ] && sf=(-H 'Sec-Fetch-Site: same-origin' -H 'Sec-Fetch-Mode: cors')
  guest=$(curl_ -D - -o /dev/null -X POST "${sf[@]}" -H "Origin: $SCHEME://$BASE" "$SCHEME://$BASE/.mw-guest" \
    | grep -io 'mwkey=[^;]*' | cut -d= -f2)
  if [ -n "$guest" ]; then
    ok "гостевой ключ выдан браузеру"
    sleep 1
    local gc; gc=$(curl_ -o /dev/null -w '%{http_code}' -b "mwkey=$guest" "$SCHEME://$BASE/?q=")
    [ "$gc" = 503 ] && { sleep 1; gc=$(curl_ -o /dev/null -w '%{http_code}' -b "mwkey=$guest" "$SCHEME://$BASE/?q="); }  # задуманный сбой
    expect "гость: страница" 200 "$gc"
    # три страницы разом: гостям с адреса — 1 страница в секунду на всех, значит, пройдёт ровно одна. Разом, а не
    # подряд: если первый ответ из задуманно медленных (1–3 с), лимит успеет восстановиться к второму запросу
    sleep 1
    local three; three=$(for _ in 1 2 3; do curl_ -o /dev/null -w '%{http_code}\n' -b "mwkey=$guest" "$SCHEME://$BASE/?q=" & done; wait)
    expect "гость: три страницы разом — прошла одна" 1 "$(grep -cv '^429$' <<< "$three")"
  else bad "гостевой ключ браузеру не выдан"; fi
  expect "нет такого сайта" 404 "$(curl_ -o /dev/null -w '%{http_code}' -H "Authorization: Bearer $key" "$SCHEME://net-takogo-sajta.$BASE/")"
  local t; t=$(for _ in $(seq 1 15); do curl_ -o /dev/null -w '%{time_total}\n' -H "Authorization: Bearer $key" "$url"; done | sort -n | awk '{a[NR]=$1} END{printf "p50 %.0f мс, макс %.0f мс", a[int((NR+1)/2)]*1000, a[NR]*1000}')
  echo "  --   15 запросов подряд к странице: $t (задумано 30–150 мс плюс сеть; 3% медленных)"
  rm -f /tmp/mw-catalog.html /tmp/mw-page.html /tmp/mw-page2.html
  # сервер ключей слушает только 127.0.0.1:9100 на самом сервере, поэтому проверяем изнутри
  local mcp
  mcp=$(ssh_ bash -s -- "$REMOTE" <<'EOF'
cd "$1/app/deploy"
t=$(grep '^KEYS_MCP_TOKEN=' .env | cut -d= -f2-)
body='{"jsonrpc":"2.0","id":1,"method":"tools/list"}'
H=(-H 'Content-Type: application/json' -H 'Accept: application/json, text/event-stream')
curl -s -o /dev/null -w '%{http_code}\n' -X POST http://127.0.0.1:9100/mcp "${H[@]}" -d "$body"
tools=$(curl -s -X POST http://127.0.0.1:9100/mcp "${H[@]}" -H "Authorization: Bearer $t" -d "$body")
echo "$(grep -o createKeyIfNotExist <<< "$tools" | head -1) $(grep -o submitTask <<< "$tools" | head -1)"
# сдать без ключа нельзя: имя, которому ключ не выдавался, файл сдач не меняется
body='{"jsonrpc":"2.0","id":2,"method":"tools/call","params":{"name":"submitTask","arguments":{"uid":"проверка-деплоя-без-ключа","repo":"https://github.com/example/check"}}}'
curl -s -X POST http://127.0.0.1:9100/mcp "${H[@]}" -H "Authorization: Bearer $t" -d "$body" | grep -o '"isError": *true' | tr -d ' ' | head -1
if grep -q '^TELEGRAM_BOT_TOKEN=.' .env; then
  docker compose --profile bot logs telegram-bot 2>&1 | grep -o 'бот @[^ ]* запущен' | tail -1
  docker compose --profile bot ps --status running --services | grep -c telegram-bot
else echo "нет токена"; echo "-"; fi
# ключ, выданный сервером ключей (MCP), — дальше с ним идём в мир снаружи. Ключи не отзываем (решение пользователя):
# после первого запуска приходит тот же ключ; подхват нового ключа на лету проверяет сценарий в спецификации
body='{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"createKeyIfNotExist","arguments":{"uid":"проверка-mcp-ключа"}}}'
curl -s -X POST http://127.0.0.1:9100/mcp "${H[@]}" -H "Authorization: Bearer $t" -d "$body" \
  | python3 -c 'import json,sys; print(json.load(sys.stdin)["result"]["structuredContent"]["key"])' 2>/dev/null || echo
# ключ, выданный ботом: та же функция бота, в его контейнере и с его правами (stdin не отдаём: съест скрипт).
# С 20.12 бот выдаёт ключи второго задания (keys-vok.tsv): в мир они не пускают, их проверяет task2-verify
if grep -q '^TELEGRAM_BOT_TOKEN=.' .env; then
  docker compose --profile bot exec -T telegram-bot python -c 'import re, sys; sys.path.insert(0, "deploy"); import telegram_bot as b; from pathlib import Path; print(re.search(r"<code>(\w+)</code>", b.give_key("tg:проверка-бота", Path("/keys/keys-vok.tsv"), "")).group(1))' </dev/null 2>/dev/null || echo
else echo "-"; fi
EOF
)
  expect "сервер ключей (MCP) без токена" 401 "$(sed -n 1p <<< "$mcp")"
  expect "сервер ключей (MCP): инструменты" "createKeyIfNotExist submitTask" "$(sed -n 2p <<< "$mcp")"
  expect "сервер ключей (MCP): без ключа задание не сдать" '"isError":true' "$(sed -n 3p <<< "$mcp")"
  if [ "$(sed -n 4p <<< "$mcp")" = "нет токена" ]; then echo "  --   телеграм-бот не проверяли: нет TELEGRAM_BOT_TOKEN"
  else
    expect "телеграм-бот: контейнер работает" 1 "$(sed -n 5p <<< "$mcp")"
    grep -q '^бот @' <<< "$(sed -n 4p <<< "$mcp")" && ok "телеграм-бот: $(sed -n 4p <<< "$mcp")" || bad "телеграм-бот не подключился к Telegram"
  fi
  # связка: ключ из MCP и из бота пускает в мир снаружи (новый ключ шлюз подхватывает за 5 секунд)
  admits() { # ключ → «200 200», если сайт и картинка открылись за 15 с
    local k=$1 a b t0=$SECONDS
    while [ $((SECONDS - t0)) -lt 15 ]; do
      a=$(curl_ -o /dev/null -w '%{http_code}' -H "Authorization: Bearer $k" "$url")
      b=$([ -n "$img" ] && curl_ -o /dev/null -w '%{http_code}' -H "Authorization: Bearer $k" "$img" || echo 200)
      [ "$a $b" = "200 200" ] && break
      sleep 1
    done
    echo "$a $b"
  }
  local mk bk
  mk=$(sed -n 6p <<< "$mcp"); bk=$(sed -n 7p <<< "$mcp")
  if [ -n "$mk" ]; then expect "ключ из сервера ключей (MCP) пускает в мир: сайт, картинка" "200 200" "$(admits "$mk")"
  else bad "сервер ключей (MCP) не выдал ключ"; fi
  case $bk in
    -) echo "  --   ключ из бота не проверяли: нет TELEGRAM_BOT_TOKEN" ;;
    "") bad "бот не выдал ключ" ;;
    *) expect "ключ из бота (второе задание) в мир не пускает" 401 "$(curl_ -o /dev/null -w '%{http_code}' -H "Authorization: Bearer $bk" "$url")" ;;
  esac
  [ "$fails" -eq 0 ] && say "всё в порядке: $SCHEME://$BASE/" || die "проверок не прошло: $fails"
}

# ---------------------------------------------------------------------------------------------- task2
# Второе задание «Сметчик»: сайт с архивом и калибровочный оценщик (score_server.py) на TASK2_HOST, бот — на ключи задания.
# Только дописывает своё, ничего не удаляет (без rsync --delete): шлюз, контейнер nginx и вторые миры не трогаются,
# nginx перечитывает блок из sites/ по reload. Пересоздаются только контейнеры оценщика и бота.
task2() {
  say "task2: сайт второго задания $SCHEME://$TASK2_HOST/ и оценщик"
  cd "$ROOT"
  : "${TASK2_ETALON:?в server.env нет TASK2_ETALON — эталона второго задания на этой машине}"
  [ -s "$TASK2_ETALON" ] || die "нет эталона $TASK2_ETALON"
  [ -s deploy/task2-site/index.html ] && [ -s deploy/task2-site/zadanie-2-smetchik.zip ] \
    || die "сайт не собран: задание-2/сметчик/build.sh"
  local st; st=$(mktemp -d)
  mkdir -p "$st/deploy/task2-site" "$st/deploy/sites" "$st/deploy/etalons" "$st/задание-2/autoresearch"
  cp deploy/docker-compose.yml deploy/nginx.conf deploy/score_server.py deploy/telegram_bot.py deploy/make_keys.py \
     deploy/submissions.py "$st/deploy/"
  cp deploy/task2-site/index.html deploy/task2-site/zadanie-2-smetchik.zip "$st/deploy/task2-site/"
  cp задание-2/autoresearch/evaluate.py "$st/задание-2/autoresearch/"
  sed "s/__HOST__/$TASK2_HOST/g" deploy/task2-site.conf > "$st/deploy/sites/$TASK2_HOST.conf"
  # эталон: номер задания для участников — vok, меняется только название
  python3 - "$TASK2_ETALON" "$st/deploy/etalons/vok.json" <<'PY'
import json, sys
et = json.load(open(sys.argv[1], encoding="utf-8"))
et["title"] = "Задание 2. Сметчик: ВОК на автодороге"
assert et["materials"] and et["works"], "эталон без строк"
json.dump(et, open(sys.argv[2], "w", encoding="utf-8"), ensure_ascii=False, indent=1)
PY
  # из config.toml — раздел оценщика: на сервере он дописывается к разделам сервера и гостя
  python3 - config.toml "$st/оценщик.toml" <<'PY'
import re, sys, tomllib
out, keep = [], False
for line in open(sys.argv[1], encoding="utf-8"):
    if re.match(r"\s*\[.*\]\s*(#.*)?$", line):
        keep = line.split("#")[0].strip() == '["оценщик"]'
    if keep:
        out.append(line)
text = "".join(out)
assert tomllib.loads(text)["оценщик"]["оценок в минуту"] >= 0, "«оценок в минуту»: число, 0 — без лимита"
open(sys.argv[2], "w", encoding="utf-8").write(text)
PY
  tar -C "$st" -cf - . | ssh_ "rm -rf /tmp/task2 && mkdir -p /tmp/task2 && tar -C /tmp/task2 -mxf -"
  rm -rf "$st"
  ssh_ bash -s -- "$REMOTE" "$TASK2_HOST" <<'REMOTE'
set -euo pipefail
S=/tmp/task2; A=$1/app; D=$A/deploy
install -d "$A/задание-2/autoresearch" "$D/sites" "$D/task2-site" "$D/keys"
install -d -m 700 "$D/etalons"
install -m 644 "$S"/deploy/*.py "$S"/deploy/docker-compose.yml "$S"/deploy/nginx.conf "$D/"
install -m 644 "$S"/deploy/task2-site/* "$D/task2-site/"
install -m 644 "$S/задание-2/autoresearch/evaluate.py" "$A/задание-2/autoresearch/"
install -m 600 "$S/deploy/etalons/vok.json" "$D/etalons/vok.json"
# раздел оценщика в config.toml сервера: прежний (если был) заменяется
python3 - "$A/config.toml" "$S/оценщик.toml" <<'PY'
import re, sys, tomllib
cfg, add = sys.argv[1], open(sys.argv[2], encoding="utf-8").read()
out, skip = [], False
for line in open(cfg, encoding="utf-8"):
    if re.match(r"\s*\[.*\]\s*(#.*)?$", line):
        skip = line.split("#")[0].strip() == '["оценщик"]'
    if not skip:
        out.append(line)
text = "".join(out).rstrip("\n") + "\n\n" + add
assert {"сервер", "оценщик"} <= set(tomllib.loads(text))
open(cfg, "w", encoding="utf-8").write(text)
PY
cd "$D"
touch keys/keys-vok.tsv keys/submissions-vok.tsv
chown -R miniweb:miniweb keys
# ключи задания: организатор (без лимита) и проверка деплоя; ключи мини-веба (keys.tsv) не трогаются
runuser -u miniweb -- python3 -c 'import sys; sys.path.insert(0, "."); from pathlib import Path; from make_keys import issue; issue(["организатор", "проверка-деплоя"], Path("keys/keys-vok.tsv"))'
# .env: домен сайта и папка эталонов (up пишет их так же)
grep -v '^TASK2_HOST=\|^SCORE_ETALONS=' .env > .env.new || true
printf 'TASK2_HOST=%s\nSCORE_ETALONS=./etalons\n' "$2" >> .env.new
chmod 600 .env.new && mv .env.new .env
# блок nginx: проверка конфигурации до reload, при ошибке блок убирается
install -m 644 "$S/deploy/sites/$2.conf" "sites/$2.conf"
if ! docker compose exec -T nginx nginx -t </dev/null 2>&1 | tail -2; then
  rm -f "sites/$2.conf"; echo "nginx -t не прошёл, блок $2 убран" >&2; exit 1
fi
docker compose exec -T nginx nginx -s reload </dev/null
# stdin у docker compose — /dev/null: иначе он съест остаток этого скрипта (ssh bash -s читает его со stdin)
# только оценщик и бот: шлюз и nginx не пересоздаются (лимиты и блокировки участников мини-веба остаются)
# --force-recreate: config.toml оценщик читает только при запуске, а смонтированный файл up сам не замечает
docker compose --profile score up -d --no-deps --force-recreate score </dev/null 2>&1 | tail -3
if grep -q '^TELEGRAM_BOT_TOKEN=.' .env; then
  docker compose --profile bot up -d --no-deps --force-recreate telegram-bot </dev/null 2>&1 | tail -3
fi
for _ in $(seq 1 90); do docker compose --profile score logs score 2>/dev/null | grep -q 'оценщик второго задания' && break; sleep 1; done
echo "оценщик: $(docker compose --profile score logs score 2>&1 | grep -o 'оценщик второго задания.*' | tail -1 || echo 'не запустился')"
if grep -q '^TELEGRAM_BOT_TOKEN=.' .env; then
  for _ in $(seq 1 20); do docker compose --profile bot logs --since 2m telegram-bot 2>/dev/null | grep -q 'запущен' && break; sleep 1; done
  echo "телеграм-бот: $(docker compose --profile bot logs --since 2m telegram-bot 2>&1 | grep -o 'бот @.* запущен.*' | tail -1 || echo 'не запустился')"
fi
rm -rf "$S"
REMOTE
}

task2_verify() {
  say "task2-verify: $SCHEME://$TASK2_HOST/"
  local fails=0 B="$SCHEME://$TASK2_HOST" key bk body
  ok() { printf '  \033[32mok\033[0m   %s\n' "$*"; }
  bad() { printf '  \033[31mFAIL\033[0m %s\n' "$*"; fails=$((fails + 1)); }
  expect() { if [ "$2" = "$3" ]; then ok "$1: $3"; else bad "$1: ждали $2, получили $3"; fi; }
  curl_() { curl -s --max-time 60 ${BIND:+--interface "$BIND"} "$@"; }
  body=$(curl_ "$B/")
  grep -q 'Пора считать кабель' <<< "$body" && ok "страница задания" || bad "на $B/ нет страницы задания"
  expect "архив задания" 200 "$(curl_ -o /tmp/task2-check.zip -w '%{http_code}' "$B/zadanie-2-smetchik.zip")"
  if python3 -m zipfile -l /tmp/task2-check.zip 2>/dev/null | grep -q 'ВОК_рабочая_документация.pdf'; then ok "в архиве есть документ ($(du -h /tmp/task2-check.zip | cut -f1))"
  else bad "в архиве нет документа"; fi
  rm -f /tmp/task2-check.zip
  local tr; tr="$(curl_ -o /dev/null -w '%{http_code}' --path-as-is "$B/../etalons/vok.json") $(curl_ -o /dev/null -w '%{http_code}' "$B/%2e%2e/etalons/vok.json")"
  # «..» отбивает nginx (400) или оценщик (404): главное — не 200
  [[ $tr =~ ^(400|404)\ (400|404)$ ]] && ok "файлы вне сайта не отдаются: $tr" || bad "файлы вне сайта: ждали 400/404, получили $tr"
  expect "API без ключа" 401 "$(curl_ -o /dev/null -w '%{http_code}' "$B/api/tasks")"
  key=$(ssh_ "awk -F'\t' '\$2==\"$SMOKE_UID\"{print \$1; exit}' $REMOTE/app/deploy/keys/keys-vok.tsv")
  [ -n "$key" ] || bad "нет ключа задания «$SMOKE_UID»"
  expect "API с ключом задания: список заданий" 200 "$(curl_ -o /dev/null -w '%{http_code}' -H "Authorization: Bearer $key" "$B/api/tasks")"
  expect "неверный запрос — 400 (попытку не тратит)" 400 "$(curl_ -o /dev/null -w '%{http_code}' -H "Authorization: Bearer $key" --data 'x' "$B/api/score")"
  local c1 c2
  c1=$(curl_ -o /dev/null -w '%{http_code}' -H "Authorization: Bearer $key" --data '{"task":"vok","answer":{"materials":[],"works":[]}}' "$B/api/score")
  c2=$(curl_ -o /dev/null -w '%{http_code}' -H "Authorization: Bearer $key" --data '{"task":"vok","answer":{"materials":[],"works":[]}}' "$B/api/score")
  local per_min; per_min=$(python3 -c 'import sys, tomllib; print(tomllib.load(open(sys.argv[1], "rb"))["оценщик"]["оценок в минуту"])' config.toml)
  if [ "$per_min" = 0 ]; then   # лимит снят: обе оценки подряд проходят
    expect "оценка" 200 "$c1"
    expect "вторая оценка подряд — без лимита" 200 "$c2"
  else  # первая проходит (или уже потрачена прошлой проверкой недавно), вторая подряд — всегда 429
    case $c1 in 200|429) ok "оценка: $c1" ;; *) bad "оценка: ждали 200 или 429, получили $c1" ;; esac
    expect "вторая оценка подряд — лимит" 429 "$c2"
  fi
  expect "ключ мини-веба в оценщик не пускает" 401 "$(curl_ -o /dev/null -w '%{http_code}' -H "Authorization: Bearer $(smoke_key)" "$B/api/tasks")"
  bk=$(ssh_ bash -s -- "$REMOTE" <<'REMOTE'
cd "$1/app/deploy"
if grep -q '^TELEGRAM_BOT_TOKEN=.' .env; then
  docker compose --profile bot exec -T telegram-bot python -c 'import re, sys; sys.path.insert(0, "deploy"); import telegram_bot as b; from pathlib import Path; print(re.search(r"<code>(\w+)</code>", b.give_key("tg:проверка-бота", Path("/keys/keys-vok.tsv"), "")).group(1))' </dev/null 2>/dev/null || echo
else echo "-"; fi
REMOTE
)
  case $bk in
    -) echo "  --   ключ из бота не проверяли: нет TELEGRAM_BOT_TOKEN" ;;
    "") bad "бот не выдал ключ задания" ;;
    *) local t0=$SECONDS c=
       while [ $((SECONDS - t0)) -lt 15 ]; do   # оценщик перечитывает ключи раз в 5 секунд
         c=$(curl_ -o /dev/null -w '%{http_code}' -H "Authorization: Bearer $bk" "$B/api/tasks"); [ "$c" = 200 ] && break; sleep 1
       done
       expect "ключ из бота пускает в оценщик" 200 "$c" ;;
  esac
  [ "$fails" -eq 0 ] && say "второе задание в порядке: $B/" || die "проверок не прошло: $fails"
}

# ---------------------------------------------------------------------------------------------- прочее
keys() {
  [ $# -ge 1 ] || die "keys --count N  или  keys файл-с-именами.txt"
  if [ "$1" != "--count" ] && [ -f "$1" ]; then
    ssh_ "cd $REMOTE/app/deploy && python3 make_keys.py /dev/stdin" < "$1"
  else
    ssh_ "cd $REMOTE/app/deploy && python3 make_keys.py $(printf '%q ' "$@")"
  fi
}

status() {
  ssh_ bash -s -- "$REMOTE" <<'EOF'
cd "$1/app/deploy"
docker compose ps
echo; echo "ключей выдано: $(grep -c . keys/keys.tsv)"
echo "заданий сдано: $(awk '!/^#/ && NF' keys/submissions.tsv 2>/dev/null | wc -l)"
echo "журналов участников: $(ls logs 2>/dev/null | wc -l)"
echo; df -h / | tail -1; free -h | sed -n 2p; uptime
echo; docker compose exec -T nginx tail -n 5 /var/log/miniweb/access.log 2>/dev/null
EOF
}

mcp_token() { ssh_ "grep '^KEYS_MCP_TOKEN=' $REMOTE/app/deploy/.env | cut -d= -f2-"; }

submissions() { ssh_ "cd $REMOTE/app/deploy && echo \"первое задание:\" && python3 submissions.py keys/submissions.tsv && echo && echo \"второе задание (Сметчик):\" && python3 submissions.py keys/submissions-vok.tsv"; }

logs() { ssh_ "cd $REMOTE/app/deploy && docker compose exec -T nginx tail -n ${1:-50} /var/log/miniweb/access.log"; }

step=${1:-all}; [ $# -gt 0 ] && shift
case $step in
  all)    check; server; code; world; cert; up; verify ;;
  check|server|code|world|cert|up|verify|status|task2) "$step" ;;
  task2-verify) task2_verify ;;
  keys|logs) "$step" "$@" ;;
  mcp-token) mcp_token ;;
  submissions) submissions ;;
  *) sed -n '2,28p' "$0" | sed 's/^# \{0,1\}//'; exit 1 ;;
esac
