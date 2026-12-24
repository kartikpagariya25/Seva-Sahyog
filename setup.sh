#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"

VENV="$HOME/.venvs/seva"
PY="$VENV/bin/python"

say() { printf '\n\033[1;34m▶ %s\033[0m\n' "$1"; }
setting() { grep "^$1=" .env | cut -d= -f2- | tr -d '\r'; }
random() { python3 -c "import secrets; print(secrets.token_urlsafe($1))"; }

say "System packages"
missing=()
for package in postgresql redis-server python3-venv; do
  dpkg -s "$package" >/dev/null 2>&1 || missing+=("$package")
done
if ((${#missing[@]})); then
  sudo apt-get update -qq
  sudo apt-get install -y -qq "${missing[@]}" >/dev/null
fi

say "PostgreSQL and Redis"
sudo service postgresql start
sudo service redis-server start

say "Python packages"
[ -x "$PY" ] || python3 -m venv "$VENV"
"$PY" -m pip install -q -r requirements.txt

if [ ! -f .env ]; then
  say "Creating .env with new secret keys (back this file up: without it saved ID numbers cannot be read)"
  sed -e "s|^SECRET_KEY=.*|SECRET_KEY=$(random 50)|" \
      -e "s|^FIELD_KEY=.*|FIELD_KEY=$(random 32)|" \
      -e "s|^DB_PASSWORD=.*|DB_PASSWORD=$(random 18)|" .env.example > .env
fi

say "Database"
name="$(setting DB_NAME)" user="$(setting DB_USER)" password="$(setting DB_PASSWORD)"
(cd /tmp && sudo -u postgres psql -q -v ON_ERROR_STOP=1 -v db="$name" -v user="$user" -v pass="$password" >/dev/null) <<'SQL'
SELECT format('CREATE ROLE %I LOGIN', :'user') WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = :'user') \gexec
SELECT format('ALTER ROLE %I CREATEDB PASSWORD %L', :'user', :'pass') \gexec
SELECT format('CREATE DATABASE %I OWNER %I', :'db', :'user') WHERE NOT EXISTS (SELECT 1 FROM pg_database WHERE datname = :'db') \gexec
SQL
"$PY" manage.py migrate --verbosity 0
"$PY" manage.py collectstatic --noinput --verbosity 0
"$PY" manage.py bootstrap

if [ "${1:-run}" = "test" ]; then
  say "Tests"
  exec "$PY" manage.py test tests
fi

if [ "$(setting DEBUG)" = "1" ] && [ "$("$PY" manage.py shell -v 0 -c 'from core.models import User; print(User.objects.exists())')" = "False" ]; then
  say "Demo accounts: choose one password for all of them (10+ characters, hidden while you type)"
  while true; do
    read -rsp "Password: " demo_password
    echo
    "$PY" manage.py seed_demo "$demo_password" && break
  done
fi

say "Open http://localhost:8000 in your browser. Press Ctrl+C to stop."
echo "Emails, including sign-in codes, are printed below."
exec "$PY" manage.py runserver 127.0.0.1:8000
