FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /srv/depai
# nodejs opsional: dipakai untuk cek sintaks file JavaScript (node --check) pada project ZIP
RUN apt-get update && apt-get install -y --no-install-recommends nodejs && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY backend ./backend
COPY frontend ./frontend
RUN useradd -m -u 10001 depai && mkdir -p /srv/depai/storage && chown -R depai /srv/depai
USER depai
ENV STORAGE_DIR=/srv/depai/storage FRONTEND_DIR=/srv/depai/frontend
WORKDIR /srv/depai/backend
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips=*"]
