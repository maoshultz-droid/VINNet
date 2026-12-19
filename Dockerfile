FROM python:3.12-slim
ENV OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=2 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 && rm -rf /var/lib/apt/lists/*
RUN --mount=type=secret,id=ca,target=/etc/ssl/certs/ca-certificates.crt pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu torch==2.16.0+cpu
COPY pyproject.toml ./
COPY research/ research/
RUN --mount=type=secret,id=ca,target=/etc/ssl/certs/ca-certificates.crt pip install --no-cache-dir '.[scale,experiments]' && python -c 'import research.service_v17' && mkdir -p data/processed data/reports && chown 10001:10001 data/reports
RUN chmod -R a+rX research
USER 10001:10001
HEALTHCHECK --start-period=120s --interval=10s --timeout=5s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:3018/health',timeout=4)"
CMD ["python","-m","research.service_v17","--container","--port","3018"]
