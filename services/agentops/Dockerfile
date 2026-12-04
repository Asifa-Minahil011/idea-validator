FROM python:3.12-slim AS build
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt

FROM python:3.12-slim
RUN useradd -m -u 1000 app && mkdir -p /data/traces /data/drift && chown -R app /data
WORKDIR /app
COPY --from=build /install /usr/local
COPY src/ ./src/
COPY eval/ ./eval/
ENV TRACE_DIR=/data/traces DRIFT_DIR=/data/drift EVAL_SET=/app/eval/labelled.sample.jsonl
USER app
EXPOSE 8000
CMD ["uvicorn", "src.main:app", "--host", "0.0.0.0", "--port", "8000"]
