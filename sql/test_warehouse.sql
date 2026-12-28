BEGIN;
DO $$
DECLARE
    fixture jsonb := '[{"nse_symbol":"DEMO","trading_date":"2026-02-02","record_status":"matched","nse_close_price":"101","yahoo_close_price":"101"}]';
    correction jsonb;
BEGIN
    IF EXISTS (SELECT FROM reconciliation.batch) THEN
        RAISE EXCEPTION 'Test requires a disposable empty schema';
    END IF;
    IF reconciliation.ingest('{}', fixture) <> 1 THEN RAISE EXCEPTION 'insert failed'; END IF;
    IF reconciliation.ingest('{}', fixture) <> 0 THEN RAISE EXCEPTION 'replay duplicated'; END IF;
    correction := jsonb_set(jsonb_set(fixture, '{0,nse_close_price}', '103'), '{0,record_status}', '"price_mismatch"');
    PERFORM reconciliation.ingest('{}', correction);
    PERFORM reconciliation.ingest('{}', fixture);
    IF (SELECT count(*) FROM reconciliation.observation) <> 2 OR
       (SELECT count(*) FROM reconciliation.current_observation) <> 1 OR
       (SELECT largest_close_gap FROM reconciliation.daily_quality) <> 2 THEN
        RAISE EXCEPTION 'revision history failed';
    END IF;
    BEGIN
        PERFORM reconciliation.ingest('{}', fixture || fixture);
        RAISE EXCEPTION 'duplicate key accepted';
    EXCEPTION WHEN unique_violation THEN NULL;
    END;
    IF (SELECT count(*) FROM reconciliation.batch) <> 2 THEN RAISE EXCEPTION 'partial batch'; END IF;
END;
$$;
ROLLBACK;
