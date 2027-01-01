FROM python:3.11-slim
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY src ./src
COPY samples ./samples
COPY results ./results
ENV HOST=0.0.0.0 PORT=8765 INVOICEIQ_DB=/data/invoiceiq.db
EXPOSE 8765
CMD ["python","src/app.py"]
