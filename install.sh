#!/usr/bin/env bash
# =============================================================================
#  Kylt — установщик (Ubuntu 20.04+ / Debian 11+), запускать от root:
#      sudo bash install.sh
#  Ставит зависимости, спрашивает токен бота / Telegram ID админа / домен,
#  ключи Platega и данные панели Remnawave,
#  выпускает SSL-сертификат (Let's Encrypt) и настраивает автозапуск
#  бота и сайта через systemd (работают после перезагрузки сервера).
#
#  Можно без вопросов:
#      BOT_TOKEN=... ADMIN_ID=... DOMAIN=example.com EMAIL=me@mail.com sudo -E bash install.sh
# =============================================================================
set -euo pipefail

APP_DIR="/opt/kylt"
DATA_DIR="/var/lib/kylt"
ENV_FILE="/etc/kylt/kylt.env"
SRC_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

R=$'\e[31m'; G=$'\e[32m'; Y=$'\e[33m'; B=$'\e[1m'; N=$'\e[0m'
info() { echo "${G}[+]${N} $*"; }
warn() { echo "${Y}[!]${N} $*"; }
die()  { echo "${R}[x]${N} $*" >&2; exit 1; }

[[ $EUID -eq 0 ]] || die "Запустите от root:  sudo bash install.sh"
command -v apt-get >/dev/null || die "Нужна система на базе Debian/Ubuntu (apt)."
[[ -f "$SRC_DIR/bot/bot.py" && -d "$SRC_DIR/project/web_service/build" ]] \
  || die "Запускайте install.sh из корня проекта (рядом с папками bot/ и project/)."

# ---------- значения по умолчанию из прошлой установки ----------
# читает значение из старого конфига, снимая кавычки и экранирование
old() {
  [[ -f "$ENV_FILE" ]] || return 0
  local v
  v=$(grep -E "^$1=" "$ENV_FILE" | tail -n1 | cut -d= -f2- || true)
  if [[ "$v" == \"*\" ]]; then
    v="${v:1:${#v}-2}"; v=$(printf '%s' "$v" | sed 's/\\\(.\)/\1/g')
  fi
  printf '%s' "$v"
}
OLD_TOKEN=$(old BOT_TOKEN); OLD_ADMIN=$(old ADMIN_ID); OLD_DOMAIN=$(old DOMAIN)
OLD_MERCHANT=$(old PLATEGA_MERCHANT_ID); OLD_SECRET=$(old PLATEGA_SECRET)
OLD_PANEL=$(old REMNAWAVE_URL); OLD_PANEL_TOKEN=$(old REMNAWAVE_TOKEN); OLD_SQUADS=$(old REMNAWAVE_SQUADS)
OLD_COOKIE=$(old REMNAWAVE_COOKIE)
[[ -f "$ENV_FILE" ]] && warn "Найдена прошлая установка — Enter оставит прежнее значение."

# ask ПЕРЕМЕННАЯ "Вопрос" "прежнее значение" [secret]
ask() {
  local name="$1" prompt="$2" prev="$3" secret="${4:-}" val="${!1:-}"
  while [[ -z "$val" ]]; do
    if [[ -n "$secret" ]]; then
      read -rsp "$prompt${prev:+ [Enter — оставить прежний]}: " val || die "Нет ввода для $name"; echo
    else
      read -rp "$prompt${prev:+ [$prev]}: " val || die "Нет ввода для $name"
    fi
    val="${val:-$prev}"
  done
  val="$(printf '%s' "$val" | sed 's/^[[:space:]]*//; s/[[:space:]]*$//')"
  printf -v "$name" '%s' "$val"
}

# ---------- вопросы ----------
echo; echo "${B}=== Настройка Kylt ===${N}"

BOT_TOKEN="${BOT_TOKEN:-}"
while true; do
  if [[ -z "$BOT_TOKEN" ]]; then
    if [[ -n "$OLD_TOKEN" ]]; then
      read -rsp "Токен бота от @BotFather [Enter — оставить прежний]: " BOT_TOKEN; echo
      BOT_TOKEN="${BOT_TOKEN:-$OLD_TOKEN}"
    else
      read -rsp "Токен бота от @BotFather: " BOT_TOKEN; echo
    fi
  fi
  [[ "$BOT_TOKEN" =~ ^[0-9]+:[A-Za-z0-9_-]{30,}$ ]] && break
  warn "Токен выглядит неверно (пример: 123456789:AAE...). Повторите."; BOT_TOKEN=""
done

ADMIN_ID="${ADMIN_ID:-}"
while true; do
  if [[ -z "$ADMIN_ID" ]]; then
    read -rp "Telegram ID администратора (узнать: @userinfobot)${OLD_ADMIN:+ [$OLD_ADMIN]}: " ADMIN_ID
    ADMIN_ID="${ADMIN_ID:-$OLD_ADMIN}"
  fi
  [[ "$ADMIN_ID" =~ ^[0-9]{5,15}$ ]] && break
  warn "Telegram ID — это только цифры. Повторите."; ADMIN_ID=""
done

echo; echo "${B}--- Оплата Platega ---${N}"
PLATEGA_MERCHANT_ID="${PLATEGA_MERCHANT_ID:-}"; PLATEGA_SECRET="${PLATEGA_SECRET:-}"
ask PLATEGA_MERCHANT_ID "Merchant ID" "$OLD_MERCHANT"
ask PLATEGA_SECRET "Секретный ключ" "$OLD_SECRET" secret

echo; echo "${B}--- Панель Remnawave ---${N}"
REMNAWAVE_DOMAIN="${REMNAWAVE_DOMAIN:-}"; REMNAWAVE_TOKEN="${REMNAWAVE_TOKEN:-}"
ask REMNAWAVE_DOMAIN "Домен панели или секретная ссылка входа целиком" "${OLD_PANEL#https://}"
ask REMNAWAVE_TOKEN "API-токен (панель → настройки → API Tokens)" "$OLD_PANEL_TOKEN" secret
REMNAWAVE_DOMAIN="${REMNAWAVE_DOMAIN#http://}"; REMNAWAVE_DOMAIN="${REMNAWAVE_DOMAIN#https://}"
# из ссылки вида https://panel.example.com/auth/login?ИМЯ=ЗНАЧЕНИЕ берём cookie защиты
REMNAWAVE_COOKIE="${REMNAWAVE_COOKIE:-}"
if [[ "$REMNAWAVE_DOMAIN" =~ \?([A-Za-z0-9_-]+=[A-Za-z0-9_-]+) ]]; then
  REMNAWAVE_COOKIE="${BASH_REMATCH[1]}"
fi
REMNAWAVE_DOMAIN="${REMNAWAVE_DOMAIN%%[/?]*}"
REMNAWAVE_URL="https://$REMNAWAVE_DOMAIN"
# прежний cookie годится только для прежней панели
[[ -z "$REMNAWAVE_COOKIE" && "$REMNAWAVE_URL" == "$OLD_PANEL" ]] && REMNAWAVE_COOKIE="$OLD_COOKIE"

echo; echo "${B}--- Сайт ---${N}"
DOMAIN="${DOMAIN:-}"
while true; do
  if [[ -z "$DOMAIN" ]]; then
    read -rp "Домен сайта (например, kylt.example.com)${OLD_DOMAIN:+ [$OLD_DOMAIN]}: " DOMAIN
    DOMAIN="${DOMAIN:-$OLD_DOMAIN}"
  fi
  DOMAIN="${DOMAIN#http://}"; DOMAIN="${DOMAIN#https://}"; DOMAIN="${DOMAIN%%/*}"; DOMAIN="${DOMAIN,,}"
  [[ "$DOMAIN" =~ ^([a-z0-9]([a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,}$ ]] && break
  warn "Некорректный домен. Повторите."; DOMAIN=""
done

if [[ -z "${EMAIL+x}" ]]; then
  read -rp "E-mail для уведомлений Let's Encrypt (можно пустым): " EMAIL
fi
EMAIL="${EMAIL:-}"

# ---------- пакеты ----------
info "Устанавливаю системные пакеты…"
export DEBIAN_FRONTEND=noninteractive
apt-get update -y
apt-get install -y --no-install-recommends \
  ca-certificates curl rsync dnsutils \
  python3 python3-venv python3-pip \
  nodejs \
  nginx certbot python3-certbot-nginx

NODE_BIN="$(command -v node || command -v nodejs)" || die "Node.js не установился."
info "Node.js: $("$NODE_BIN" -v), Python: $(python3 --version | cut -d' ' -f2)"

# ---------- проверка доступов ----------
# заголовки передаются через stdin, чтобы ключи не были видны в списке процессов
info "Проверяю ключи Platega…"
if ! printf 'header = "X-MerchantId: %s"\nheader = "X-Secret: %s"\n' "$PLATEGA_MERCHANT_ID" "$PLATEGA_SECRET" \
     | curl -fsS --max-time 15 -K - -o /dev/null https://app.platega.io/balance/all; then
  warn "Platega не подтвердила ключи. Проверьте Merchant ID и секрет."
fi

info "Проверяю панель Remnawave…"
REMNAWAVE_SQUADS="${REMNAWAVE_SQUADS:-}"
if SQUADS_JSON=$(printf 'header = "Authorization: Bearer %s"\nheader = "Cookie: %s"\n' "$REMNAWAVE_TOKEN" "$REMNAWAVE_COOKIE" \
     | curl -fsS --max-time 15 -K - "$REMNAWAVE_URL/api/internal-squads"); then
  SQUADS=$(printf '%s' "$SQUADS_JSON" | python3 -c '
import json, sys
for s in json.load(sys.stdin)["response"]["internalSquads"]:
    print(s["uuid"] + " " + s["name"])' 2>/dev/null || true)
  if [[ -z "$SQUADS" ]]; then
    warn "В панели нет внутренних сквадов: ключи будут без серверов. Создайте сквад в панели."
  elif [[ -z "$REMNAWAVE_SQUADS" ]]; then
    echo "Какие сквады выдавать покупателям?"
    awk '{n=NR; $1=""; print "  " n ")" $0}' <<<"$SQUADS"
    read -rp "Номера через пробел [Enter — ${OLD_SQUADS:+оставить прежний выбор}${OLD_SQUADS:-все}]: " PICK || PICK=""
    if [[ -z "$PICK" ]]; then
      REMNAWAVE_SQUADS="$OLD_SQUADS"
    else
      for n in ${PICK//,/ }; do
        [[ "$n" =~ ^[0-9]+$ ]] || die "Ожидался номер сквада, а не '$n'."
        uuid=$(sed -n "${n}p" <<<"$SQUADS" | cut -d' ' -f1)
        [[ -n "$uuid" ]] || die "Сквада с номером $n нет."
        REMNAWAVE_SQUADS="${REMNAWAVE_SQUADS:+$REMNAWAVE_SQUADS,}$uuid"
      done
    fi
  fi
else
  warn "Панель $REMNAWAVE_URL не отвечает или не принимает токен. Проверьте домен и токен."
  warn "Если панель закрыта дополнительной защитой (cookie, Caddy-авторизация), бот к ней не подключится."
  REMNAWAVE_SQUADS="${REMNAWAVE_SQUADS:-$OLD_SQUADS}"
fi

# ---------- файлы проекта ----------
info "Копирую проект в $APP_DIR …"
mkdir -p "$APP_DIR" "$DATA_DIR/users" "$(dirname "$ENV_FILE")"
rsync -a --delete \
  --exclude '.git' --exclude 'node_modules' --exclude '.venv' --exclude '*.map' \
  --exclude 'kyltwebV1' \
  "$SRC_DIR/bot" "$SRC_DIR/project" "$APP_DIR/"


# переезд: файл данных, положенный рядом с install.sh, загрузится при первом запуске бота
if [[ -f "$SRC_DIR/users_data.json" && ! -f "$DATA_DIR/users_data.json" ]]; then
  install -m 600 "$SRC_DIR/users_data.json" "$DATA_DIR/users_data.json"
  info "Найден users_data.json — данные пользователей будут восстановлены."
fi

# Отдельный пользователь без прав root
id kylt >/dev/null 2>&1 || useradd --system --home "$APP_DIR" --shell /usr/sbin/nologin kylt
chown -R kylt:kylt "$APP_DIR" "$DATA_DIR"

# ---------- Python-окружение ----------
info "Ставлю Python-библиотеки (aiogram)…"
python3 -m venv "$APP_DIR/.venv"
"$APP_DIR/.venv/bin/pip" install --quiet --upgrade pip
"$APP_DIR/.venv/bin/pip" install --quiet -r "$APP_DIR/bot/requirements.txt"
chown -R kylt:kylt "$APP_DIR/.venv"

# ---------- конфиг ----------
umask 077
# значения в кавычках: так systemd не исказит спецсимволы в ключах
put() {
  local v="${2//\\/\\\\}"
  printf '%s="%s"\n' "$1" "${v//\"/\\\"}"
}
{
  put BOT_TOKEN "$BOT_TOKEN"
  put ADMIN_ID "$ADMIN_ID"
  put DOMAIN "$DOMAIN"
  put KYLT_DATA_DIR "$DATA_DIR"
  put PLATEGA_MERCHANT_ID "$PLATEGA_MERCHANT_ID"
  put PLATEGA_SECRET "$PLATEGA_SECRET"
  put REMNAWAVE_URL "$REMNAWAVE_URL"
  put REMNAWAVE_TOKEN "$REMNAWAVE_TOKEN"
  put REMNAWAVE_COOKIE "$REMNAWAVE_COOKIE"
  put REMNAWAVE_SQUADS "$REMNAWAVE_SQUADS"
} > "$ENV_FILE"
chown root:kylt "$ENV_FILE"; chmod 640 "$ENV_FILE"
umask 022

# ---------- systemd ----------
info "Создаю systemd-службы (автозапуск + перезапуск при падении)…"
cat > /etc/systemd/system/kylt-bot.service <<UNIT
[Unit]
Description=Kylt Telegram bot
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=kylt
Group=kylt
WorkingDirectory=$DATA_DIR
EnvironmentFile=$ENV_FILE
ExecStart=$APP_DIR/.venv/bin/python $APP_DIR/bot/bot.py
Restart=always
RestartSec=5
NoNewPrivileges=true
PrivateTmp=true

[Install]
WantedBy=multi-user.target
UNIT

cat > /etc/systemd/system/kylt-web.service <<UNIT
[Unit]
Description=Kylt website (Node.js)
After=network.target

[Service]
Type=simple
User=kylt
Group=kylt
WorkingDirectory=$APP_DIR/project/web_service
Environment=PORT=3000
Environment=HOST=127.0.0.1
ExecStart=$NODE_BIN $APP_DIR/project/web_service/web.js
Restart=always
RestartSec=5
NoNewPrivileges=true
PrivateTmp=true

[Install]
WantedBy=multi-user.target
UNIT

systemctl daemon-reload
systemctl enable kylt-bot kylt-web >/dev/null 2>&1
systemctl restart kylt-web kylt-bot

# ---------- nginx ----------
info "Настраиваю nginx для $DOMAIN …"
cat > /etc/nginx/sites-available/kylt <<NGINX
server {
    listen 80;
    listen [::]:80;
    server_name $DOMAIN;

    client_max_body_size 10m;

    location / {
        proxy_pass http://127.0.0.1:3000;
        proxy_http_version 1.1;
        proxy_set_header Host \$host;
        proxy_set_header X-Real-IP \$remote_addr;
        proxy_set_header X-Forwarded-For \$proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto \$scheme;
    }
}
NGINX
ln -sf /etc/nginx/sites-available/kylt /etc/nginx/sites-enabled/kylt
rm -f /etc/nginx/sites-enabled/default
nginx -t
systemctl enable nginx >/dev/null 2>&1
systemctl restart nginx

# Открыть порты, если включён ufw
if command -v ufw >/dev/null && ufw status | grep -q "Status: active"; then
  ufw allow 80/tcp >/dev/null; ufw allow 443/tcp >/dev/null
  info "ufw: открыты порты 80 и 443."
fi

# ---------- проверка DNS ----------
SERVER_IP="$(curl -4 -fsS --max-time 8 https://api.ipify.org 2>/dev/null || true)"
DNS_IP="$(dig +short A "$DOMAIN" | tail -n1 || true)"
if [[ -n "$SERVER_IP" && "$DNS_IP" != "$SERVER_IP" ]]; then
  warn "A-запись $DOMAIN указывает на '${DNS_IP:-ничего}', а IP сервера — $SERVER_IP."
  warn "Сертификат выдастся только когда домен будет смотреть на этот сервер."
fi

# ---------- SSL ----------
info "Выпускаю SSL-сертификат Let's Encrypt…"
CERTBOT_ARGS=(--nginx -d "$DOMAIN" --non-interactive --agree-tos --redirect)
if [[ -n "$EMAIL" ]]; then CERTBOT_ARGS+=(-m "$EMAIL"); else CERTBOT_ARGS+=(--register-unsafely-without-email); fi

SSL_OK=1
if ! certbot "${CERTBOT_ARGS[@]}"; then
  SSL_OK=0
  warn "Сертификат получить не удалось (чаще всего — домен ещё не указывает на сервер)."
  warn "Сайт пока работает по http. Когда DNS обновится, выполните:"
  warn "    certbot --nginx -d $DOMAIN --redirect"
fi

# автопродление (certbot ставит таймер сам; убеждаемся, что он включён)
systemctl enable --now certbot.timer >/dev/null 2>&1 || true

# ---------- итог ----------
sleep 3
echo
echo "${B}=== Готово ===${N}"
for s in kylt-bot kylt-web nginx; do
  printf "  %-10s %s\n" "$s" "$(systemctl is-active $s)"
done
if [[ $SSL_OK -eq 1 ]]; then echo "  Сайт: ${B}https://$DOMAIN${N}"; else echo "  Сайт: ${B}http://$DOMAIN${N} (без SSL)"; fi
cat <<INFO

Полезные команды:
  journalctl -u kylt-bot -f         # логи бота
  journalctl -u kylt-web -f         # логи сайта
  systemctl restart kylt-bot        # перезапуск бота
  nano $ENV_FILE                    # токены и ключи (затем перезапустить бота)

Заказы VPN: $DATA_DIR/vpn.db
Файл данных для переезда: $DATA_DIR/users_data.json (копия приходит админу в Telegram)
Админ-панель: команда /admin в боте
Сообщения об оплатах и ошибках выдачи получает ID $ADMIN_ID (нажмите /start в боте).
INFO