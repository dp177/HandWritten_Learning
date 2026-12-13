# A container that runs the demo: synthetic fixtures only, no uploads, no cloud path.
FROM python:3.11-slim

WORKDIR /app
ENV PYTHONPATH=/app/src \
    PYTHONDONTWRITEBYTECODE=1 \
    NOTES_ALLOW_CLOUD=0

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# The image ships the fixtures, so the demo needs no data of its own.
EXPOSE 8000
CMD ["sh", "-c", "uvicorn notes_after_midterms.api:app --host 0.0.0.0 --port ${PORT:-8000}"]
