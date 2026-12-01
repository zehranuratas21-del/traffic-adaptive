-- Proje veritabanı tabloları. ClickHouse ilk kez açıldığında bir kez çalışır.
-- Veritabanı adı .env'deki CLICKHOUSE_DB ile aynı olmalıdır (traffic).

CREATE DATABASE IF NOT EXISTS traffic;

-- 1) Kavşaklardan gelen saniyelik ham ölçümler (traffic.raw)
CREATE TABLE IF NOT EXISTS traffic.raw_events
(
    run_id          String,
    scenario        LowCardinality(String),
    mode            LowCardinality(String),
    intersection_id LowCardinality(String),
    sim_time        Float64,
    event_ts        DateTime64(3),
    t_produce_ms    Int64,
    active_program  LowCardinality(String),
    queue_m         Float64,
    halting         UInt32,
    mean_speed      Float64,
    occupancy       Float64,
    waiting_s       Float64,
    vehicle_count   UInt32
)
ENGINE = MergeTree
ORDER BY (run_id, intersection_id, event_ts);

-- 2) Spark'ın pencere özetleri (traffic.metrics)
-- Spark aynı pencereyi güncelleyerek birden fazla kez gönderebilir;
-- ReplacingMergeTree aynı anahtarlı satırlardan sonuncuyu tutar.
CREATE TABLE IF NOT EXISTS traffic.intersection_metrics
(
    run_id           String,
    intersection_id  LowCardinality(String),
    window_start     DateTime64(3),
    window_end       DateTime64(3),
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
ENGINE = ReplacingMergeTree
ORDER BY (run_id, intersection_id, window_start);

-- 3) Karar servisinin plan değiştirme kararları (signal.decisions)
CREATE TABLE IF NOT EXISTS traffic.signal_decisions
(
    run_id           String,
    intersection_id  LowCardinality(String),
    decided_at       DateTime64(3),
    old_program      LowCardinality(String),
    new_program      LowCardinality(String),
    density_level    LowCardinality(String),
    reason           String,
    t_produce_ref_ms Int64,
    t_decision_ms    Int64
)
ENGINE = MergeTree
ORDER BY (run_id, intersection_id, decided_at);

-- 4) SUMO'da planın uygulandığı an (signal.applied) - gecikme ölçümü için
CREATE TABLE IF NOT EXISTS traffic.signal_applied
(
    run_id           String,
    intersection_id  LowCardinality(String),
    applied_at       DateTime64(3),
    program          LowCardinality(String),
    sim_time         Float64,
    t_produce_ref_ms Int64,
    t_decision_ms    Int64,
    t_applied_ms     Int64
)
ENGINE = MergeTree
ORDER BY (run_id, intersection_id, applied_at);