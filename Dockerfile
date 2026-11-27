FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr libgl1 libglib2.0-0 && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
ENV TESSERACT_CMD=/usr/bin/tesseract
ENV RECEIPT_STORAGE_DIR=/data
ENV RECEIPT_DB_PATH=/data/receipts.sqlite3
CMD ["sh","-c","uvicorn backend.app.main:app --host 0.0.0.0 --port $PORT"]
