-- Karar servisi ve sumo_runner mesajlarının Kafka -> ClickHouse aktarımı.
-- Alanlar docs/interfaces.md ile aynıdır. Topic adları .env ile aynı olmalıdır.

-- ---------- signal.decisions -> signal_decisions ----------
CREATE TABLE IF NOT EXISTS traffic.kafka_decisions
(
    run_id           String,
    intersection_id  String,
    decided_at_ms    Int64,
    old_program      String,
    new_program      String,
    density_level    String,
    reason           String,
    t_produce_ref_ms Int64,
    t_decision_ms    Int64
)
ENGINE = Kafka
SETTINGS kafka_broker_list = 'kafka:9092',
         kafka_topic_list = 'signal.decisions',
         kafka_group_name = 'clickhouse_decisions',
         kafka_format = 'JSONEachRow',
         kafka_skip_broken_messages = 100;

CREATE MATERIALIZED VIEW IF NOT EXISTS traffic.mv_decisions TO traffic.signal_decisions AS
SELECT
    run_id, intersection_id,
    fromUnixTimestamp64Milli(decided_at_ms) AS decided_at,
    old_program, new_program, density_level, reason,
    t_produce_ref_ms, t_decision_ms
FROM traffic.kafka_decisions;

-- ---------- signal.applied -> signal_applied ----------
CREATE TABLE IF NOT EXISTS traffic.kafka_applied
(
    run_id           String,
    intersection_id  String,
    applied_at_ms    Int64,
    program          String,
    sim_time         Float64,
    t_produce_ref_ms Int64,
    t_decision_ms    Int64,
    t_applied_ms     Int64
)
ENGINE = Kafka
SETTINGS kafka_broker_list = 'kafka:9092',
         kafka_topic_list = 'signal.applied',
         kafka_group_name = 'clickhouse_applied',
         kafka_format = 'JSONEachRow',
         kafka_skip_broken_messages = 100;

CREATE MATERIALIZED VIEW IF NOT EXISTS traffic.mv_applied TO traffic.signal_applied AS
SELECT
    run_id, intersection_id,
    fromUnixTimestamp64Milli(applied_at_ms) AS applied_at,
    program, sim_time,
    t_produce_ref_ms, t_decision_ms, t_applied_ms
FROM traffic.kafka_applied;