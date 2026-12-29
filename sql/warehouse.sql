CREATE SCHEMA IF NOT EXISTS reconciliation;

CREATE TABLE IF NOT EXISTS reconciliation.batch (
    batch_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    fingerprint text NOT NULL UNIQUE,
    lineage jsonb NOT NULL,
    loaded_at timestamptz NOT NULL DEFAULT clock_timestamp()
);

CREATE TABLE IF NOT EXISTS reconciliation.observation (
    batch_id bigint REFERENCES reconciliation.batch,
    symbol text CHECK (btrim(symbol) <> ''),
    trading_date date,
    status text NOT NULL CHECK (status IN (
        'matched', 'price_mismatch', 'volume_mismatch', 'price_and_volume_mismatch',
        'missing_in_nse', 'missing_in_yahoo'
    )),
    nse_close numeric,
    yahoo_close numeric,
    evidence jsonb NOT NULL,
    PRIMARY KEY (symbol, trading_date, batch_id)
);

CREATE INDEX IF NOT EXISTS observation_batch ON reconciliation.observation (batch_id);

CREATE OR REPLACE FUNCTION reconciliation.ingest(meta jsonb, records jsonb)
RETURNS integer LANGUAGE plpgsql AS $$
DECLARE
    new_id bigint;
    written integer;
BEGIN
    IF jsonb_array_length(records) IS NULL OR jsonb_array_length(records) = 0 THEN
        RAISE EXCEPTION 'Empty batch';
    END IF;
    INSERT INTO reconciliation.batch (fingerprint, lineage)
    VALUES (encode(sha256(convert_to(jsonb_build_array(meta, records)::text, 'UTF8')), 'hex'), meta)
    ON CONFLICT (fingerprint) DO NOTHING RETURNING batch_id INTO new_id;
    IF new_id IS NULL THEN
        RETURN 0;
    END IF;
    INSERT INTO reconciliation.observation
        (batch_id, symbol, trading_date, status, nse_close, yahoo_close, evidence)
    SELECT new_id, row_data->>'nse_symbol', (row_data->>'trading_date')::date,
        row_data->>'record_status', nullif(row_data->>'nse_close_price','')::numeric,
        nullif(row_data->>'yahoo_close_price','')::numeric, row_data
    FROM jsonb_array_elements(records) AS row_data;
    GET DIAGNOSTICS written = ROW_COUNT;
    RETURN written;
END;
$$;

CREATE OR REPLACE VIEW reconciliation.current_observation AS
SELECT DISTINCT ON (symbol, trading_date) *
FROM reconciliation.observation
ORDER BY symbol, trading_date, batch_id DESC;

CREATE OR REPLACE VIEW reconciliation.daily_quality AS
SELECT trading_date, count(*) AS keys,
       count(*) FILTER (WHERE status <> 'matched') AS exceptions,
       round(100.0 * count(*) FILTER (WHERE status = 'matched') / count(*), 2) AS matched_pct,
       max(abs(nse_close - yahoo_close)) AS largest_close_gap
FROM reconciliation.current_observation GROUP BY trading_date;
