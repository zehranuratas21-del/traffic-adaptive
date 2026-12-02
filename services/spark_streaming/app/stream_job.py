"""Spark Structured Streaming işi (2. sürüm: pencere tabanlı göstergeler).

traffic.raw topic'indeki saniyelik kavşak ölçümlerini okur ve her kavşak
için kısa zaman pencerelerinde (varsayılan 10 sn) özet göstergeler üretir:
ortalama/maksimum kuyruk, ortalama bekleme, ortalama hız, ortalama doluluk.

Not: Spark sadece ANALİZ yapar; sinyal planı kararı ayrı karar servisinde verilir.
"""
import os

from pyspark.sql import SparkSession
from pyspark.sql import functions as F
from pyspark.sql.types import (
    DoubleType, IntegerType, LongType, StringType, StructField, StructType,
)

BOOTSTRAP = os.getenv("KAFKA_BOOTSTRAP", "kafka:9092")
TOPIC_RAW = os.getenv("TOPIC_RAW", "traffic.raw")
WINDOW_SECONDS = int(os.getenv("SPARK_WINDOW_SECONDS", "10"))
WATERMARK_SECONDS = int(os.getenv("SPARK_WATERMARK_SECONDS", "30"))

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
])


def read_raw(spark):
    """Kafka'daki traffic.raw akışını okuyup JSON'u sütunlara çevirir."""
    raw = (
        spark.readStream.format("kafka")
        .option("kafka.bootstrap.servers", BOOTSTRAP)
        .option("subscribe", TOPIC_RAW)
        .option("startingOffsets", "latest")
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
            F.count("*").alias("record_count"),
            F.max("t_produce_ms").alias("max_t_produce_ms"),
        )
    )

    return windowed.select(
        "run_id",
        "intersection_id",
        F.col("window.start").alias("window_start"),
        F.col("window.end").alias("window_end"),
        "avg_queue_m",
        "max_queue_m",
        "avg_waiting_s",
        "avg_speed",
        "avg_occupancy",
        "vehicle_count",
        "record_count",
        "max_t_produce_ms",
        # Gecikme ölçümü için: Spark'ın bu satırı ürettiği an (ms)
        (F.current_timestamp().cast("double") * 1000).cast("long").alias("t_spark_ms"),
    )


def main():
    spark = (
        SparkSession.builder.appName("traffic-stream")
        # Tek makine + az kavşak: varsayılan 200 parça yerine 4 parça yeterli (daha hızlı)
        .config("spark.sql.shuffle.partitions", os.getenv("SPARK_SHUFFLE_PARTITIONS", "4"))
        .getOrCreate()
    )
    spark.sparkContext.setLogLevel("WARN")

    metrics = compute_metrics(read_raw(spark))

    query = (
        metrics.drop("run_id", "max_t_produce_ms", "t_spark_ms")  # ekranda sığsın diye
        .writeStream.format("console")
        .option("truncate", "false")
        .outputMode("update")
        .trigger(processingTime="5 seconds")
        .start()
    )
    query.awaitTermination()


if __name__ == "__main__":
    main()