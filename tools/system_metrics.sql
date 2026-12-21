-- Bir kosunun sistem metrikleri. Kullanim (PowerShell):
-- Get-Content -Raw tools/system_metrics.sql | docker exec -i clickhouse clickhouse-client --user traffic --password change_me --multiquery --param_run=<run_id>

-- 1) Veri surekliligi: kavsak basina ham mesaj sayisi
SELECT intersection_id, count() AS raw_messages
FROM traffic.raw_events
WHERE run_id = {run:String}
GROUP BY intersection_id ORDER BY intersection_id
FORMAT PrettyCompactMonoBlock;

-- 2) Spark pencereleri: her pencerede 10 kayit beklenir
SELECT count() AS windows, min(record_count) AS min_records, max(record_count) AS max_records,
       countIf(record_count < 10) AS incomplete_windows
FROM traffic.intersection_metrics FINAL
WHERE run_id = {run:String}
FORMAT PrettyCompactMonoBlock;

-- 3) Spark throughput (kosu suresince, veri iceren turlar)
SELECT count() AS batches,
       round(avg(input_rows_per_sec), 1) AS avg_in_per_s,
       round(avg(processed_rows_per_sec), 1) AS avg_processed_per_s,
       round(max(processed_rows_per_sec), 1) AS max_processed_per_s,
       round(quantile(0.5)(batch_duration_ms)) AS p50_batch_ms,
       round(quantile(0.95)(batch_duration_ms)) AS p95_batch_ms
FROM traffic.stream_progress
WHERE query_name = 'metrics_to_kafka' AND num_input_rows > 0
  AND ts BETWEEN (SELECT fromUnixTimestamp64Milli(toInt64(min(t_produce_ms))) FROM traffic.raw_events WHERE run_id = {run:String})
             AND (SELECT fromUnixTimestamp64Milli(toInt64(max(t_produce_ms))) + INTERVAL 30 SECOND FROM traffic.raw_events WHERE run_id = {run:String})
FORMAT PrettyCompactMonoBlock;

-- 4) Gecikme dokumu (saniye)
SELECT * FROM (
  SELECT '1 produce->spark' AS stage,
         round(quantile(0.5)(t_spark_ms - max_t_produce_ms) / 1000, 2) AS p50_s,
         round(quantile(0.95)(t_spark_ms - max_t_produce_ms) / 1000, 2) AS p95_s,
         round(max(t_spark_ms - max_t_produce_ms) / 1000, 2) AS max_s, count() AS n
  FROM traffic.intersection_metrics FINAL WHERE run_id = {run:String}
  UNION ALL
  SELECT '2 measure->decision', round(quantile(0.5)(t_decision_ms - t_produce_ref_ms) / 1000, 2),
         round(quantile(0.95)(t_decision_ms - t_produce_ref_ms) / 1000, 2),
         round(max(t_decision_ms - t_produce_ref_ms) / 1000, 2), count()
  FROM traffic.signal_decisions WHERE run_id = {run:String}
  UNION ALL
  SELECT '3 decision->applied', round(quantile(0.5)(t_applied_ms - t_decision_ms) / 1000, 2),
         round(quantile(0.95)(t_applied_ms - t_decision_ms) / 1000, 2),
         round(max(t_applied_ms - t_decision_ms) / 1000, 2), count()
  FROM traffic.signal_applied WHERE run_id = {run:String} AND t_applied_ms > 0
  UNION ALL
  SELECT '4 end-to-end', round(quantile(0.5)(t_applied_ms - t_produce_ref_ms) / 1000, 2),
         round(quantile(0.95)(t_applied_ms - t_produce_ref_ms) / 1000, 2),
         round(max(t_applied_ms - t_produce_ref_ms) / 1000, 2), count()
  FROM traffic.signal_applied WHERE run_id = {run:String} AND t_applied_ms > 0
) ORDER BY stage
FORMAT PrettyCompactMonoBlock;