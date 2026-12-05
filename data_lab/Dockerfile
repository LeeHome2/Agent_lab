FROM python:3.12-slim

WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1

COPY data_lab/requirements.lock ./data_lab/requirements.lock
RUN python -m pip install --no-cache-dir --require-hashes --only-binary=:all: -r data_lab/requirements.lock \
    && mkdir /data && chown 65534:65534 /data

COPY app ./app
COPY data_lab ./data_lab
USER 65534:65534
ENTRYPOINT ["python", "-m", "data_lab.queue_worker", "--csv", "/input/student-mat.csv", "--output", "/data"]
CMD ["--help"]
