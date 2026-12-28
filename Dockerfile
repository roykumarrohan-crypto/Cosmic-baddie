FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 DB_PATH=/data/cosmic.db
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg libopus0 tzdata ca-certificates \
    && rm -rf /var/lib/apt/lists/* && useradd -m -u 10001 cosmic && mkdir /data && chown cosmic /data
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY cosmic/ cosmic/
COPY main.py .
USER cosmic
CMD ["python","main.py"]
