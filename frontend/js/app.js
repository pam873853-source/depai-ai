/* DEPAI AI — shell aplikasi: boot, autentikasi, sidebar, router hash, status sistem */
(function () {
  const { I, esc, $, $$, h, toast } = UI;
  const root = $('#app');

  const App = {
    user: null, settings: {}, models: [], providers: {}, limits: {}, convs: [], q: '',
    defaultModel() {
      const d = this.settings.default_model;
      const ok = (id) => this.models.find((m) => m.id === id);
      return (d && ok(d) && d) || (ok('depai-v2.0') ? 'depai-v2.0' : this.models[0]?.id || 'depai-v2.0');
    },
    modelById(id) { return this.models.find((m) => m.id === id); },
    pref(k, def) { const p = this.settings.preferences || {}; return k in p ? p[k] : def; },
    async loadModels() { try { const d = await API.get('/api/models'); this.models = d.models; this.providers = d.providers; } catch {} },
    async loadLimits() { try { const d = await API.get('/api/settings'); this.limits = d.limits || {}; } catch {} },
    applyTheme(t, persist) {
      localStorage.setItem('depai-theme', t);
      const eff = t === 'system' ? (matchMedia('(prefers-color-scheme: light)').matches ? 'light' : 'dark') : t;
      document.documentElement.dataset.theme = eff;
      const link = $('#hljs-theme');
      if (link) link.href = `https://cdn.jsdelivr.net/npm/@highlightjs/cdn-assets@11.10.0/styles/${eff === 'light' ? 'github' : 'github-dark'}.min.css`;
      $('meta[name=theme-color]').setAttribute('content', eff === 'light' ? '#ffffff' : '#0a0a0b');
      if (persist && this.user) API.patch('/api/settings', { theme: t }).then((r) => (this.settings = r.settings)).catch(() => {});
      document.dispatchEvent(new CustomEvent('depai:theme', { detail: { theme: t, effective: eff } }));
    },
    setTopbar(left, right) {
      const l = $('#tb-left'), r = $('#tb-right'); if (!l) return;
      l.innerHTML = ''; r.innerHTML = '';
      if (left) typeof left === 'string' ? (l.innerHTML = left) : l.appendChild(left);
      if (right) typeof right === 'string' ? (r.innerHTML = right) : r.appendChild(right);
    },
    silentNav(hash) { history.replaceState(null, '', hash); highlightConv(); },
    newChat(opts = {}) { this.pendingChat = opts; if (location.hash === '#/chat' || location.hash === '' || location.hash === '#/') route(); else location.hash = '#/chat'; },
    refreshConvs, renderUserChip, convMenu,
  };
  window.App = App;

  /* ---------------- boot ---------------- */
  async function boot() {
    App.applyTheme(localStorage.getItem('depai-theme') || 'dark');
    try {
      const me = await API.get('/api/auth/me', { noAuthRedirect: true });
      await onLogin(me);
    } catch { App.user = null; }
    root.classList.remove('boot');
    let pwRaf = 0;
    new MutationObserver(() => { if (!pwRaf) pwRaf = requestAnimationFrame(() => { pwRaf = 0; UI.pwToggle(document.body); }); })
      .observe(document.body, { childList: true, subtree: true });
    window.addEventListener('hashchange', route);
    // Grafik & halaman Appearance digambar ulang agar warnanya mengikuti tema baru.
    document.addEventListener('depai:theme', () => { if (App.user && /^#\/(dashboard|settings\/appearance)/.test(location.hash)) route(); });
    window.addEventListener('depai:unauth', () => { if (App.user) { App.user = null; toast('Sesi berakhir, silakan login kembali', 'err'); } location.hash = '#/login'; route(); });
    route();
  }

  async function onLogin(d) {
    App.user = d.user; if (d.csrf_token) API.setCsrf(d.csrf_token);
    App.settings = d.settings || {};
    if (!localStorage.getItem('depai-theme') && App.settings.theme) App.applyTheme(App.settings.theme);
    document.documentElement.classList.toggle('reduce-motion', !!App.pref('reduce_motion', false));
    await Promise.all([App.loadModels(), App.loadLimits()]);
  }

  /* ---------------- auth pages ---------------- */
  function authShell(inner) {
    root.innerHTML = `<div class="auth"><div class="auth-art"><a class="brand" href="#/" title="Kembali ke beranda"><img src="/static/assets/logo.svg" alt=""><span>DEPAI AI<small>One AI. Unlimited Possibilities.</small></span></a>
      <div><h2>Satu AI untuk chat, kode, file, dan project lengkap.</h2><p>Analisis dokumen, edit project ZIP, generate aplikasi multi-file, dan buat web scraper — semuanya terhubung ke model AI sungguhan.</p>
      <div class="feature-list"><div>${I.chat} Chat streaming dengan Claude, ChatGPT, DeepSeek & model lain via OpenRouter</div><div>${I.zip} Upload ZIP → AI mengedit → download ZIP baru</div><div>${I.wand} Project Builder multi-file dengan validasi</div><div>${I.globe} Scraper Python / Node.js / PHP yang etis</div><div>${I.shield} API key terenkripsi, tidak pernah dikirim ke browser</div></div></div>
      <div class="small" style="color:#71717a">© ${new Date().getFullYear()} DEPAI AI</div></div>
      <div class="auth-form"><div class="auth-tools"><a class="btn ghost sm" href="#/">← Beranda</a></div><div class="auth-box">${inner}</div></div></div>`;
    $('.auth-tools', root).appendChild(UI.themeButton('btn ghost icon sm'));
    UI.pwToggle(root);
  }
  const notice = (m, t = 'err') => `<div class="notice ${t}">${m}</div>`;

  function loginPage() {
    authShell(`<h1>Masuk</h1><p class="sub">Selamat datang kembali di DEPAI AI.</p><div class="msg"></div>
      <form><div class="field"><label class="label">Email</label><input class="input" name="email" type="email" autocomplete="email" required></div>
      <div class="field"><label class="label">Password</label><input class="input" name="password" type="password" autocomplete="current-password" required></div>
      <div class="row" style="margin-bottom:16px"><label class="switch small"><input type="checkbox" name="remember" checked> Ingat saya</label><span class="spacer"></span><a class="small" href="#/forgot">Lupa password?</a></div>
      <button class="btn primary" type="submit">Masuk</button></form><div class="auth-links">Belum punya akun? <a href="#/register">Daftar</a></div>`);
    const f = $('form', root);
    f.onsubmit = async (e) => {
      e.preventDefault(); const b = $('button', f); b.disabled = true; b.innerHTML = '<span class="spinner"></span>';
      try {
        const d = await API.post('/api/auth/login', { email: f.email.value.trim(), password: f.password.value, remember: f.remember.checked }, { noAuthRedirect: true });
        await onLogin(d); location.hash = App.after || '#/chat'; App.after = null; route();
      } catch (er) { $('.msg', root).innerHTML = notice(esc(er.message)); b.disabled = false; b.textContent = 'Masuk'; }
    };
  }

  function registerPage() {
    authShell(`<h1>Buat akun</h1><p class="sub">Mulai gunakan DEPAI AI dalam hitungan detik.</p><div class="msg"></div>
      <form><div class="field"><label class="label">Nama</label><input class="input" name="name" autocomplete="name" required maxlength="80"></div>
      <div class="field"><label class="label">Email</label><input class="input" name="email" type="email" autocomplete="email" required></div>
      <div class="field"><label class="label">Password</label><input class="input" name="password" type="password" autocomplete="new-password" required minlength="8"><div class="help">Minimal 8 karakter, kombinasikan huruf & angka.</div></div>
      <button class="btn primary" type="submit">Daftar</button></form><div class="auth-links">Sudah punya akun? <a href="#/login">Masuk</a></div>`);
    const f = $('form', root);
    f.onsubmit = async (e) => {
      e.preventDefault(); const b = $('button', f); b.disabled = true; b.innerHTML = '<span class="spinner"></span>';
      try {
        const d = await API.post('/api/auth/register', { name: f.name.value.trim(), email: f.email.value.trim(), password: f.password.value }, { noAuthRedirect: true });
        await onLogin(d); toast(d.user.role === 'admin' ? 'Akun dibuat — Anda adalah admin pertama' : 'Akun berhasil dibuat'); location.hash = '#/chat'; route();
      } catch (er) { $('.msg', root).innerHTML = notice(esc(er.message)); b.disabled = false; b.textContent = 'Daftar'; }
    };
  }

  function forgotPage() {
    authShell(`<h1>Lupa password</h1><p class="sub">Masukkan email akun Anda. Kami akan mengirim link untuk mengatur ulang password.</p><div class="msg"></div>
      <form><div class="field"><label class="label">Email</label><input class="input" name="email" type="email" required></div><button class="btn primary" type="submit">Kirim link reset</button></form>
      <div class="auth-links"><a href="#/login">Kembali ke login</a></div>`);
    const f = $('form', root);
    f.onsubmit = async (e) => {
      e.preventDefault(); const b = $('button', f); b.disabled = true;
      try {
        const d = await API.post('/api/auth/forgot-password', { email: f.email.value.trim() }, { noAuthRedirect: true });
        let m = esc(d.message);
        if (d.dev_reset_link) { const rel = d.dev_reset_link.slice(d.dev_reset_link.indexOf('#')); m += `<div style="margin-top:8px"><b>Mode development (SMTP belum dikonfigurasi):</b> <a href="${esc(rel)}">buka link reset</a></div>`; }
        $('.msg', root).innerHTML = notice(m, 'ok');
      } catch (er) { $('.msg', root).innerHTML = notice(esc(er.message)); }
      b.disabled = false;
    };
  }

  function resetPage(params) {
    const token = params.get('token') || '';
    authShell(`<h1>Atur ulang password</h1><p class="sub">Buat password baru untuk akun Anda.</p><div class="msg">${token ? '' : notice('Token reset tidak ditemukan di link.')}</div>
      <form><div class="field"><label class="label">Password baru</label><input class="input" name="password" type="password" autocomplete="new-password" required minlength="8"></div>
      <div class="field"><label class="label">Ulangi password</label><input class="input" name="password2" type="password" required minlength="8"></div><button class="btn primary" type="submit">Simpan password</button></form>
      <div class="auth-links"><a href="#/login">Kembali ke login</a></div>`);
    const f = $('form', root);
    f.onsubmit = async (e) => {
      e.preventDefault();
      if (f.password.value !== f.password2.value) { $('.msg', root).innerHTML = notice('Password tidak sama'); return; }
      try { await API.post('/api/auth/reset-password', { token, password: f.password.value }, { noAuthRedirect: true }); $('.msg', root).innerHTML = notice('Password berhasil diganti. Silakan <a href="#/login">login</a>.', 'ok'); f.remove(); }
      catch (er) { $('.msg', root).innerHTML = notice(esc(er.message)); }
    };
  }

  function landingPage() {
    document.title = 'DEPAI AI — One AI. Unlimited Possibilities.';
    Landing.render(root);
  }

  /* ---------------- shell ---------------- */
  function shell() {
    if ($('.layout', root)) return;
    root.innerHTML = `<div class="layout ${localStorage.getItem('depai-sb') === '0' ? 'collapsed' : ''}">
      <aside class="sidebar" aria-label="Navigasi">
        <div class="sb-head"><a class="brand" href="#/chat"><img src="/static/assets/logo.svg" alt=""><span>DEPAI AI<small>One AI. Unlimited Possibilities.</small></span></a><span class="spacer"></span>
          <button class="btn ghost icon sm" data-a="collapse" title="Tutup sidebar">${I.sidebar}</button></div>
        <div class="sb-actions">
          <button class="nav-item" data-a="new">${I.plus}<span>New Chat</span><span class="kbd hide-sm">Ctrl ⇧ O</span></button>
          <button class="nav-item" data-a="search">${I.search}<span>Search Chats</span><span class="kbd hide-sm">Ctrl K</span></button>
          <a class="nav-item" href="#/projects" data-nav="projects">${I.folder}<span>Projects</span></a>
          <a class="nav-item" href="#/files" data-nav="files">${I.files}<span>File Library</span></a>
          <a class="nav-item" href="#/models" data-nav="models">${I.cpu}<span>AI Models</span></a>
          <a class="nav-item" href="#/tools" data-nav="tools">${I.grid}<span>Explore Tools</span></a>
          <a class="nav-item" href="#/dashboard" data-nav="dashboard">${I.chart}<span>Dashboard</span></a>
          <a class="nav-item" href="#/settings" data-nav="settings">${I.settings}<span>Settings</span></a>
        </div>
        <div class="sb-search hidden"><input class="input" placeholder="Cari percakapan…" aria-label="Cari percakapan">${I.search}</div>
        <div class="sb-section">Chat History</div>
        <div class="sb-scroll"></div>
        <div class="sb-foot"><div class="sys-status small muted row" style="padding:0 8px 8px;gap:6px"></div><div class="user-chip" tabindex="0"></div></div>
      </aside>
      <div class="scrim"></div>
      <main class="main"><header class="topbar"><button class="btn ghost icon" data-a="toggle" title="Sidebar">${I.menu}</button>
        <div id="tb-left" class="row" style="flex:1;min-width:0;gap:6px"></div><div id="tb-right" class="row" style="gap:4px"></div><span class="tb-theme"></span>
        <button class="btn ghost icon" data-a="new2" title="Chat baru">${I.edit}</button></header>
        <div class="view" id="view"></div></main></div>`;
    $('.tb-theme', root).appendChild(UI.themeButton());
    const lay = $('.layout', root);
    const isMobile = () => innerWidth <= 900;
    const toggle = () => {
      if (isMobile()) lay.classList.toggle('drawer-open');
      else { lay.classList.toggle('collapsed'); localStorage.setItem('depai-sb', lay.classList.contains('collapsed') ? '0' : '1'); }
      syncToggle();
    };
    const syncToggle = () => { $('[data-a="toggle"]', root).classList.toggle('hidden', !isMobile() && !lay.classList.contains('collapsed')); $('[data-a="new2"]', root).classList.toggle('hidden', !isMobile() && !lay.classList.contains('collapsed')); };
    $('[data-a="toggle"]', root).onclick = toggle;
    $('[data-a="collapse"]', root).onclick = toggle;
    $('.scrim', root).onclick = () => lay.classList.remove('drawer-open');
    addEventListener('resize', syncToggle); syncToggle();
    $('[data-a="new"]', root).onclick = () => App.newChat();
    $('[data-a="new2"]', root).onclick = () => App.newChat();
    $('[data-a="search"]', root).onclick = () => { const s = $('.sb-search', root); s.classList.toggle('hidden'); if (!s.classList.contains('hidden')) $('input', s).focus(); else { App.q = ''; $('input', s).value = ''; refreshConvs(); } };
    let deb;
    $('.sb-search input', root).oninput = (e) => { clearTimeout(deb); deb = setTimeout(() => { App.q = e.target.value.trim(); refreshConvs(); }, 220); };
    $('.sidebar', root).addEventListener('click', (e) => { if (e.target.closest('a.nav-item, a.chat-item, [data-a="new"]') && isMobile()) lay.classList.remove('drawer-open'); });
    document.addEventListener('keydown', (e) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') { e.preventDefault(); const s = $('.sb-search', root); s.classList.remove('hidden'); if (isMobile()) lay.classList.add('drawer-open'); $('input', s).focus(); }
      if ((e.ctrlKey || e.metaKey) && e.shiftKey && e.key.toLowerCase() === 'o') { e.preventDefault(); App.newChat(); }
    });
    renderUserChip();
    refreshConvs();
    pollStatus();
  }

  function renderUserChip() {
    const c = $('.user-chip', root); if (!c || !App.user) return;
    c.innerHTML = `<div class="avatar">${esc(UI.initials(App.user.name))}</div><div style="min-width:0;flex:1"><div class="nm">${esc(App.user.name)}</div><div class="em">${esc(App.user.email)}</div></div>${I.more.replace('<svg', '<svg style="width:16px;height:16px;color:var(--fg-3)"')}`;
    c.onclick = () => {
      const theme = document.documentElement.dataset.theme;
      const dd = h(`<div style="width:240px"><div class="dd-label">${esc(App.user.email)}</div>
        <button class="dd-item" data-x="profile">${I.user}<span>Profil</span></button><button class="dd-item" data-x="settings">${I.settings}<span>Settings</span></button>
        <button class="dd-item" data-x="theme">${theme === 'dark' ? I.sun : I.moon}<span>${theme === 'dark' ? 'Mode terang' : 'Mode gelap'}</span></button>
        <button class="dd-item" data-x="about">${I.info}<span>About DEPAI</span></button><div class="dd-sep"></div>
        <button class="dd-item" data-x="logout" style="color:var(--err)">${I.logout}<span>Keluar</span></button></div>`);
      UI.dropdown(c, dd);
      dd.onclick = async (e) => {
        const x = e.target.closest('[data-x]')?.dataset.x; if (!x) return; UI.closeDropdown();
        if (x === 'profile') location.hash = '#/settings/general';
        if (x === 'settings') location.hash = '#/settings';
        if (x === 'about') location.hash = '#/settings/about';
        if (x === 'theme') App.applyTheme(theme === 'dark' ? 'light' : 'dark', true);
        if (x === 'logout') { try { await API.post('/api/auth/logout'); } catch {} App.user = null; location.hash = '#/'; route(); }
      };
    };
  }

  /* ---------------- riwayat chat ---------------- */
  async function refreshConvs() {
    const box = $('.sb-scroll', root); if (!box) return;
    try { App.convs = (await API.get(`/api/conversations?q=${encodeURIComponent(App.q || '')}`)).conversations; }
    catch { return; }
    box.innerHTML = '';
    if (!App.convs.length) { box.innerHTML = `<div class="muted small" style="padding:10px">${App.q ? 'Tidak ada hasil.' : 'Belum ada percakapan.'}</div>`; return; }
    const now = new Date(); const day0 = new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime();
    const grp = (c) => {
      if (c.pinned && !App.q) return 'Disematkan';
      const t = new Date(c.updated_at).getTime();
      if (t >= day0) return 'Hari ini'; if (t >= day0 - 864e5) return 'Kemarin'; if (t >= day0 - 7 * 864e5) return '7 hari terakhir'; if (t >= day0 - 30 * 864e5) return '30 hari terakhir'; return 'Lebih lama';
    };
    let last = null;
    for (const c of App.convs) {
      const g = grp(c);
      if (g !== last) { box.appendChild(h(`<div class="chat-group">${g}</div>`)); last = g; }
      const it = h(`<a class="chat-item" href="#/chat/${c.id}" data-id="${c.id}" title="${esc(c.title)}">${c.project_id ? I.folder.replace('<svg', '<svg style="width:14px;height:14px;flex:none;opacity:.6"') : ''}<span class="t">${esc(c.title)}</span>
        <button class="btn ghost sm icon more" title="Opsi">${I.more}</button></a>`);
      $('.more', it).onclick = (e) => { e.preventDefault(); e.stopPropagation(); convMenu(e.currentTarget, c); };
      box.appendChild(it);
    }
    highlightConv();
  }
  function highlightConv() {
    const m = /^#\/chat\/([\w-]+)/.exec(location.hash);
    $$('.chat-item', root).forEach((x) => x.classList.toggle('active', !!m && x.dataset.id === m[1]));
  }

  function convMenu(anchor, c, cb = {}) {
    const dd = h(`<div style="width:200px"><button class="dd-item" data-x="rename">${I.edit}<span>Ganti nama</span></button>
      <button class="dd-item" data-x="pin">${I.pin}<span>${c.pinned ? 'Lepas sematan' : 'Sematkan'}</span></button>
      ${c.project_id ? `<a class="dd-item" href="#/projects/${c.project_id}" data-x="proj" style="text-decoration:none">${I.folder}<span>Buka project</span></a>` : ''}
      <div class="dd-sep"></div><button class="dd-item" data-x="del" style="color:var(--err)">${I.trash}<span>Hapus</span></button></div>`);
    UI.dropdown(anchor, dd, { align: 'right' });
    dd.onclick = async (e) => {
      const x = e.target.closest('[data-x]')?.dataset.x; if (!x) return; UI.closeDropdown();
      try {
        if (x === 'rename') { const t = await UI.promptBox('Ganti nama percakapan', 'Judul', c.title); if (t) { await API.patch(`/api/conversations/${c.id}`, { title: t }); c.title = t; cb.onRename && cb.onRename(t); toast('Nama diperbarui'); } }
        if (x === 'pin') { await API.patch(`/api/conversations/${c.id}`, { pinned: !c.pinned }); c.pinned = !c.pinned; }
        if (x === 'del') {
          if (!(await UI.confirmBox('Hapus percakapan?', `“${c.title}” dan semua pesannya akan dihapus permanen.`))) return;
          await API.del(`/api/conversations/${c.id}`); toast('Percakapan dihapus');
          if (location.hash === `#/chat/${c.id}`) { location.hash = '#/chat'; } cb.onDelete && cb.onDelete();
        }
        refreshConvs();
      } catch (er) { toast(er.message, 'err'); }
    };
  }

  /* ---------------- status sistem ---------------- */
  let statusTimer = null;
  async function pollStatus() {
    clearInterval(statusTimer);
    const draw = async () => {
      if (!App.user || document.hidden) return;
      const el = $('.sys-status', root); if (!el) return;
      try {
        const s = await API.get('/api/system/status');
        const prov = Object.values(s.providers);
        const online = prov.filter((p) => p.configured && p.status === 'ok').length, conf = prov.filter((p) => p.configured).length;
        el.innerHTML = `<span class="dot ${s.database.ok ? 'ok' : 'err'}"></span><span>DB ${s.database.ok ? s.database.latency_ms + ' ms' : 'offline'}</span><span>·</span>
          <span class="dot ${online ? 'ok' : conf ? 'warn' : 'missing'}"></span><a href="#/settings/providers" style="text-decoration:none">${online}/${prov.length} provider aktif</a>`;
      } catch { el.innerHTML = `<span class="dot err"></span><span>Server tidak terjangkau</span>`; }
    };
    draw();
    statusTimer = setInterval(draw, 15000);
  }

  /* ---------------- router ---------------- */
  const TITLES = { projects: 'Projects', files: 'File Library', models: 'AI Models', tools: 'Explore Tools', dashboard: 'Dashboard', settings: 'Settings', builder: 'Project Builder', scraper: 'Scraper Studio' };
  function route() {
    UI.closeDropdown();
    const raw = location.hash.replace(/^#\/?/, '');
    const [pathPart, qs] = raw.split('?');
    const parts = pathPart.split('/').filter(Boolean);
    const params = new URLSearchParams(qs || '');
    // Pengunjung yang belum login melihat halaman pembuka (landing) dulu, bukan langsung form login.
    const page = parts[0] || (App.user ? 'chat' : 'welcome');
    if (!App.user) {
      clearInterval(statusTimer);
      if (page === 'welcome') { landingPage(); return; }
      if (!['login', 'register', 'forgot', 'reset'].includes(page)) { App.after = location.hash; history.replaceState(null, '', '#/login'); }
      document.title = 'DEPAI AI — Masuk';
      ({ register: registerPage, forgot: forgotPage, reset: () => resetPage(params) }[page] || loginPage)();
      return;
    }
    if (['login', 'register', 'forgot', 'welcome'].includes(page)) { location.hash = '#/chat'; return; }
    if (page === 'reset') { resetPage(params); return; }
    shell();
    Pages.cleanup(); Chat.unmount();
    const view = $('#view', root);
    view.className = 'view'; view.scrollTop = 0;
    $('.topbar', root).classList.toggle('bordered', page !== 'chat');
    $$('.nav-item[data-nav]', root).forEach((n) => n.classList.toggle('active', n.dataset.nav === page || (page === 'builder' && n.dataset.nav === 'tools') || (page === 'scraper' && n.dataset.nav === 'tools')));
    highlightConv();
    if (page === 'chat') {
      const id = parts[1] || null;
      const opts = App.pendingChat || {}; App.pendingChat = null;
      document.title = id ? `${App.convs.find((c) => c.id === id)?.title || 'Chat'} — DEPAI AI` : 'DEPAI AI — One AI. Unlimited Possibilities.';
      Chat.mount(view, id, opts);
      return;
    }
    App.setTopbar(`<span class="title">${esc(TITLES[page] || 'DEPAI AI')}</span>`, '');
    document.title = `${TITLES[page] || 'DEPAI AI'} — DEPAI AI`;
    const map = {
      projects: () => (parts[1] ? Pages.projectDetail(view, parts[1], params.get('tab') || 'files') : Pages.projects(view)),
      files: () => Pages.files(view), models: () => Pages.models(view), tools: () => Pages.tools(view), dashboard: () => Pages.dashboard(view),
      builder: () => Pages.builder(view), scraper: () => Pages.scraper(view), settings: () => Settings.mount(view, parts[1] || 'general'),
    };
    (map[page] || (() => { view.innerHTML = `<div class="page"><div class="empty">${I.alert}<div>Halaman tidak ditemukan.</div><a class="btn" href="#/chat" style="margin-top:12px">Kembali ke chat</a></div></div>`; }))();
  }

  boot();
})();
