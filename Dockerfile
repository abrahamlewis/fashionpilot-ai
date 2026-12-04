FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=8080

WORKDIR /app

# Install runtime dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application source
COPY sql ./sql
COPY app ./app

# Non-root user for Cloud Run security best practices
RUN useradd -m appuser && mkdir -p /tmp/fashionpilot_uploads && chown -R appuser:appuser /app /tmp/fashionpilot_uploads
USER appuser

EXPOSE 8080

CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8080}"]
