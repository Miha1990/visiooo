# Иконки кнопок Visiooo

## Архитектура

Используется официальный `@iconify/api` 3.2.0, https://github.com/iconify/api,
https://iconify.design/docs/api/. Node работает отдельным сервисом `icons`.
Десять коллекций закреплены в package-lock.json; `prepare.mjs` объединяет icons,
info и metadata из npm-пакетов. `ICONIFY_SOURCE=none`, `ALLOW_UPDATE=false`:
при запуске и поиске нет скачивания коллекций с публичного Iconify API.
Интернет нужен при сборке образа для npm ci, а не посетителю визитки.

Поток: редактор → авторизованный Django API `/app/icons/*` → внутренний
`http://icons:3000`. Поэтому существующий HTTPS-прокси основного домена работает
без новых location и CORS-разрешений. Редактор не обращается к публичным API.
Необязательный отдельный HTTPS-поддомен описан ниже.

`LibraryIcon` хранит один очищенный SVG на имя `prefix:name`, признак монохромности,
автора и лицензию. Публичный `/button-icons/<name>.svg` читает только эту таблицу,
не вызывает Iconify, отдаёт ETag, immutable cache на 7 дней и CSP sandbox.
SVG содержит metadata с атрибуцией, отметкой обработки и ссылкой на текст лицензии.
Лицензии включены в `app/static/icon-licenses/` и образ сервера иконок.

`ButtonIconAsset` использует существующее private_storage(), привязан к workspace.
Предпросмотр доступен владельцу. Публичная выдача требует действующей подписки,
публикации и ссылки на asset именно в опубликованной ревизии; поддерживается
ограничение workspace пользовательского домена. Отмена публикации закрывает выдачу.
В кнопку записывается UUID, а не SVG или произвольный URL.

Настройки находятся в `content.buttons[].icon` и `content.daisy.items[].icon`:
enabled, source, name, colorMode, color, size, position, gap, backgroundColor,
backgroundShape, backgroundSize, customAssetId. Размер 12–48, по умолчанию 22 px.
Старые кнопки без icon сохраняют прежние SVG и размеры. Массового изменения JSON нет.
При смене шаблона настройки остаются в контенте; самостоятельного клонирования,
импорта и экспорта визиток в проекте сейчас нет. Копия JSON в том же workspace
сохраняет ссылки; чужие пользовательские assets backend отвергает.

## Интерфейс

В настройках кнопки: миниатюра и «Настроить иконку». Модуль IconPicker и его CSS
загружаются при первом открытии. На телефоне окно занимает экран. Есть источник,
поиск RU/EN, коллекции, 22 категории, предпросмотр, recent/favorites в localStorage,
сетка по 48 результатов, догрузка, клавиши-стрелки/Home/End, отмена изменений.
Поиск имеет debounce 300 мс, AbortController и проверку поколения запроса.
Одновременно разрешается до 6 запросов миниатюр. Метаданные повторно используются.

Словарь и категории расширяются в `app/cards/icon_catalog.json`. Категории учитывают
собственные ключевые слова и curated categories из metadata коллекций.
Автоподбор использует разбор URL и hostname; ручной source=library/custom не меняется.
Проверены существующие идентификаторы Telegram, WhatsApp, Instagram, YouTube, TikTok,
GitHub, Pinterest; VK, OK, LinkedIn используются из Font Awesome Brands.
Для MAX, RuTube, Дзена, Avito, Wildberries и Ozon применены универсальные значки:
надёжных соответствующих логотипов в выбранных версиях наборов нет.
Похожее название `simple-icons:max` относится к другому бренду и не используется.

Цвет темы (`colorMode=theme`, общая «Цветовая гамма»), цвет текста, брендовый или HEX,
существующий Color Picker; позиции слева/справа/только
иконка, интервал и фон доступны с живым предпросмотром. Растровые и многоцветные
изображения сохраняют исходные цвета. SVG очищаются по белому списку тегов/атрибутов,
без скриптов, событий, CSS, foreignObject, внешних ссылок, DTD/сущностей.
PNG/WebP проверяются Pillow и перекодируются с сохранением прозрачности.

Ограничения: файл ≤512 КиБ, растровое изображение ≤1 мегапикселя, без анимации,
результат ≤512 px; SVG ≤5000 узлов. Не более 100 собственных иконок на workspace,
их байты учитываются вместе с обычными файлами в квоте 10/50 МиБ.
Незадействованные иконки не удаляются автоматически: это сохраняет ссылки ревизий.
При достижении лимита администратору нужно проверить ссылки всех ревизий перед
ручной очисткой; автоматической очистки и отдельной библиотеки удаления assets нет.

API требует входа и ограничивает поиск 60, resolve 300, upload 20 запросами в минуту
на пользователя. Production запускает четыре Gunicorn worker с общими лимитами
в Redis (`REDIS_URL`, политика `noeviction`). Метаданные и поиск используют отдельный
кеш `CONTENT_REDIS_URL` с вытеснением. Настройки и нагрузочные проверки — в [CAPACITY.md](CAPACITY.md).
Категории кешируются на час, поисковые результаты на 10 минут; максимум 999 результатов
на каждое из четырёх ключевых слов плюс результаты metadata категорий.

## Миграция и переменные

Миграция `cards/0012_button_icons.py` только создаёт LibraryIcon и ButtonIconAsset.
Существующие таблицы, данные визиток и Docker-тома не очищаются.

* `ICONIFY_API_URL=http://icons:3000` — production Docker, задано compose по умолчанию.
* `ICONIFY_API_URL=http://127.0.0.1:3000` — Django на компьютере разработчика.
* `ICONS_PORT=18082` — локальный порт только при подключении compose.icons-proxy.yaml.
* `ICONS_NGINX_PROXY=true` — необязательная переменная запуска deploy.sh для отдельного поддомена.
* `HOST=0.0.0.0`, `PORT=3000`, `ICONIFY_SOURCE=none`, `ALLOW_UPDATE=false`,
  `CACHE_ROOT_DIR=/var/cache/iconify` заданы в образе.

`icons` имеет restart unless-stopped, healthcheck `/collections`, постоянный том
iconify_cache. По умолчанию порт на сервере не публикуется: Web обращается к
icons:3000 внутри Docker-сети. Занятый порт 18082 не мешает обновлению.
Web ждёт исправный icons.

## Развёртывание

Обычное обновление существующего сервера:

```bash
cd /opt/visiooo
bash ops/deploy.sh
```

Скрипт получает main, собирает web и icons, запускает db/icons с healthcheck,
делает резервную копию БД, запускает check --deploy и migrate, обновляет web.
Существующий основной Nginx уже проксирует Django; для этого варианта DNS и SSL
дополнительно не настраиваются. Не добавляйте публичный Iconify API в .env.

Отдельные команды (если обновление выполняется вручную):

```bash
docker compose --env-file app/.env -f compose.production.yaml build web icons
docker compose --env-file app/.env -f compose.production.yaml up -d --wait db icons
# До migrate сделайте обычную резервную копию БД.
docker compose --env-file app/.env -f compose.production.yaml run --rm --no-deps web python manage.py migrate --noinput
docker compose --env-file app/.env -f compose.production.yaml up -d --wait web notifications
docker compose --env-file app/.env -f compose.production.yaml exec -T icons node -e "fetch('http://127.0.0.1:3000/collections').then(r=>{if(!r.ok)process.exit(1);return r.json()}).then(d=>console.log(Object.keys(d)))"
```

Локально с Docker: `docker compose up -d --wait db icons`, затем обычный запуск Django.
Без Docker: в `ops/iconify` выполнить `npm ci`, `node prepare.mjs`, задать
ICONIFY_SOURCE=none, ALLOW_UPDATE=false, HOST=127.0.0.1, PORT=3000, затем `npm start`.
Для Django выполнить migrate. На текущем компьютере тестовый редактор запущен
на http://127.0.0.1:8001/, API — http://127.0.0.1:3000/.

## Необязательный icons.visiooo.ru: DNS, Nginx, SSL

Действующие production-конфигурации автоматически не переписываются.
Только для отдельного поддомена запускайте обновления командой
`ICONS_NGINX_PROXY=true bash ops/deploy.sh`. Она подключает compose.icons-proxy.yaml
и публикует loopback-порт ICONS_PORT. Если 18082 занят, задайте свободный ICONS_PORT
в app/.env и такой же порт в proxy_pass отдельного Nginx-конфига.
1. Создать DNS A `icons.visiooo.ru` на адрес сервера (в ops указан 31.192.110.184;
   перед настройкой убедитесь, что это действующий адрес). AAAA добавлять только
   при работающем IPv6. Дождаться корректного `dig +short icons.visiooo.ru`.
2. Создать отдельный HTTP server для icons.visiooo.ru с location
   `/.well-known/acme-challenge/`, root `/var/lib/myqr-acme`. Сначала проверить
   отсутствие конфликтующего server_name, затем `nginx -t` и reload.
3. Получить сертификат существующим на сервере certbot:
   `certbot certonly --webroot -w /var/lib/myqr-acme -d icons.visiooo.ru`.
4. После выпуска сертификата использовать отдельный новый include на основе
   `ops/iconify/nginx.conf.example`. Он должен подключаться из http{}; не вставлять
   внутрь существующего server{}. В нём HTTPS, разрешённые GET-маршруты, CORS
   только visiooo.ru/www/icons, rate 10r/s burst 60, кеш 256 МиБ со stale fallback.
   Каталог кеша создать с правами пользователя Nginx. Проверить пути сертификата,
   `nginx -t`, затем `systemctl reload nginx` и `certbot renew --dry-run`.
5. Проверить `curl --fail https://icons.visiooo.ru/collections` и CORS с Origin.
   Django можно оставить на внутреннем http://icons:3000: браузер использует
   авторизованный API основного домена. Это уменьшает зависимость от DNS.

## Обновление коллекций

В ops/iconify выполнить `npm install --save-exact @iconify-json/<prefix>@<version>`,
обновить закреплённый lockfile и лицензии/атрибуцию. Новую коллекцию добавить также
в catalog.json; основные компоненты не меняются. При использовании отдельного
поддомена дополнить allowlist в nginx.conf.example. Запустить проверки, собрать
и перезапустить icons. Использованные SVG в LibraryIcon остаются неизменными,
чтобы старые опубликованные визитки не менялись при обновлении набора.

## Файлы реализации и проверки

Backend: cards/button_icons.py, icon_api.py, icon_storage.py, icon_views.py,
icon_presentation.py, icon_catalog.json, models.py, migration 0012, button_builder.py,
validation.py, visual_views.py, templatetags/card_tags.py; config/settings.py,
config/urls.py, domains/public_urls.py; card.schema.json.

Frontend: button-icons.js/css, icon-picker.js/css, icon-settings.js,
card-builder.js/css, card-buttons.js, card-layout.js, design-editor.js;
templates/base.html, cards/button_icon.html, button_tiles.html, daisy.html,
cards/edit.html, visual/card.html; static/icon-licenses/*.

Инфраструктура: compose.yaml, compose.production.yaml, ops/iconify/*,
ops/deploy.sh, ops/start.ps1, .dockerignore, .gitignore, .env*.example.
Тесты: tests/test_button_icons.py, static/button-icons.test.cjs.

```powershell
$env:DATABASE_URL=''; $env:DEBUG='true'
.\.venv\Scripts\python.exe app/manage.py test tests --noinput
node --test app/tests/js/*.test.cjs app/static/button-icons.test.cjs
.\.venv\Scripts\python.exe app/manage.py makemigrations --check --dry-run
.\.venv\Scripts\python.exe app/manage.py collectstatic --noinput
```

Отдельного TypeScript-компилятора и линтера в проекте нет; JS проверяется node --check
и существующими node:test. Docker image build и Nginx config test требуют работающего
Docker daemon/Linux сервера. На рабочем компьютере daemon отсутствует. Официальный
API запущен напрямую Node, проверены все имена автоподбора и 10 коллекций.
Браузером проверены открытие библиотеки, русский поиск и ручная замена значка.
Результат: 40 проверок иконок/редактора и 100 клиентских тестов прошли;
проверка миграций, Django check, collectstatic, node --check и compose config прошли.
Полный прогон: 354 теста, 337 успешно, 14 пропущены (в том числе PostgreSQL),
3 ошибки существовали до этой доработки. Они отдельно воспроизведены на исходном
коммите fc47b7b: две проверки premium-example.pdf/блока document и проверка запрета
пустого названия ссылки (ранее разрешённого по запросу пользователя).
Реальные iPhone/Android не подключены: проверка на физических устройствах остаётся
ручной. Развёртывание production и optional DNS/сертификат не выполнялись без SSH.
