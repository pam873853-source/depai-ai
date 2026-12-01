-- 003: OpenRouter sebagai provider. DEPAI V2 / V2.0 berjalan via OpenRouter sehingga
-- model dasarnya bisa diganti bebas (Claude, ChatGPT, DeepSeek, Gemini, Grok, Qwen, dll).
-- Idempotent: aman dijalankan ulang.

DO $$
DECLARE r RECORD;
BEGIN
  FOR r IN SELECT conrelid::regclass::text AS tbl, conname FROM pg_constraint
           WHERE contype = 'c' AND conrelid::regclass::text IN ('model_configs', 'provider_keys')
             AND pg_get_constraintdef(oid) ILIKE '%provider%'
  LOOP
    EXECUTE format('ALTER TABLE %s DROP CONSTRAINT %I', r.tbl, r.conname);
  END LOOP;
END $$;

ALTER TABLE model_configs ADD CONSTRAINT model_configs_provider_check
  CHECK (provider IN ('anthropic','openai','deepseek','openrouter'));
ALTER TABLE provider_keys ADD CONSTRAINT provider_keys_provider_check
  CHECK (provider IN ('anthropic','openai','deepseek','openrouter'));

-- Catat model dasar yang benar-benar dipakai pada tiap request.
ALTER TABLE usage_logs ADD COLUMN IF NOT EXISTS base_model TEXT;

UPDATE model_configs SET provider = 'openrouter', base_model = 'anthropic/claude-opus-5.5',
  description = 'Model DEPAI paling cerdas untuk tugas kompleks: coding besar, edit project ZIP, analisis mendalam. Berjalan via OpenRouter — model dasar bisa diganti (default Claude Opus 5.5).',
  updated_at = now()
WHERE id = 'depai-v2.0' AND provider <> 'openrouter';

UPDATE model_configs SET provider = 'openrouter', base_model = 'anthropic/claude-sonnet-5.5',
  description = 'Model DEPAI cepat dan seimbang untuk chat harian, coding, dan dokumen. Berjalan via OpenRouter — model dasar bisa diganti (default Claude Sonnet 5.5).',
  updated_at = now()
WHERE id = 'depai-v2' AND provider <> 'openrouter';
