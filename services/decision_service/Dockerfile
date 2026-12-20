FROM python:3.11-slim
RUN pip install --no-cache-dir confluent-kafka==2.16.2 PyYAML==6.0.3
ENV REPO_ROOT=/work
WORKDIR /work
COPY services/decision_service/service.py /app/service.py
CMD ["python", "-u", "/app/service.py"]
