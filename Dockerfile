# Kronos Web UI — CPU-only inference image.
# Build context is the repo root:  docker compose up -d --build
FROM python:3.12-slim

# wget for the compose healthcheck (slim ships without it)
RUN apt-get update \
 && apt-get install -y --no-install-recommends wget \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# 1) CPU-only torch first. requirements.txt pins `torch>=2.0.0` with no index URL,
#    which would otherwise pull a multi-GB CUDA build.
RUN pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu

# 2) Core deps + Web UI (Flask/plotly) deps + gunicorn.
#    einops/safetensors come from requirements.txt and are required by model/.
COPY requirements.txt /app/requirements.txt
COPY webui/requirements.txt /app/webui-requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt \
 && pip install --no-cache-dir -r /app/webui-requirements.txt \
 && pip install --no-cache-dir gunicorn==23.0.0

# 3) Application source + WSGI entrypoint.
COPY model /app/model
COPY webui /app/webui
COPY wsgi.py /app/wsgi.py

# 4) Bundle a sample OHLCV CSV; wsgi.py seeds it into an empty data volume on boot.
COPY tests/data/regression_input.csv /app/sample-data/sample_5min.csv

ENV PYTHONPATH=/app \
    HF_HOME=/hf-cache \
    TOKENIZERS_PARALLELISM=false \
    KRONOS_DATA_DIR=/data \
    KRONOS_RESULTS_DIR=/data/results

EXPOSE 7070

# Single worker (the loaded model lives in process-global state and is not
# multiprocess-safe); threads give concurrency; long timeout because CPU
# autoregressive inference is slow.
CMD ["gunicorn", "--workers", "1", "--threads", "4", "--timeout", "600", \
     "--access-logfile", "-", "--bind", "0.0.0.0:7070", "wsgi:application"]
