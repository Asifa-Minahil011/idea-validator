FROM python:3.12-slim

WORKDIR /app

COPY services/scorer/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir --timeout=180 --retries=5 \
    -r /app/requirements.txt

COPY services/scorer/src/ /app/src/
COPY services/scorer/rubrics/ /app/rubrics/

ENV RUBRIC_DIR=/app/rubrics
ENV PYTHONPATH=/app

RUN useradd --create-home app && chown -R app:app /app
USER app

EXPOSE 8000

CMD ["uvicorn", "src.main:app", "--host", "0.0.0.0", "--port", "8000"]
