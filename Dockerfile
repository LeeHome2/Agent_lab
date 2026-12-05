FROM node:22-bookworm-slim AS wallpaper
WORKDIR /wallpaper
COPY wallpaper/package.json wallpaper/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY wallpaper ./
RUN npm run build

FROM python:3.12-slim

WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1

COPY requirements.txt requirements-test.txt ./
RUN python -m pip install --no-cache-dir -r requirements-test.txt

COPY app ./app
COPY alembic.ini ./
COPY alembic ./alembic
COPY tests ./tests
COPY examples/ohouse-summer-blockout.json ./examples/ohouse-summer-blockout.json
COPY --from=wallpaper /wallpaper/dist/gallery ./wallpaper_dist/gallery
COPY --from=wallpaper /wallpaper/dist/live ./wallpaper_dist/live

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
