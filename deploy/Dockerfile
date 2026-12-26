# Doimiy server uchun (Arm va Intel). PDF'ni Microsoft Word o'rniga LibreOffice tayyorlaydi.
FROM node:22-bookworm-slim AS frontend
WORKDIR /app/frontend
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npx vite build --mode web

FROM python:3.11-slim-trixie
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONUTF8=1
WORKDIR /app
# libreoffice-math: usiz formulalar tushib qoladi. caladea: Cambria bilan bir xil kenglikdagi harflar.
RUN apt-get update && apt-get install -y --no-install-recommends \
      libreoffice-writer libreoffice-math fonts-crosextra-caladea fonts-crosextra-carlito fonts-liberation \
      fonts-dejavu fonts-stix fontconfig libglib2.0-0 libgl1 \
 && (apt-get install -y --no-install-recommends libarchive13t64 || apt-get install -y --no-install-recommends libarchive13) \
 && rm -rf /var/lib/apt/lists/*
COPY deploy/fonts.conf /etc/fonts/local.conf
RUN fc-cache -f
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
COPY --from=frontend /app/frontend/dist /app/frontend/dist
ENV FRONTEND_DIST_DIR=/app/frontend/dist TEST_GENERATOR_RUNTIME_DIR=/data
CMD ["sh", "-c", "set -e; python manage.py migrate --noinput; python manage.py ensure_owner; python manage.py collectstatic --noinput >/dev/null; exec gunicorn config.wsgi:application --bind 0.0.0.0:8000 --workers 1 --threads 8 --timeout 300 --graceful-timeout 60"]
