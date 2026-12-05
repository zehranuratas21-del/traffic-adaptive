-- Spark'ın her işlem turuna ait sistem metrikleri (işlenen kayıt/sn vb.)
CREATE TABLE IF NOT EXISTS traffic.stream_progress
(
    ts                     DateTime64(3),
    query_name             LowCardinality(String),
    batch_id               Int64,
    num_input_rows         Int64,
    input_rows_per_sec     Float64,
    processed_rows_per_sec Float64,
    batch_duration_ms      Int64
)
ENGINE = MergeTree
ORDER BY (query_name, ts);