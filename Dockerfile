# =============================================================================
# MediSafe AI — Production Backend Dockerfile
# =============================================================================
FROM python:3.11-slim as base

# Prevents Python from writing pyc files and enables unbuffered logging
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DEBIAN_FRONTEND=noninteractive

WORKDIR /app

# Install system dependencies for PyMuPDF, EasyOCR and image processing
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    curl \
    libgl1 \
    libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

# Install Python runtime dependencies (PyTorch CPU wheel first to prevent CUDA bloat)
COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir torch torchvision --index-url https://download.pytorch.org/whl/cpu && \
    pip install --no-cache-dir -r requirements.txt

# Create non-root system user for security
RUN groupadd -r medisafe && useradd -r -g medisafe -s /bin/false -d /app medisafe

# Copy application source code and models
COPY src/ ./src/
COPY data/ ./data/
COPY models/ ./models/
COPY alembic.ini .

# Create storage directory with appropriate permissions
RUN mkdir -p /app/storage/prescriptions && \
    chown -R medisafe:medisafe /app

USER medisafe

EXPOSE 8000 10000

# Container liveness check
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
    CMD curl -f http://localhost:${PORT:-8000}/health || exit 1

# Production ASGI server entrypoint (binds to Render dynamic $PORT with fallback to 8000)
CMD ["sh", "-c", "exec uvicorn src.api.app:app --host 0.0.0.0 --port ${PORT:-8000} --workers 2 --no-access-log"]
