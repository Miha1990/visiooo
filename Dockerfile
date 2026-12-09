FROM python:3.14-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /srv/visiooo
ARG BUILD_REVISION=development
ENV APP_BUILD_REVISION=${BUILD_REVISION}
RUN apt-get update && apt-get install -y --no-install-recommends chromium \
    && rm -rf /var/lib/apt/lists/*
COPY requirements.lock requirements.production.txt ./
RUN pip install --no-cache-dir -r requirements.production.txt
COPY ops/install_max_ca.py ./ops/install_max_ca.py
RUN python ops/install_max_ca.py --output app/cards/certs/max-ca-bundle.crt
COPY card.schema.json ./
COPY app ./app
RUN DEBUG=true SERVE_STATIC=true python app/manage.py collectstatic --noinput \
    && useradd --uid 10001 --create-home visiooo \
    && mkdir -p app/private-media \
    && chown -R visiooo:visiooo app/private-media
USER visiooo
WORKDIR /srv/visiooo/app
EXPOSE 8000
CMD ["gunicorn", "config.wsgi:application", "--config", "gunicorn.conf.py"]
