# Runtime image for RenewTrack.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY requirements.txt requirements-dev.txt ./
# Dev requirements are included so `docker compose exec web pytest` works; a leaner
# production image would install requirements.txt only.
RUN pip install --no-cache-dir -r requirements-dev.txt

COPY . .

# Run as a non-root user; the app never needs to write outside /app.
RUN useradd --create-home --shell /bin/bash renewtrack \
    && chmod +x /app/entrypoint.sh \
    && chown -R renewtrack:renewtrack /app
USER renewtrack

EXPOSE 8000

ENTRYPOINT ["/app/entrypoint.sh"]
CMD ["gunicorn", "config.wsgi:application", "--bind", "0.0.0.0:8000", "--workers", "3", "--access-logfile", "-"]
