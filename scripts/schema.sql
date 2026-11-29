SELECT t.relname AS table_name, a.attname AS column_name,
       format_type(a.atttypid, a.atttypmod) AS type,
       NOT a.attnotnull AS is_nullable,
       EXISTS (SELECT 1 FROM pg_index i WHERE i.indrelid=t.oid
               AND i.indisprimary AND a.attnum=ANY(i.indkey)) AS is_primary,
       COALESCE(obj_description(t.oid), '') AS table_description,
       COALESCE(col_description(t.oid, a.attnum), '') AS description
FROM pg_class t
JOIN pg_namespace n ON n.oid=t.relnamespace
JOIN pg_attribute a ON a.attrelid=t.oid
WHERE n.nspname='public' AND t.relkind='r'
  AND a.attnum>0 AND NOT a.attisdropped
ORDER BY t.relname, a.attnum
