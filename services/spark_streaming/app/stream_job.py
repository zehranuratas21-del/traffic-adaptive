"""Spark Structured Streaming işi (4. sürüm).

traffic.raw topic'indeki saniyelik kavşak ölçümlerini okur, her kavşak için
kısa zaman pencerelerinde (varsayılan 10 sn) özet göstergeler üretir ve:
  1) özetleri Kafka'daki traffic.metrics topic'ine yazar (karar servisi ve ClickHouse okur),
  2) geliştirme sırasında görmek için ekrana da basar,
  3) her işlem turunun sistem metriklerini (işlenen kayıt/sn) ClickHouse'a yazar.

Not: Spark sadece ANALİZ yapar; sinyal planı kararı ayrı karar servisinde verilir.
"""
import base64
import json
import os
import urllib.parse
import urllib.request

from pyspark.sql import SparkSession
from pyspark.sql import functions as F
from pyspark.sql.streaming import StreamingQueryListener
from pyspark.sql.types import (
    DoubleType, IntegerType, LongType, StringType, StructField, StructType,
)

BOOTSTRAP = os.getenv("KAFKA_BOOTSTRAP", "kafka:9092")
TOPIC_RAW = os.getenv("TOPIC_RAW", "traffic.raw")
TOPIC_METRICS = os.getenv("TOPIC_METRICS", "traffic.metrics")
WINDOW_SECONDS = int(os.getenv("SPARK_WINDOW_SECONDS", "10"))
WATERMARK_SECONDS = int(os.getenv("SPARK_WATERMARK_SECONDS", "30"))
TRIGGER_SECONDS = int(os.getenv("SPARK_TRIGGER_SECONDS", "5"))
CHECKPOINT_DIR = os.getenv("SPARK_CHECKPOINT_DIR", "/tmp/checkpoints")
SHOW_CONSOLE = os.getenv("SPARK_CONSOLE", "true").lower() == "true"

CLICKHOUSE_HOST = os.getenv("CLICKHOUSE_HOST", "clickhouse")
CLICKHOUSE_DB = os.getenv("CLICKHOUSE_DB", "traffic")
CLICKHOUSE_USER = os.getenv("CLICKHOUSE_USER", "traffic")
CLICKHOUSE_PASSWORD = os.getenv("CLICKHOUSE_PASSWORD", "change_me")

# traffic.raw mesajlarının şeması (docs/interfaces.md ile aynı olmalı)
RAW_SCHEMA = StructType([
    StructField("run_id", StringType()),
    StructField("scenario", StringType()),
    StructField("mode", StringType()),
    StructField("intersection_id", StringType()),
    StructField("sim_time", DoubleType()),
    StructField("event_ts_ms", LongType()),
    StructField("t_produce_ms", LongType()),
    StructField("active_program", StringType()),
    StructField("queue_m", DoubleType()),
    StructField("halting", IntegerType()),
    StructField("mean_speed", DoubleType()),
    StructField("occupancy", DoubleType()),
    StructField("waiting_s", DoubleType()),
    StructField("vehicle_count", IntegerType()),
    StructField("halting_main", IntegerType()),
    StructField("halting_side", IntegerType()),
])


class ProgressToClickHouse(StreamingQueryListener):
    """Her işlem turu bittiğinde Spark'ın ilerleme bilgisini ClickHouse'a yazar."""

    def __init__(self):
        query = f"INSERT INTO {CLICKHOUSE_DB}.stream_progress FORMAT JSONEachRow"
        params = urllib.parse.urlencode({
            "query": query,
            "date_time_input_format": "best_effort",
        })
        self.url = f"http://{CLICKHOUSE_HOST}:8123/?{params}"
        token = base64.b64encode(f"{CLICKHOUSE_USER}:{CLICKHOUSE_PASSWORD}".encode()).decode()
        self.headers = {"Authorization": f"Basic {token}"}

    def onQueryStarted(self, event):
        pass

    def onQueryProgress(self, event):
        p = event.progress
        row = {
            "ts": p.timestamp,
            "query_name": p.name or "unnamed",
            "batch_id": p.batchId,
            "num_input_rows": p.numInputRows,
            "input_rows_per_sec": float(p.inputRowsPerSecond or 0),
            "processed_rows_per_sec": float(p.processedRowsPerSecond or 0),
            "batch_duration_ms": p.batchDuration,
        }
        try:
            request = urllib.request.Request(
                self.url, data=json.dumps(row).encode(), headers=self.headers, method="POST"
            )
            urllib.request.urlopen(request, timeout=3).close()
        except Exception as exc:  # metrik yazılamazsa akış durmasın
            print(f"[progress] ClickHouse'a yazılamadı: {exc}")

    def onQueryIdle(self, event):
        pass

    def onQueryTerminated(self, event):
        pass


def to_ms(column):
    """Timestamp sütununu milisaniye cinsinden sayıya çevirir."""
    return (column.cast("double") * 1000).cast("long")


def read_raw(spark):
    """Kafka'daki traffic.raw akışını okuyup JSON'u sütunlara çevirir."""
    raw = (
        spark.readStream.format("kafka")
        .option("kafka.bootstrap.servers", BOOTSTRAP)
        .option("subscribe", TOPIC_RAW)
        .option("startingOffsets", "latest")
        .option("failOnDataLoss", "false")
        .load()
    )
    return raw.select(
        F.from_json(F.col("value").cast("string"), RAW_SCHEMA).alias("r")
    ).select("r.*")


def compute_metrics(parsed):
    """Kavşak bazında pencere göstergelerini hesaplar."""
    # Olay zamanı = simülasyon zamanı (milisaniye -> timestamp).
    # Böylece simülasyon 1x ya da 5x hızda koşsa da pencereler aynı anlamı taşır.
    with_time = parsed.withColumn(
        "event_time", (F.col("event_ts_ms") / 1000).cast("timestamp")
    )

    windowed = (
        with_time
        .withWatermark("event_time", f"{WATERMARK_SECONDS} seconds")
        .groupBy(
            F.window("event_time", f"{WINDOW_SECONDS} seconds"),
            "run_id",
            "intersection_id",
        )
        .agg(
            F.round(F.avg("queue_m"), 2).alias("avg_queue_m"),
            F.max("queue_m").alias("max_queue_m"),
            F.round(F.avg("waiting_s"), 2).alias("avg_waiting_s"),
            F.round(F.avg("mean_speed"), 2).alias("avg_speed"),
            F.round(F.avg("occupancy"), 2).alias("avg_occupancy"),
            F.max("vehicle_count").alias("vehicle_count"),
            F.round(F.avg("halting_main"), 2).alias("avg_halting_main"),
            F.round(F.avg("halting_side"), 2).alias("avg_halting_side"),
            F.count("*").alias("record_count"),
            F.max("t_produce_ms").alias("max_t_produce_ms"),
        )
    )

    return windowed.select(
        "run_id",
        "intersection_id",
        F.col("window.start").alias("window_start"),
        F.col("window.end").alias("window_end"),
        to_ms(F.col("window.start")).alias("window_start_ms"),
        to_ms(F.col("window.end")).alias("window_end_ms"),
        "avg_queue_m",
        "max_queue_m",
        "avg_waiting_s",
        "avg_speed",
        "avg_occupancy",
        "vehicle_count",
        "avg_halting_main",
        "avg_halting_side",
        "record_count",
        "max_t_produce_ms",
        # Gecikme ölçümü için: Spark'ın bu satırı ürettiği an (ms)
        to_ms(F.current_timestamp()).alias("t_spark_ms"),
    )


def main():
    spark = (
        SparkSession.builder.appName("traffic-stream")
        # Tek makine + az kavşak: varsayılan 200 parça yerine 4 parça yeterli (daha hızlı)
        .config("spark.sql.shuffle.partitions", os.getenv("SPARK_SHUFFLE_PARTITIONS", "4"))
        .getOrCreate()
    )
    spark.sparkContext.setLogLevel("WARN")
    spark.streams.addListener(ProgressToClickHouse())

    metrics = compute_metrics(read_raw(spark))

    # 1) Özetleri Kafka'ya yaz: key = kavşak ID, value = JSON
    #    (okunabilir zaman sütunları yerine milisaniye alanları gönderilir)
    kafka_columns = [c for c in metrics.columns if c not in ("window_start", "window_end")]
    (
        metrics.select(
            F.col("intersection_id").alias("key"),
            F.to_json(F.struct(*kafka_columns)).alias("value"),
        )
        .writeStream.queryName("metrics_to_kafka")
        .format("kafka")
        .option("kafka.bootstrap.servers", BOOTSTRAP)
        .option("topic", TOPIC_METRICS)
        .option("checkpointLocation", f"{CHECKPOINT_DIR}/metrics_kafka")
        .outputMode("update")
        .trigger(processingTime=f"{TRIGGER_SECONDS} seconds")
        .start()
    )

    # 2) Geliştirme sırasında görmek için ekrana da bas
    if SHOW_CONSOLE:
        (
            metrics.select(
                "intersection_id", "window_start", "window_end",
                "avg_queue_m", "max_queue_m", "avg_speed", "record_count",
            )
            .writeStream.queryName("console")
            .format("console")
            .option("truncate", "false")
            .outputMode("update")
            .trigger(processingTime=f"{TRIGGER_SECONDS} seconds")
            .start()
        )

    spark.streams.awaitAnyTermination()


if __name__ == "__main__":
    main()