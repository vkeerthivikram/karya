FROM python:3.14-alpine
WORKDIR /srv
COPY requirements.txt .
# Keep timezone data for reporting and drop pip's bundled build tools after installation.
RUN apk upgrade --no-cache \
    && apk add --no-cache tzdata libstdc++ \
    && pip install --no-cache-dir -r requirements.txt \
    && pip check \
    && python -m pip uninstall -y pip
COPY visibility.py insights.py contracts.py commands.py telemetry.py collaboration.py main.py models.py delivery.py reports.py ai.py alembic.ini ./
COPY migrations migrations
USER 65532
CMD ["uvicorn","main:app","--host","0.0.0.0","--port","8080","--no-access-log"]
