FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY pyproject.toml /app/pyproject.toml
COPY src/authorities_portal /app/src/authorities_portal
RUN pip install --no-cache-dir /app

EXPOSE 8085
CMD ["python", "-m", "authorities_portal.main"]
