/* DEPAI AI — Settings: General, Model, Provider, API, Database, Storage, Limits, Security, Appearance, About */
(function () {
  const { I, esc, $, $$, h, toast } = UI;
  const TABS = [
    ['general', 'General', I.user], ['models', 'AI Model Settings', I.cpu], ['providers', 'Provider Settings', I.key], ['api', 'API Configuration', I.code],
    ['database', 'Database Status', I.db], ['storage', 'Storage Settings', I.hdd], ['limits', 'Usage Limits', I.gauge], ['security', 'Security Settings', I.shield],
    ['appearance', 'Appearance', I.palette], ['about', 'About DEPAI', I.info],
  ];
  const PLOGO = { openrouter: 'OR', anthropic: 'A', openai: 'O', deepseek: 'D' };

  function mount(view, tab = 'general') {
    if (!TABS.some((t) => t[0] === tab)) tab = 'general';
    view.innerHTML = `<div class="page">${Pages.head('Settings', 'Kelola akun, model, API key provider, dan sistem.')}
      <div class="settings-layout"><nav class="settings-nav">${TABS.map(([id, l, ic]) => `<a class="nav-item ${id === tab ? 'active' : ''}" href="#/settings/${id}">${ic}<span>${l}</span></a>`).join('')}</nav>
      <section class="s-body" style="min-width:0"></section></div></div>`;
    const body = $('.s-body', view);
    ({ general, models, providers, api, database, storage, limits, security, appearance, about })[tab](body);
  }

  const section = (title, desc, inner = '') => `<div class="card" style="margin-bottom:16px"><h3>${title}</h3>${desc ? `<p class="muted small" style="margin:0 0 14px">${desc}</p>` : ''}${inner}</div>`;

  /* ---- General ---- */
  function general(b) {
    const u = App.user;
    b.innerHTML = section('Profil', 'Nama ini dipakai untuk sapaan personal di layar chat.', `<form data-f="profile">
        <div class="field"><label class="label">Nama</label><input class="input" name="name" value="${esc(u.name)}" maxlength="80" required></div>
        <div class="field"><label class="label">Email</label><input class="input" name="email" type="email" value="${esc(u.email)}" required></div>
        <div class="row"><button class="btn primary">Simpan profil</button><span class="muted small">Role: ${esc(u.role)} · terdaftar ${UI.fmtDate(u.created_at)}</span></div></form>`) +
      section('Preferensi', '', `<form data-f="prefs"><div class="field"><label class="label">Bahasa antarmuka & jawaban default</label>
        <select class="select" name="language"><option value="id">Bahasa Indonesia</option><option value="en">English</option></select>
        <div class="help">DEPAI otomatis menjawab dalam bahasa yang Anda gunakan; ini menjadi default untuk input suara.</div></div>
        <div class="field"><label class="label">Model default untuk chat baru</label>${Pages.modelSelect(App.defaultModel(), 'default_model')}</div>
        <div class="field"><label class="switch"><input type="checkbox" name="send_enter" ${App.pref('send_on_enter', true) ? 'checked' : ''}> Enter untuk mengirim (Shift+Enter baris baru)</label></div>
        <button class="btn primary">Simpan preferensi</button></form>`);
    const pf = $('[data-f="profile"]', b), pr = $('[data-f="prefs"]', b);
    pr.language.value = App.settings.language || 'id';
    pf.onsubmit = async (e) => {
      e.preventDefault();
      try { const r = await API.patch('/api/auth/profile', { name: pf.name.value.trim(), email: pf.email.value.trim() }); App.user = r.user; App.renderUserChip(); toast('Profil diperbarui'); }
      catch (er) { toast(er.message, 'err'); }
    };
    pr.onsubmit = async (e) => {
      e.preventDefault();
      try {
        const r = await API.patch('/api/settings', { language: pr.language.value, default_model: pr.default_model.value, preferences: { ...(App.settings.preferences || {}), send_on_enter: pr.send_enter.checked } });
        App.settings = r.settings; toast('Preferensi disimpan');
      } catch (er) { toast(er.message, 'err'); }
    };
  }

  /* ---- AI Model Settings ---- */
  async function models(b) {
    await App.loadModels();
    const admin = App.user.role === 'admin';
    b.innerHTML = section('Model default', 'Dipakai untuk chat baru, Project Builder, dan Scraper Studio.', `<div class="row"><div style="flex:1">${Pages.modelSelect(App.defaultModel(), 'dm')}</div><button class="btn primary" data-a="dm">Simpan</button></div>`) +
      section('Registry model', admin ? 'Sebagai admin Anda dapat mengubah model dasar (base model ID), batas token, temperature, dan mengaktifkan/menonaktifkan model tanpa mengubah kode.' : 'Konfigurasi model dikelola oleh admin.',
        `<div class="table-wrap"><table class="table"><thead><tr><th>Model</th><th class="hide-sm">Provider · base model</th><th class="hide-sm">Max token</th><th>Status</th><th></th></tr></thead><tbody>
        ${App.models.map((m) => `<tr><td><b>${esc(m.display_name)}</b><div class="muted small mono">${esc(m.id)}</div></td><td class="hide-sm small">${esc(m.provider_label)}<div class="mono muted">${esc(m.base_model)}</div>${m.switchable ? `<div class="muted">${m.base_source === 'user' ? 'pilihan Anda' : 'default'} · default: <span class="mono">${esc(m.default_base_model)}</span></div>` : ''}</td>
          <td class="hide-sm small">${UI.fmtNum(m.max_tokens)}</td><td><span class="badge"><span class="dot ${m.availability}"></span>${m.enabled ? esc(m.availability) : 'nonaktif'}</span></td>
          <td><div class="row" style="gap:6px;flex-wrap:nowrap">${m.switchable ? `<button class="btn sm primary" data-base="${esc(m.id)}" title="Ganti model dasar via OpenRouter">${I.cpu} Ganti model dasar</button>` : ''}${admin ? `<button class="btn sm" data-edit="${esc(m.id)}">${I.edit} Edit</button>` : ''}</div></td></tr>`).join('')}</tbody></table></div>`);
    $('[data-a="dm"]', b).onclick = async () => { try { const r = await API.patch('/api/settings', { default_model: $('[name=dm]', b).value }); App.settings = r.settings; toast('Model default disimpan'); } catch (e) { toast(e.message, 'err'); } };
    $$('[data-base]', b).forEach((btn) => (btn.onclick = () => BasePicker.open(btn.dataset.base, { onDone: () => models(b) })));
    $$('[data-edit]', b).forEach((btn) => (btn.onclick = () => editModel(App.modelById(btn.dataset.edit), () => models(b))));
  }

  function editModel(m, done) {
    const body = h(`<form><div class="field"><label class="label">Nama tampilan</label><input class="input" name="display_name" value="${esc(m.display_name)}" maxlength="80"></div>
      <div class="field"><label class="label">${m.switchable ? 'Model dasar default untuk semua user (OpenRouter)' : `Base model ID di provider (${esc(m.provider_label)})`}</label><input class="input mono" name="base_model" value="${esc(m.default_base_model || m.base_model)}" maxlength="160"><div class="help">${m.switchable ? 'Model ID OpenRouter, mis. anthropic/claude-opus-5.5, openai/gpt-6.2-sol, deepseek/deepseek-v4-pro-0813. Divalidasi ke katalog OpenRouter. User tetap bisa memilih model dasarnya sendiri.' : 'Harus berupa model ID yang valid di API provider, mis. claude-opus-5-5, gpt-6.2-sol, deepseek-v4-pro.'}</div></div>
      <div class="field"><label class="label">Deskripsi</label><textarea class="textarea" name="description" maxlength="1000">${esc(m.description)}</textarea></div>
      <div class="grid" style="grid-template-columns:1fr 1fr;gap:12px"><div class="field"><label class="label">Max output token</label><input class="input" name="max_tokens" type="number" min="256" max="128000" value="${m.max_tokens}"></div>
      <div class="field"><label class="label">Temperature (kosong = default provider)</label><input class="input" name="temperature" type="number" min="0" max="2" step="0.05" value="${m.temperature ?? ''}"></div></div>
      <div class="row wrap" style="gap:18px"><label class="switch"><input type="checkbox" name="enabled" ${m.enabled ? 'checked' : ''}> Aktif</label><label class="switch"><input type="checkbox" name="supports_vision" ${m.supports_vision ? 'checked' : ''}> Mendukung gambar (vision)</label></div></form>`);
    const foot = h(`<div class="row"><button class="btn primary">Simpan</button></div>`);
    const md = UI.modal({ title: `Edit ${m.display_name}`, body, foot });
    $('button', foot).onclick = async () => {
      const f = body; const t = f.temperature.value;
      try {
        await API.patch(`/api/models/${m.id}`, { display_name: f.display_name.value, base_model: f.base_model.value.trim(), description: f.description.value, max_tokens: +f.max_tokens.value,
          temperature: t === '' ? null : +t, clear_temperature: t === '', enabled: f.enabled.checked, supports_vision: f.supports_vision.checked });
        toast('Model diperbarui'); md.close(); await App.loadModels(); done();
      } catch (e) { toast(e.message, 'err'); }
    };
  }

  /* ---- Provider Settings ---- */
  async function providers(b) {
    b.innerHTML = `<div class="status-line"><span class="spinner"></span> Memuat status provider…</div>`;
    let ps;
    try { ps = (await API.get('/api/providers')).providers; } catch (e) { b.innerHTML = `<div class="notice err">${esc(e.message)}</div>`; return; }
    b.innerHTML = `<div class="notice">API key dienkripsi (AES-256-GCM dengan master key server) sebelum disimpan di database, tidak pernah dikirim kembali ke browser, dan hanya ditampilkan dalam bentuk tersamar. Semua request AI diproksikan lewat backend.</div>`;
    const MODELS = (p) => App.models.filter((m) => m.provider === p).map((m) => m.display_name).join(', ');
    for (const [id, p] of Object.entries(ps)) {
      const st = p.configured ? (p.status === 'ok' ? ['ok', 'Terhubung'] : p.status === 'error' ? ['err', 'Error'] : ['warn', 'Belum dites']) : ['', 'Belum dikonfigurasi'];
      const c = h(`<div class="card prov-card" style="margin-bottom:14px">
        <div class="prov-head"><div class="prov-logo">${PLOGO[id] || '?'}</div><div style="flex:1;min-width:0"><h3 style="margin:0">${esc(p.label)}</h3><div class="muted small">Model: ${esc(MODELS(id) || '—')}</div>${p.note ? `<div class="small" style="color:var(--accent);margin-top:2px">${esc(p.note)}</div>` : ''}</div>
          <span class="badge ${st[0]}"><span class="dot ${p.configured ? p.status : 'missing'}"></span>${st[1]}</span></div>
        <div class="kv small"><span class="k">API key</span><span class="mono">${p.configured ? esc(p.key_hint) : '—'} ${p.source === 'server' ? '<span class="badge info">key server</span>' : ''}</span>
          <span class="k">Terakhir dites</span><span>${p.last_tested_at ? UI.fmtDate(p.last_tested_at) : '—'}</span>
          ${p.last_error ? `<span class="k">Error terakhir</span><span style="color:var(--err)">${esc(p.last_error)}</span>` : ''}</div>
        <form class="row wrap"><input class="input mono" type="password" name="key" autocomplete="off" placeholder="${p.configured && p.source === 'user' ? 'Ganti API key…' : 'Tempel API key ' + esc(p.label)}" style="flex:1;min-width:220px">
          <button class="btn primary" type="submit">${p.configured && p.source === 'user' ? 'Perbarui' : 'Simpan'} & tes</button></form>
        <div class="row wrap"><button class="btn sm" data-a="test" ${p.configured ? '' : 'disabled'}>${I.zap} Tes koneksi</button>
          ${p.source === 'user' ? `<button class="btn sm danger" data-a="rm">${I.trash} Hapus key</button>` : ''}
          <span class="spacer"></span><a class="small" href="${esc(p.docs)}" target="_blank" rel="noopener">Dapatkan API key ↗</a></div>
        <div class="res small"></div></div>`);
      const res = $('.res', c);
      $('form', c).onsubmit = async (e) => {
        e.preventDefault(); const key = e.target.key.value.trim(); if (key.length < 8) return toast('API key terlalu pendek', 'err');
        const btn = $('button[type=submit]', c); btn.disabled = true; btn.innerHTML = '<span class="spinner"></span> Menyimpan & menguji…';
        try {
          const r = await API.put(`/api/providers/${id}`, { api_key: key });
          e.target.key.value = '';
          toast(r.test.ok ? `${p.label}: key tersimpan & koneksi OK` : `${p.label}: key tersimpan, tetapi tes gagal — ${r.test.message}`, r.test.ok ? 'ok' : 'err', 6000);
          await App.loadModels(); providers(b);
        } catch (er) { toast(er.message, 'err'); btn.disabled = false; btn.textContent = 'Simpan & tes'; }
      };
      $('[data-a="test"]', c).onclick = async (e) => {
        const btn = e.currentTarget; btn.disabled = true; res.innerHTML = '<span class="spinner"></span> Menguji koneksi ke API provider…';
        try {
          const r = await API.post(`/api/providers/${id}/test`);
          res.innerHTML = r.ok ? `<span style="color:var(--ok)">✓ ${esc(r.message)}</span>${r.models?.length ? `<div class="muted">Model tersedia: ${esc(r.models.slice(0, 12).join(', '))}${r.models.length > 12 ? '…' : ''}</div>` : ''}` : `<span style="color:var(--err)">✕ ${esc(r.message)}</span>`;
          await App.loadModels();
        } catch (er) { res.innerHTML = `<span style="color:var(--err)">${esc(er.message)}</span>`; }
        btn.disabled = false;
      };
      const rm = $('[data-a="rm"]', c);
      if (rm) rm.onclick = async () => {
        if (!(await UI.confirmBox('Hapus API key?', `Key ${p.label} akan dihapus. Model yang memakai provider ini tidak dapat digunakan sampai key baru ditambahkan.`))) return;
        try { await API.del(`/api/providers/${id}`); toast('API key dihapus'); await App.loadModels(); providers(b); } catch (er) { toast(er.message, 'err'); }
      };
      b.appendChild(c);
    }
  }

  /* ---- API Configuration ---- */
  function api(b) {
    const origin = location.origin;
    b.innerHTML = section('Endpoint backend', 'Frontend berkomunikasi dengan backend FastAPI melalui REST + Server-Sent Events.', `<div class="kv small">
        <span class="k">Base URL</span><span class="mono">${esc(origin)}/api</span>
        <span class="k">Dokumentasi interaktif</span><span><a href="/api/docs" target="_blank" rel="noopener">${esc(origin)}/api/docs ↗</a> (OpenAPI/Swagger)</span>
        <span class="k">Streaming chat</span><span class="mono">POST /api/chat/stream</span><span class="k">Upload</span><span class="mono">POST /api/files/upload</span>
        <span class="k">Export ZIP</span><span class="mono">GET /api/projects/{id}/export</span><span class="k">Autentikasi</span><span>Cookie sesi HttpOnly + header <span class="mono">x-csrf-token</span></span></div>`) +
      section('Routing model', 'Setiap model dirutekan backend ke API provider resmi. DEPAI V2 / V2.0 berjalan via OpenRouter — model dasarnya bisa diganti tiap user di AI Model Settings atau langsung dari pemilih model di chat.', `<div class="table-wrap"><table class="table"><thead><tr><th>Model DEPAI</th><th>Provider</th><th>Base model</th></tr></thead><tbody>
        ${App.models.map((m) => `<tr><td>${esc(m.display_name)}</td><td>${esc(m.provider_label)}</td><td class="mono small">${esc(m.base_model)}</td></tr>`).join('')}</tbody></table></div>`) +
      section('Keamanan API key', '', `<ul class="small" style="margin:0;padding-left:18px;color:var(--fg-2)"><li>Key per pengguna disimpan terenkripsi AES-256-GCM (kunci diturunkan dari <span class="mono">DEPAI_MASTER_KEY</span> via HKDF).</li>
        <li>Key tidak pernah dikirim ke frontend dan disamarkan di log.</li><li>Admin dapat menyediakan key server lewat variabel lingkungan (<span class="mono">ANTHROPIC_API_KEY</span>, <span class="mono">OPENAI_API_KEY</span>, <span class="mono">DEEPSEEK_API_KEY</span>) bila <span class="mono">ALLOW_SERVER_KEYS=true</span>.</li>
        <li>Rate limiting per pengguna untuk chat, upload, dan pengujian key.</li></ul>`);
  }

  /* ---- Database / Storage / Limits ---- */
  async function sys() { return API.get('/api/system/status'); }

  async function database(b) {
    b.innerHTML = `<div class="status-line"><span class="spinner"></span> Memeriksa database…</div>`;
    const draw = async () => {
      let s; try { s = await sys(); } catch (e) { b.innerHTML = `<div class="notice err">${esc(e.message)}</div>`; return; }
      const d = s.database, w = s.worker;
      b.innerHTML = section(`Database PostgreSQL <span class="badge ${d.ok ? 'ok' : 'err'}" style="margin-left:6px"><span class="dot ${d.ok ? 'ok' : 'err'}"></span>${d.ok ? 'Terhubung' : 'Terputus'}</span>`, 'Diperiksa secara real-time saat halaman dibuka.',
        d.ok ? `<div class="kv small"><span class="k">Host</span><span class="mono">${esc(d.host || '-')}</span><span class="k">Versi server</span><span>${esc(d.server_version)}</span>
          <span class="k">Latensi query</span><span>${d.latency_ms} ms</span><span class="k">Migrasi terakhir</span><span class="mono">${esc(d.migration)}</span>
          <span class="k">Ukuran database</span><span>${UI.fmtBytes(d.db_size_bytes)}</span><span class="k">Connection pool</span><span>${d.pool_size} koneksi (${d.pool_idle} idle)</span></div>`
          : `<div class="notice err">${esc(d.error)}</div>`) +
        section('Worker pemrosesan', 'Job ZIP/AI berat dijalankan worker terpisah (embedded atau proses sendiri).', `<div class="kv small">
          <span class="k">Mode</span><span>${esc(w.mode || '-')}</span><span class="k">Status</span><span>${w.alive ? '<span class="badge ok">aktif</span>' : '<span class="badge warn">tidak terdeteksi di proses ini</span>'}</span>
          <span class="k">Antre / berjalan</span><span>${w.queued} / ${w.running}</span>${w.last_beat ? `<span class="k">Heartbeat</span><span>${UI.timeAgo(w.last_beat)}</span>` : ''}</div>`) +
        `<button class="btn" data-a="r">${I.refresh} Periksa ulang</button>`;
      $('[data-a="r"]', b).onclick = draw;
    };
    draw();
  }

  async function storage(b) {
    let s; try { s = await sys(); } catch (e) { b.innerHTML = `<div class="notice err">${esc(e.message)}</div>`; return; }
    const quota = (s.limits.storage_quota_mb || 0) * 1048576, used = s.storage.user_used;
    const pct = quota ? Math.min(100, (used / quota) * 100) : 0;
    b.innerHTML = section('Penyimpanan Anda', 'Upload, workspace project, snapshot versi, dan hasil export.', `<div class="row" style="margin-bottom:8px"><b style="font-size:22px">${UI.fmtBytes(used)}</b><span class="muted">dari ${quota ? UI.fmtBytes(quota) : '∞'}</span></div>
        <div class="progress"><span style="width:${pct}%"></span></div><div class="row" style="margin-top:14px"><a class="btn" href="#/files">${I.files} File Library</a><a class="btn" href="#/projects">${I.folder} Projects</a></div>`) +
      section('Server', '', `<div class="kv small"><span class="k">Disk tersedia</span><span>${UI.fmtBytes(s.storage.disk_free)} dari ${UI.fmtBytes(s.storage.disk_total)}</span>
        ${s.storage.dir ? `<span class="k">Direktori storage</span><span class="mono">${esc(s.storage.dir)}</span>` : ''}
        <span class="k">Validator sintaks</span><span>Python ✓ · JSON ✓ · Node ${s.tools.node_check ? '✓' : '—'} · PHP ${s.tools.php_lint ? '✓' : '—'} · Bash ${s.tools.bash_check ? '✓' : '—'}</span>
        <span class="k">Sandbox Docker</span><span>${s.tools.sandbox_docker ? '<span class="badge ok">aktif</span>' : '<span class="badge">nonaktif</span> — test runtime tidak dijalankan'}</span>
        <span class="k">Isolasi ZIP</span><span>Ekstraksi aman (anti ZIP Slip & ZIP bomb), tidak ada file yang dieksekusi otomatis.</span></div>`);
  }

  async function limits(b) {
    const admin = App.user.role === 'admin';
    let st, adm;
    try { st = await API.get('/api/settings'); if (admin) adm = (await API.get('/api/admin/settings')).settings; } catch (e) { b.innerHTML = `<div class="notice err">${esc(e.message)}</div>`; return; }
    const L = st.limits || {};
    const pct = L.daily_message_limit ? Math.min(100, (st.usage_today / L.daily_message_limit) * 100) : 0;
    b.innerHTML = section('Penggunaan hari ini', '', `<div class="row" style="margin-bottom:8px"><b style="font-size:22px">${st.usage_today}</b><span class="muted">dari ${L.daily_message_limit} pesan AI per hari</span></div><div class="progress"><span style="width:${pct}%"></span></div>
      <div class="kv small" style="margin-top:14px"><span class="k">Rate limit</span><span>${L.rate_limit_per_minute} request / menit</span><span class="k">Ukuran upload maks</span><span>${L.max_upload_mb} MB per file (maks 10 file)</span><span class="k">Kuota penyimpanan</span><span>${L.storage_quota_mb} MB</span></div>`);
    if (!admin) return;
    const g = adm.general || {}, s = adm.security || {}, l = adm.limits || {};
    const f = h(`<form>${section('Batas sistem (admin)', 'Berlaku untuk semua pengguna.', `<div class="grid" style="grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:12px">
      <div class="field"><label class="label">Pesan AI per hari</label><input class="input" type="number" name="daily_message_limit" min="1" value="${l.daily_message_limit}"></div>
      <div class="field"><label class="label">Request per menit</label><input class="input" type="number" name="rate_limit_per_minute" min="1" value="${l.rate_limit_per_minute}"></div>
      <div class="field"><label class="label">Upload maks (MB)</label><input class="input" type="number" name="max_upload_mb" min="1" value="${l.max_upload_mb}"></div>
      <div class="field"><label class="label">Kuota storage (MB)</label><input class="input" type="number" name="storage_quota_mb" min="1" value="${l.storage_quota_mb}"></div>
      <div class="field"><label class="label">Durasi sesi (hari)</label><input class="input" type="number" name="session_days" min="1" value="${s.session_days}"></div>
      <div class="field"><label class="label">Panjang password minimal</label><input class="input" type="number" name="min_password_length" min="6" value="${s.min_password_length}"></div></div>
      <label class="switch" style="margin-bottom:14px"><input type="checkbox" name="allow_registration" ${g.allow_registration ? 'checked' : ''}> Izinkan pendaftaran pengguna baru</label><div><button class="btn primary">Simpan pengaturan sistem</button></div>`)}</form>`);
    f.onsubmit = async (e) => {
      e.preventDefault(); const n = (k) => parseInt(f[k].value, 10);
      try {
        await API.patch('/api/admin/settings', { limits: { daily_message_limit: n('daily_message_limit'), rate_limit_per_minute: n('rate_limit_per_minute'), max_upload_mb: n('max_upload_mb'), storage_quota_mb: n('storage_quota_mb') },
          security: { session_days: n('session_days'), min_password_length: n('min_password_length') }, general: { allow_registration: f.allow_registration.checked } });
        toast('Pengaturan sistem disimpan'); App.loadLimits(); limits(b);
      } catch (er) { toast(er.message, 'err'); }
    };
    b.appendChild(f);
    const uw = h(`<div>${section('Pengguna (admin)', '', '<div class="users"><span class="spinner"></span></div>')}</div>`);
    b.appendChild(uw);
    try {
      const { users } = await API.get('/api/admin/users');
      $('.users', uw).innerHTML = `<div class="table-wrap"><table class="table"><thead><tr><th>Pengguna</th><th>Role</th><th class="hide-sm">Chat</th><th>Status</th></tr></thead><tbody>${users.map((u) => `<tr data-id="${u.id}"><td>${esc(u.name)}<div class="muted small">${esc(u.email)}</div></td>
        <td>${u.id === App.user.id ? esc(u.role) : `<select class="select" style="height:32px;width:auto" data-k="role"><option ${u.role === 'user' ? 'selected' : ''}>user</option><option ${u.role === 'admin' ? 'selected' : ''}>admin</option></select>`}</td>
        <td class="hide-sm">${u.conversations}</td><td>${u.id === App.user.id ? '<span class="badge ok">Anda</span>' : `<label class="switch"><input type="checkbox" data-k="active" ${u.is_active ? 'checked' : ''}> aktif</label>`}</td></tr>`).join('')}</tbody></table></div>`;
      $$('[data-k]', uw).forEach((el) => (el.onchange = async () => {
        const id = el.closest('tr').dataset.id;
        try { await API.patch(`/api/admin/users/${id}`, el.dataset.k === 'role' ? { role: el.value } : { is_active: el.checked }); toast('Pengguna diperbarui'); } catch (e) { toast(e.message, 'err'); }
      }));
    } catch (e) { $('.users', uw).innerHTML = `<div class="notice err">${esc(e.message)}</div>`; }
  }

  /* ---- Security ---- */
  async function security(b) {
    b.innerHTML = section('Ganti password', 'Password di-hash dengan Argon2id. Mengganti password akan mengeluarkan semua sesi lain.', `<form data-f="pw">
        <div class="field"><label class="label">Password saat ini</label><input class="input" type="password" name="current_password" autocomplete="current-password" required></div>
        <div class="field"><label class="label">Password baru</label><input class="input" type="password" name="new_password" autocomplete="new-password" required minlength="8"></div>
        <button class="btn primary">Ganti password</button></form>`) + section('Sesi aktif', 'Perangkat yang sedang login ke akun Anda.', '<div class="sess"><span class="spinner"></span></div>') +
      section('Log aktivitas', '100 aktivitas keamanan & penggunaan terakhir.', '<div class="act"><span class="spinner"></span></div>');
    const pw = $('[data-f="pw"]', b);
    pw.onsubmit = async (e) => {
      e.preventDefault();
      try { await API.post('/api/auth/change-password', { current_password: pw.current_password.value, new_password: pw.new_password.value }); pw.reset(); toast('Password diganti'); security(b); }
      catch (er) { toast(er.message, 'err'); }
    };
    try {
      const { sessions } = await API.get('/api/auth/sessions');
      $('.sess', b).innerHTML = sessions.map((s) => `<div class="row" style="padding:10px 0;border-bottom:1px solid var(--line)"><div style="flex:1;min-width:0"><div class="small" style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${esc(s.user_agent || 'Perangkat tidak dikenal')}</div>
        <div class="muted small">${esc(s.ip || '-')} · aktif ${UI.timeAgo(s.last_seen_at)} · berakhir ${UI.fmtDate(s.expires_at)}</div></div>${s.current ? '<span class="badge ok">sesi ini</span>' : `<button class="btn sm danger" data-s="${esc(s.id)}">Keluarkan</button>`}</div>`).join('');
      $$('[data-s]', b).forEach((x) => (x.onclick = async () => { try { await API.del(`/api/auth/sessions/${x.dataset.s}`); toast('Sesi dikeluarkan'); x.closest('.row').remove(); } catch (e) { toast(e.message, 'err'); } }));
    } catch (e) { $('.sess', b).innerHTML = `<div class="notice err">${esc(e.message)}</div>`; }
    try {
      const { activity } = await API.get('/api/activity');
      $('.act', b).innerHTML = activity.length ? `<div style="max-height:360px;overflow:auto">${activity.map((a) => `<div class="row small" style="padding:6px 0;border-bottom:1px solid var(--line)"><span class="mono" style="flex:1">${esc(a.action)}</span><span class="muted hide-sm">${esc(a.ip || '')}</span><span class="muted">${UI.fmtDate(a.created_at)}</span></div>`).join('')}</div>` : '<div class="muted small">Belum ada aktivitas.</div>';
    } catch (e) { $('.act', b).innerHTML = `<div class="notice err">${esc(e.message)}</div>`; }
  }

  /* ---- Appearance ---- */
  function appearance(b) {
    const cur = localStorage.getItem('depai-theme') || App.settings.theme || 'dark';
    const opt = (v, l, ic) => `<button class="card hover ${cur === v ? 'sel' : ''}" data-t="${v}" style="text-align:left;${cur === v ? 'border-color:var(--fg)' : ''}"><div class="ti" style="margin-bottom:8px">${ic}</div><b>${l}</b></button>`;
    b.innerHTML = section('Tema', 'Disimpan di akun Anda dan di perangkat ini.', `<div class="grid" style="grid-template-columns:repeat(3,1fr);gap:12px">${opt('dark', 'Gelap', I.moon)}${opt('light', 'Terang', I.sun)}${opt('system', 'Ikuti sistem', I.cpu)}</div>`) +
      section('Gerakan', '', `<label class="switch"><input type="checkbox" name="reduce" ${App.pref('reduce_motion', false) ? 'checked' : ''}> Kurangi animasi</label>`);
    $$('[data-t]', b).forEach((x) => (x.onclick = async () => { App.applyTheme(x.dataset.t, true); appearance(b); }));
    $('[name=reduce]', b).onchange = async (e) => {
      document.documentElement.classList.toggle('reduce-motion', e.target.checked);
      try { const r = await API.patch('/api/settings', { preferences: { ...(App.settings.preferences || {}), reduce_motion: e.target.checked } }); App.settings = r.settings; } catch {}
    };
  }

  /* ---- About ---- */
  async function about(b) {
    let s = null; try { s = await sys(); } catch {}
    b.innerHTML = `<div class="card" style="text-align:center;padding:36px 20px;margin-bottom:16px"><img src="/static/assets/logo.svg" class="logo-img" style="width:56px;height:56px" alt="">
        <h2 style="margin:14px 0 2px;letter-spacing:-.02em">DEPAI AI</h2><div class="muted">One AI. Unlimited Possibilities.</div><div class="badge" style="margin-top:12px">Versi ${esc(s?.app.version || '2.0.0')}${s ? ' · ' + esc(s.app.env) : ''}</div></div>` +
      section('Tentang', '', `<p class="small" style="margin:0 0 10px;color:var(--fg-2)">DEPAI AI adalah platform AI all-in-one untuk chat, coding, analisis file, edit project ZIP, pembuatan project lengkap, dan pembuatan web scraper.</p>
        <p class="small" style="margin:0;color:var(--fg-2)"><b>Transparansi model:</b> DEPAI V2 dan DEPAI V2.0 bukan foundation model yang dilatih sendiri. Keduanya adalah lapisan DEPAI — system prompt, routing, konteks project, dan tools (ZIP editor, file operations, validator, worker) — yang berjalan di atas model dasar pihak ketiga melalui OpenRouter (default Claude dari Anthropic; bisa diganti ke ChatGPT, DeepSeek, Gemini, Grok, dll). Model dasar yang menjawab selalu ditampilkan di setiap pesan. Model eksternal (Claude, DeepSeek, ChatGPT/OpenAI) dipanggil langsung ke API provider masing-masing menggunakan API key Anda.</p>`) +
      section('Teknologi', '', `<div class="kv small"><span class="k">Frontend</span><span>HTML, CSS, JavaScript (tanpa build step)</span><span class="k">Backend</span><span>Python FastAPI · SSE streaming</span>
        <span class="k">Database</span><span>PostgreSQL (Neon) · migrasi SQL</span><span class="k">Keamanan</span><span>Argon2id · AES-256-GCM · CSRF · rate limit</span>${s ? `<span class="k">Uptime</span><span>${Math.floor(s.app.uptime_s / 3600)} jam ${Math.floor((s.app.uptime_s % 3600) / 60)} menit</span>` : ''}</div>`);
  }

  window.Settings = { mount };
})();
