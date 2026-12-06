FROM python:3.12-slim AS build
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir --timeout=180 --retries=5 --prefix=/install -r requirements.txt

FROM python:3.12-slim
RUN useradd -m app
WORKDIR /app
COPY --from=build /install /usr/local
COPY src/ ./src/
# rubrics/validation_rubrics.json lives at the repo root, outside this build context:
# mount it at /app/rubrics/validation_rubrics.json (volume or ConfigMap), or set VALIDATION_RUBRICS.
ENV VALIDATION_RUBRICS=/app/rubrics/validation_rubrics.json
USER app
EXPOSE 8000
CMD ["uvicorn", "src.main:app", "--host", "0.0.0.0", "--port", "8000"]
