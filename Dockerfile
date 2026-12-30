FROM python:3.13-slim
WORKDIR /app
RUN pip install --no-cache-dir "cryptography>=50.0.2"
COPY src src
COPY scripts scripts
COPY migrations migrations
ENV DATA_DIR=/data PYTHONUNBUFFERED=1
VOLUME /data
EXPOSE 8080
CMD ["python", "-m", "scripts.server"]
