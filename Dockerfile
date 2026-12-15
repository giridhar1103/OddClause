FROM node:20-slim AS web
WORKDIR /web
COPY web/package*.json ./
RUN npm ci
COPY web/ ./
RUN npm run build

FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr && rm -rf /var/lib/apt/lists/*
RUN useradd --create-home app
WORKDIR /app
COPY requirements.lock pyproject.toml ./
COPY clauselight/ clauselight/
COPY evals/ evals/
RUN pip install --no-cache-dir -r requirements.lock && pip install --no-cache-dir --no-deps -e .
COPY --from=web /web/dist web/dist
ENV CLAUSELIGHT_DATA=/data
RUN mkdir /data && chown app /data
USER app
# Fetch the two small models at build time so the first start needs no network.
RUN python -c "from clauselight import models; models.embedder(); models.reranker()"
EXPOSE 8060
CMD ["uvicorn", "clauselight.api:app", "--host", "0.0.0.0", "--port", "8060"]
