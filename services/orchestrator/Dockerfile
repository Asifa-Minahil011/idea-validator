FROM python:3.12-slim
WORKDIR /app
COPY services/orchestrator/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt
COPY services/orchestrator /app/services/orchestrator
COPY services/validation /app/services/validation
COPY services/idea_generator /app/services/idea_generator
ENV PYTHONPATH=/app
EXPOSE 8000
CMD ["uvicorn", "services.orchestrator.src.main:app", "--host", "0.0.0.0", "--port", "8000"]
