FROM spark:3.5.8-java17-python3

USER root

# Spark'ın Kafka'ya bağlanması için gereken jar dosyaları imajın içine gömülür.
# Böylece sistem başka bir bilgisayarda çalışırken internetten bir şey indirmez.
ADD https://repo1.maven.org/maven2/org/apache/spark/spark-sql-kafka-0-10_2.12/3.5.8/spark-sql-kafka-0-10_2.12-3.5.8.jar /opt/spark/jars/
ADD https://repo1.maven.org/maven2/org/apache/spark/spark-token-provider-kafka-0-10_2.12/3.5.8/spark-token-provider-kafka-0-10_2.12-3.5.8.jar /opt/spark/jars/
ADD https://repo1.maven.org/maven2/org/apache/kafka/kafka-clients/3.4.1/kafka-clients-3.4.1.jar /opt/spark/jars/
ADD https://repo1.maven.org/maven2/org/apache/commons/commons-pool2/2.11.1/commons-pool2-2.11.1.jar /opt/spark/jars/
RUN chmod 644 /opt/spark/jars/*.jar

USER spark
WORKDIR /app
COPY app/ /app/

CMD ["/opt/spark/bin/spark-submit", "--master", "local[2]", "/app/stream_job.py"]