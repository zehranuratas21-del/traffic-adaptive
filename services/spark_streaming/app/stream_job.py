"""Spark Structured Streaming işi (1. sürüm).

Şimdilik sadece traffic.raw topic'ini okur, JSON'u çözer ve sonucu
ekrana (console) yazar. Pencere hesapları bir sonraki adımda eklenecek.
"""
import os

from pyspark.sql import SparkSession
from pyspark.sql.functions import col, from_json
from pyspark.sql.types import (
    DoubleType, IntegerType, LongType, StringType, StructField, StructType,
)

BOOTSTRAP = os.getenv("KAFKA_BOOTSTRAP", "kafka:9092")
TOPIC_RAW = os.getenv("TOPIC_RAW", "traffic.raw")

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


def main():
    spark = SparkSession.builder.appName("traffic-stream").getOrCreate()
    spark.sparkContext.setLogLevel("WARN")

    raw = (
        spark.readStream.format("kafka")
        .option("kafka.bootstrap.servers", BOOTSTRAP)
        .option("subscribe", TOPIC_RAW)
        .option("startingOffsets", "latest")
        .load()
    )

    parsed = raw.select(
        from_json(col("value").cast("string"), RAW_SCHEMA).alias("r")
    ).select("r.*")

    query = (
        parsed.select("intersection_id", "sim_time", "queue_m", "mean_speed", "occupancy")
        .writeStream.format("console")
        .option("truncate", "false")
        .outputMode("append")
        .trigger(processingTime="5 seconds")
        .start()
    )
    query.awaitTermination()


if __name__ == "__main__":
    main()