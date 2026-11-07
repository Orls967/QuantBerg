DO $$
DECLARE r record;
BEGIN
  FOR r IN SELECT table_name, column_name FROM information_schema.columns
           WHERE table_schema = 'ops' AND is_identity = 'YES' LOOP
    EXECUTE format('SELECT setval(pg_get_serial_sequence(%L, %L), COALESCE((SELECT max(%I) FROM ops.%I), 0) + 1, false)',
                   'ops.' || r.table_name, r.column_name, r.column_name, r.table_name);
  END LOOP;
END $$;
