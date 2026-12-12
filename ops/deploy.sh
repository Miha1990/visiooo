#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
if [[ -n "$(git status --porcelain --untracked-files=no)" ]]; then
  echo 'Есть изменения файлов проекта. Сначала сохраните их в Git.' >&2
  exit 1
fi
test -f app/.env || { echo 'Сначала выполните python3 ops/init_production_env.py' >&2; exit 1; }
previous_head=$(git rev-parse HEAD)
git pull --ff-only origin main
if [[ "$(git rev-parse HEAD)" != "$previous_head" ]]; then
  exec bash ops/deploy.sh "$@"
fi
dc=(docker compose --env-file app/.env -f compose.production.yaml)
if [[ "${ICONS_NGINX_PROXY:-false}" == true ]]; then
  dc+=(-f compose.icons-proxy.yaml)
fi
"${dc[@]}" config --quiet
"${dc[@]}" build --pull --build-arg BUILD_REVISION="$(git rev-parse HEAD)" web icons
"${dc[@]}" up -d --wait --wait-timeout 180 db icons redis redis-cache
umask 077
mkdir -p backups
backup="backups/database-$(date -u +%Y%m%dT%H%M%SZ)-$$.dump"
"${dc[@]}" exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' > "$backup"
test -s "$backup"
"${dc[@]}" exec -T db pg_restore --list < "$backup" > /dev/null
"${dc[@]}" exec -T db pg_restore --file=/dev/null < "$backup"
sha256sum "$backup" > "$backup.sha256"
git rev-parse HEAD > "$backup.revision"
echo "Резервная копия базы проверена: $backup"
"${dc[@]}" run --rm --no-deps web python manage.py check --deploy --fail-level WARNING
"${dc[@]}" stop ai-worker
"${dc[@]}" run --rm --no-deps web python manage.py migrate --noinput
"${dc[@]}" run --rm --no-deps web python manage.py init_push
"${dc[@]}" run --rm --no-deps web python manage.py install_premium_template
"${dc[@]}" up -d --no-deps --wait --wait-timeout 120 ai-worker
"${dc[@]}" up -d --wait --wait-timeout 120 web notifications ai-worker
# Reload the bind-mounted configuration even if only the file contents changed.
"${dc[@]}" up -d --no-deps --force-recreate --wait --wait-timeout 120 gateway
"${dc[@]}" exec -T web python - --base-url http://gateway:8080 --host visiooo.ru --revision "$(git rev-parse HEAD)" < ops/release_smoke.py
"${dc[@]}" exec -T web python manage.py cleanup_unused_assets
"${dc[@]}" exec -T web python manage.py cleanup_analytics_consents
"${dc[@]}" exec -T web python manage.py cleanup_card_analytics
"${dc[@]}" ps
echo "Обновление завершено. Резервная копия базы: $backup"
