SELECT c.conrelid::regclass::text AS source_table, a.attname AS source_column,
       c.confrelid::regclass::text AS target_table, b.attname AS target_column
FROM pg_constraint c
JOIN LATERAL unnest(c.conkey, c.confkey) AS keys(source, target) ON TRUE
JOIN pg_attribute a ON a.attrelid=c.conrelid AND a.attnum=keys.source
JOIN pg_attribute b ON b.attrelid=c.confrelid AND b.attnum=keys.target
WHERE c.contype='f' AND c.connamespace='public'::regnamespace
ORDER BY 1,2
