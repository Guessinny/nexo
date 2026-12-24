-- Inicialización PostgreSQL + PostGIS para Nexo (Etapa 1)
-- Se ejecuta automáticamente al levantar el contenedor PostGIS por primera vez.

CREATE EXTENSION IF NOT EXISTS postgis;

-- Función auxiliar para purgar particiones diarias de raw_sightings mayores a N días (TTL = 30 días)
-- Se activará cuando raw_sightings use particionamiento RANGE(observed_at) en producción.
CREATE OR REPLACE FUNCTION drop_old_raw_partitions(retention_days INTEGER DEFAULT 30)
RETURNS INTEGER
LANGUAGE plpgsql
AS $$
DECLARE
    part_record RECORD;
    cutoff_date DATE := CURRENT_DATE - retention_days;
    dropped_count INTEGER := 0;
    part_date DATE;
BEGIN
    FOR part_record IN
        SELECT tablename
        FROM pg_tables
        WHERE schemaname = 'public'
          AND tablename ~ '^raw_sightings_[0-9]{8}$'
    LOOP
        part_date := TO_DATE(SUBSTRING(part_record.tablename FROM '([0-9]{8})$'), 'YYYYMMDD');
        IF part_date < cutoff_date THEN
            EXECUTE FORMAT('DROP TABLE IF EXISTS %I.%I;', 'public', part_record.tablename);
            dropped_count := dropped_count + 1;
        END IF;
    END LOOP;
    RETURN dropped_count;
END;
$$;
