-- Kafka -> ClickHouse otomatik aktarım.
-- Her topic için: (1) Kafka engine tablosu topic'i okur,
-- (2) materialized view okunan satırları kalıcı tabloya yazar.
-- NOT: Topic adları .env'deki TOPIC_* değerleriyle aynı olmalıdır.

-- ---------- traffic.raw -> raw_events ----------
CREATE TABLE IF NOT EXISTS traffic.kafka_raw
(
    run_id          String,
    scenario        String,
    mode            String,
    intersection_id String,
    sim_time        Float64,
    event_ts_ms     Int64,
    t_produce_ms    Int64,
    active_program  String,
    queue_m         Float64,
    halting         UInt32,
    mean_speed      Float64,
    occupancy       Float64,
    waiting_s       Float64,
    vehicle_count   UInt32
)
ENGINE = Kafka
SETTINGS kafka_broker_list = 'kafka:9092',
         kafka_topic_list = 'traffic.raw',
         kafka_group_name = 'clickhouse_raw',
         kafka_format = 'JSONEachRow',
         kafka_skip_broken_messages = 100;

CREATE MATERIALIZED VIEW IF NOT EXISTS traffic.mv_raw TO traffic.raw_events AS
SELECT
    run_id, scenario, mode, intersection_id, sim_time,
    fromUnixTimestamp64Milli(event_ts_ms) AS event_ts,
    t_produce_ms, active_program, queue_m, halting,
    mean_speed, occupancy, waiting_s, vehicle_count
FROM traffic.kafka_raw;

-- ---------- traffic.metrics -> intersection_metrics ----------
CREATE TABLE IF NOT EXISTS traffic.kafka_metrics
(
    run_id           String,
    intersection_id  String,
    window_start_ms  Int64,
    window_end_ms    Int64,
    avg_queue_m      Float64,
    max_queue_m      Float64,
    avg_waiting_s    Float64,
    avg_speed        Float64,
    avg_occupancy    Float64,
    vehicle_count    UInt32,
    record_count     UInt32,
    max_t_produce_ms Int64,
    t_spark_ms       Int64
)
ENGINE = Kafka
SETTINGS kafka_broker_list = 'kafka:9092',
         kafka_topic_list = 'traffic.metrics',
         kafka_group_name = 'clickhouse_metrics',
         kafka_format = 'JSONEachRow',
         kafka_skip_broken_messages = 100;

CREATE MATERIALIZED VIEW IF NOT EXISTS traffic.mv_metrics TO traffic.intersection_metrics AS
SELECT
    run_id, intersection_id,
    fromUnixTimestamp64Milli(window_start_ms) AS window_start,
    fromUnixTimestamp64Milli(window_end_ms)   AS window_end,
    avg_queue_m, max_queue_m, avg_waiting_s, avg_speed, avg_occupancy,
    vehicle_count, record_count, max_t_produce_ms, t_spark_ms
FROM traffic.kafka_metrics;

-- signal.decisions ve signal.applied için aynı yapı, Kişi 1'in mesaj şeması
-- kesinleşince eklenecek.