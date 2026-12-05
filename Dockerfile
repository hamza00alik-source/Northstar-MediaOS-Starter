FROM python:3.11-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg && rm -rf /var/lib/apt/lists/*
COPY pyproject.toml README.md ./
COPY mediaos ./mediaos
COPY research ./research
COPY workers ./workers
RUN pip install --no-cache-dir .
ENV MEDIAOS_DB_PATH=/data/mediaos.db
ENV MEDIAOS_VIDEO_DIR=/data/videos
# Fail closed on internet-facing deployments unless private credentials are supplied.
ENV MEDIAOS_PUBLIC_DEPLOYMENT=true
EXPOSE 8000
CMD ["sh","-c","uvicorn mediaos.api:app --host 0.0.0.0 --port ${PORT:-8000}"]
