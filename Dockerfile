# Multi-arch Dockerfile for Cerebro Artificial
# Build: docker buildx build --platform linux/amd64,linux/arm64 -t ghcr.io/jorgeflores1-hash/cerebro/engine:latest .
# Requires Docker Buildx: docker buildx create --use

# =========================================================================
# BASE STAGE - Common base for all architectures
# =========================================================================
FROM --platform=$BUILDPLATFORM python:3.12-slim AS base

# Install system dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    g++ \
    make \
    libffi-dev \
    libssl-dev \
    sqlite3 \
    curl \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# Create non-root user
RUN groupadd -r cerebro && useradd -r -g cerebro -m -d /home/cerebro -s /bin/bash cerebro

# Set working directory
WORKDIR /app

# =========================================================================
# BUILD STAGE - Compile dependencies
# =========================================================================
FROM base AS builder

# Install build dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    python3-dev \
    pkg-config \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements first for better caching
COPY pyproject.toml ./
COPY src/ ./src/
COPY tests/ ./tests/

# Build args para selección de tests
ARG TEST_SUITE=full

# Install Python dependencies
RUN pip install --no-cache-dir --upgrade pip setuptools wheel && \
    pip install --no-cache-dir -e . && \
    pip install --no-cache-dir pytest==8.3.4 pytest-cov pytest-asyncio==0.23.3

# Run tests (default: full suite; TEST_SUITE=m1 para solo tests M1)
RUN if [ "$TEST_SUITE" = "m1" ]; then \
      python -m pytest tests/test_nemotron_provider.py tests/test_external_exercise_flow.py tests/test_external_exercise_flow_http.py tests/test_paes.py tests/test_core.py -v --tb=short; \
    else \
      python -m pytest tests/ -v --tb=short -x -k "not test_flush and not test_observability_e2e and not test_runbooks"; \
    fi

# =========================================================================
# RUNTIME STAGE - Minimal production image
# =========================================================================
FROM base AS runtime

# Install runtime dependencies only
RUN apt-get update && apt-get install -y --no-install-recommends \
    sqlite3 \
    curl \
    ca-certificates \
    netcat-openbsd \
    && rm -rf /var/lib/apt/lists/*

# Copy Python packages from builder
COPY --from=builder /usr/local/lib/python3.12/site-packages /usr/local/lib/python3.12/site-packages
COPY --from=builder /usr/local/bin /usr/local/bin

# Copy application code
COPY --from=builder /app/src ./src
COPY --from=builder /app/pyproject.toml ./

# Create data directories
RUN mkdir -p /data/artifacts /data/backups/snapshots /data/netbird /var/log/cerebro && \
    chown -R cerebro:cerebro /data /var/log/cerebro

# Switch to non-root user
USER cerebro

# Environment variables
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    CEREBRO_DATA_PATH=/data \
    CEREBRO_CONFIG_PATH=/config \
    CEREBRO_INSTALL_PATH=/app \
    CEREBRO_DB_DIR=/data

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=10s --retries=3 \
    CMD curl -f http://localhost:8080/health || exit 1

# Expose ports
EXPOSE 8080 9090

# Default command - run the server
# Use src as the package root
ENTRYPOINT ["python", "-m", "src.cerebro.server"]
CMD []

# =========================================================================
# DEVELOPMENT STAGE - With dev tools
# =========================================================================
FROM builder AS development

# Install dev tools
RUN pip install --no-cache-dir \
    ipython \
    ipdb \
    black \
    isort \
    flake8 \
    mypy \
    pre-commit

USER cerebro
WORKDIR /app
CMD ["bash"]

# =========================================================================
# ARM64 OPTIMIZED STAGE (optional, for native ARM builds)
# =========================================================================
# Note: The base image python:3.12-slim is already multi-arch
# This stage is just for documentation purposes
# FROM --platform=linux/arm64 base AS arm64-runtime
# Same as runtime but could have ARM-specific optimizations