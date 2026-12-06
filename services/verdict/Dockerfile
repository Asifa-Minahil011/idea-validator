FROM python:3.12-slim AS build
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt

FROM python:3.12-slim
RUN useradd -m app
WORKDIR /app
COPY --from=build /install /usr/local
COPY src/ ./src/
# config/verdict.yaml is NOT baked in: mount the ConfigMap at /app/config/verdict.yaml (or set VERDICT_CONFIG)
ENV VERDICT_CONFIG=/app/config/verdict.yaml
USER app
EXPOSE 8000
CMD ["uvicorn", "src.main:app", "--host", "0.0.0.0", "--port", "8000"]
