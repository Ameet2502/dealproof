FROM python:3.12-slim
WORKDIR /app
# Reads decks whose slides are pictures
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr && rm -rf /var/lib/apt/lists/*
COPY requirements.lock .
RUN pip install --no-cache-dir --require-hashes -r requirements.lock
COPY . .
RUN useradd -m app && chown -R app /app
USER app
ENV HOST=0.0.0.0 PORT=8000 MALLOC_ARENA_MAX=2
EXPOSE 8000
CMD ["python", "-m", "dealproof"]
