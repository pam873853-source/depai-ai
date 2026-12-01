-- Seed registry model & pengaturan sistem default.
-- Model dasar bisa diubah admin dari Settings → AI Model Settings tanpa mengubah kode.

INSERT INTO model_configs (id, display_name, family, provider, base_model, description, system_prompt, max_tokens, supports_vision, sort_order) VALUES
 ('depai-v2.0', 'DEPAI V2.0', 'depai', 'anthropic', 'claude-opus-5-5',
  'Model utama DEPAI: system prompt, routing, dan tools DEPAI (file ops, ZIP editor, validator) di atas Claude Opus. Untuk project lengkap, debugging, dan pekerjaan panjang.',
  'depai-v2.0', 16000, TRUE, 10),
 ('depai-v2', 'DEPAI V2', 'depai', 'anthropic', 'claude-sonnet-5-5',
  'Varian DEPAI yang lebih cepat di atas Claude Sonnet. Cocok untuk chat harian, coding cepat, dan penjelasan.',
  'depai-v2', 8192, TRUE, 20),
 ('claude-opus-5-5', 'Claude Opus 5.5', 'external', 'anthropic', 'claude-opus-5-5',
  'Model Anthropic untuk agentic coding dan pekerjaan kompleks.', 'default', 16000, TRUE, 30),
 ('claude-sonnet-5-5', 'Claude Sonnet 5.5', 'external', 'anthropic', 'claude-sonnet-5-5',
  'Model Anthropic dengan kombinasi kecepatan dan kecerdasan terbaik.', 'default', 8192, TRUE, 31),
 ('deepseek-v4-pro', 'DeepSeek V4 Pro', 'external', 'deepseek', 'deepseek-v4-pro',
  'Model DeepSeek V4 Pro (OpenAI-compatible API).', 'default', 8192, FALSE, 40),
 ('deepseek-flash', 'DeepSeek Flash', 'external', 'deepseek', 'deepseek-flash',
  'Model DeepSeek V4.x Flash yang cepat dan hemat.', 'default', 8192, FALSE, 41),
 ('gpt-6.2-sol', 'ChatGPT · GPT-6.2 Sol', 'external', 'openai', 'gpt-6.2-sol',
  'Model OpenAI untuk coding, analisis, dan agent sehari-hari.', 'default', 16000, TRUE, 50),
 ('gpt-6.2-astra', 'ChatGPT · GPT-6.2 Astra', 'external', 'openai', 'gpt-6.2-astra',
  'Model OpenAI paling mampu untuk reasoning dan coding tersulit.', 'default', 16000, TRUE, 51)
ON CONFLICT (id) DO NOTHING;

INSERT INTO system_settings (key, value) VALUES
 ('limits', '{"daily_message_limit": 500, "rate_limit_per_minute": 30, "max_upload_mb": 50, "storage_quota_mb": 2048}'::jsonb),
 ('general', '{"allow_registration": true, "default_model": "depai-v2.0"}'::jsonb),
 ('security', '{"session_days": 14, "min_password_length": 8}'::jsonb)
ON CONFLICT (key) DO NOTHING;
