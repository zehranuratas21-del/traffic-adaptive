FROM python:3.11-slim
RUN apt-get update && apt-get install -y --no-install-recommends libx11-6 libxext6 libxrender1 libgl1 libexpat1 libatomic1 && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir eclipse-sumo==1.29.0 sumo-data==1.29.0 traci==1.29.0 sumolib==1.29.0 confluent-kafka==2.16.2 PyYAML==6.0.3
ENV SUMO_HOME=/usr/local/lib/python3.11/site-packages/sumo
ENV PATH="/usr/local/lib/python3.11/site-packages/sumo/bin:${PATH}"
WORKDIR /work
COPY services/sumo_runner/runner.py /app/runner.py
CMD ["python", "/app/runner.py"]
