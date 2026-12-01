-- OPSIONAL: Row-Level Security (defense-in-depth).
-- Aplikasi sudah memfilter semua query dengan user_id. Jika Anda ingin Postgres ikut menegakkan isolasi,
-- buat role khusus aplikasi (BUKAN owner tabel), jalankan file ini, lalu set DB_RLS=true di .env.
-- Saat DB_RLS=true, app.core.db.user_tx() menjalankan: SET LOCAL app.user_id = '<uuid>' per transaksi.
--
--   CREATE ROLE depai_app LOGIN PASSWORD '...';
--   GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO depai_app;
--   GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO depai_app;

ALTER TABLE conversations  ENABLE ROW LEVEL SECURITY;
ALTER TABLE projects       ENABLE ROW LEVEL SECURITY;
ALTER TABLE uploaded_files ENABLE ROW LEVEL SECURITY;
ALTER TABLE provider_keys  ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS conv_owner ON conversations;
CREATE POLICY conv_owner ON conversations
  USING (current_setting('app.user_id', true) IS NULL OR user_id::text = current_setting('app.user_id', true));

DROP POLICY IF EXISTS proj_owner ON projects;
CREATE POLICY proj_owner ON projects
  USING (current_setting('app.user_id', true) IS NULL OR user_id::text = current_setting('app.user_id', true));

DROP POLICY IF EXISTS file_owner ON uploaded_files;
CREATE POLICY file_owner ON uploaded_files
  USING (current_setting('app.user_id', true) IS NULL OR user_id::text = current_setting('app.user_id', true));

DROP POLICY IF EXISTS key_owner ON provider_keys;
CREATE POLICY key_owner ON provider_keys
  USING (current_setting('app.user_id', true) IS NULL OR user_id::text = current_setting('app.user_id', true));
