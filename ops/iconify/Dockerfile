FROM node:24-bookworm-slim
WORKDIR /srv/iconify
COPY ops/iconify/package.json ops/iconify/package-lock.json ./
RUN npm ci --omit=dev
COPY ops/iconify/prepare.mjs ./
COPY app/static/icon-licenses ./licenses
COPY app/cards/icon_catalog.json /app/cards/icon_catalog.json
RUN node prepare.mjs && mkdir -p /var/cache/iconify && chown -R node:node /var/cache/iconify
ENV HOST=0.0.0.0 PORT=3000 ICONIFY_SOURCE=none ALLOW_UPDATE=false CACHE_ROOT_DIR=/var/cache/iconify
USER node
EXPOSE 3000
CMD ["npm","start"]
