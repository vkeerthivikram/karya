FROM python:3.14-slim
WORKDIR /srv
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY contracts.py commands.py telemetry.py collaboration.py main.py models.py delivery.py reports.py ai.py alembic.ini ./
COPY migrations migrations
USER 65532
CMD ["uvicorn","main:app","--host","0.0.0.0","--port","8080","--no-access-log"]
