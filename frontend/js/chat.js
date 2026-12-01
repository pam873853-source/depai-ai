/* DEPAI AI — antarmuka chat: streaming, lampiran, model picker, mode, workspace project */
(function () {
  const { I, esc, $, $$, h, toast } = UI;
  const ACCEPT = '.zip,.txt,.pdf,.docx,.xlsx,.csv,.json,.xml,.html,.htm,.css,.js,.py,.php,.sql,.md,.png,.jpg,.jpeg,.webp';
  const MODES = [
    { id: 'chat', label: 'Chat', icon: I.chat, hint: 'Asisten umum' },
    { id: 'code', label: 'Coding', icon: I.code, hint: 'Kode lengkap, debugging, refactor' },
    { id: 'project', label: 'Project', icon: I.box, hint: 'Buat/edit project multi-file + ZIP' },
    { id: 'scraper', label: 'Scraper', icon: I.globe, hint: 'Web scraper yang etis & aman' },
  ];
  const SUGGESTS = [
    { m: 'project', t: 'Buat aplikasi to-do lengkap', d: 'FastAPI + HTML/CSS/JS, siap di-download sebagai ZIP', p: 'Buatkan aplikasi to-do list lengkap dengan backend FastAPI (SQLite), frontend HTML/CSS/JS, README, dan requirements.txt.' },
    { m: 'code', t: 'Debug error Python', d: 'Tempel traceback dan kodenya', p: 'Bantu saya debug error ini. Jelaskan penyebab dan berikan kode perbaikan lengkap:\n\n' },
    { m: 'scraper', t: 'Buat scraper produk', d: 'Python + BeautifulSoup, export CSV/JSON', p: 'Buatkan scraper Python (requests + BeautifulSoup) untuk mengambil judul dan harga dari halaman katalog contoh https://books.toscrape.com, dengan pagination, rate limit, retry, logging, dan export JSON + CSV.' },
    { m: 'chat', t: 'Jelaskan konsep', d: 'Penjelasan terstruktur dengan contoh', p: 'Jelaskan perbedaan REST, GraphQL, dan gRPC beserta kapan sebaiknya memakai masing-masing.' },
  ];

  let S = null; // state chat aktif

  function fresh() {
    return { conv: null, messages: [], project: null, mode: 'chat', modelId: App.defaultModel(), atts: [], streaming: null, ws: { open: false, files: [], sel: null, changed: new Set() } };
  }

  /* ---------------- mount ---------------- */
  async function mount(view, convId, opts = {}) {
    if (S && S.streaming && S.conv && S.conv.id === convId) return; // tetap pada stream berjalan
    if (S && S.streaming) { try { S.streaming.abort.abort(); } catch {} }
    S = fresh();
    if (opts.mode) S.mode = opts.mode;
    if (opts.modelId && App.modelById(opts.modelId)) S.modelId = opts.modelId;
    if (opts.projectId) S.pendingProject = opts.projectId;
    view.classList.add('chat-view');
    view.innerHTML = `<div class="chat-wrap"><div class="chat-col">
        <div class="messages"><div class="messages-inner"></div></div>
        <button class="btn icon scroll-bottom hidden" title="Ke bawah">${I.arrowDown}</button>
        <div class="composer-wrap"></div>
        <div class="drop-overlay"><div class="box">${I.upload}<div><b>Lepaskan file di sini</b></div><div class="muted small">ZIP, dokumen, kode, gambar — maks 10 file</div></div></div>
      </div></div>`;
    S.el = { view, wrap: $('.chat-wrap', view), col: $('.chat-col', view), scroller: $('.messages', view), list: $('.messages-inner', view),
      cwrap: $('.composer-wrap', view), drop: $('.drop-overlay', view), sb: $('.scroll-bottom', view) };
    renderTopbar();
    buildComposer();
    bindScroll();
    bindDrop();
    if (convId) {
      S.el.list.innerHTML = `<div class="status-line" style="justify-content:center;padding:40px 0"><span class="spinner"></span> Memuat percakapan…</div>`;
      try {
        const d = await API.get(`/api/conversations/${convId}`);
        if (!S || S.el.view !== view) return;
        S.conv = d.conversation; S.messages = d.messages; S.project = d.project;
        S.mode = S.conv.mode || 'chat';
        if (App.modelById(S.conv.model_id)) S.modelId = S.conv.model_id;
        renderTopbar(); renderModeChips();
        renderAll();
        if (S.project) openWorkspace(false);
      } catch (e) {
        S.el.list.innerHTML = `<div class="empty">${I.alert}<div>${esc(e.message)}</div><a class="btn sm" href="#/chat" style="margin-top:12px">Chat baru</a></div>`;
      }
    } else {
      if (S.pendingProject) {
        try { const d = await API.get(`/api/projects/${S.pendingProject}`); S.project = d.project; S.mode = 'project'; renderModeChips(); openWorkspace(false); } catch {}
      }
      renderAll();
    }
    setTimeout(() => $('textarea', S.el.cwrap)?.focus(), 50);
  }

  function unmount() {
    if (S && S.recog) try { S.recog.stop(); } catch {}
  }

  /* ---------------- topbar: model picker ---------------- */
  function renderTopbar() {
    const m = App.modelById(S.modelId);
    const btn = h(`<button class="model-btn" title="${m && m.switchable ? `Model dasar: ${esc(m.base_model)}` : 'Pilih model'}">${esc(m ? m.display_name : 'Pilih model')}${m && m.switchable ? `<span class="base">· ${esc(BasePicker.shortName(m))}</span>` : ''}
      <span class="dot ${m ? m.availability : ''}"></span>${I.chevron}</button>`);
    btn.onclick = () => openModelPicker(btn);
    const right = h(`<div class="row" style="gap:4px"></div>`);
    if (S.project || S.mode === 'project') {
      const wb = h(`<button class="btn ghost sm" title="Workspace project">${I.folder}<span class="hide-sm">Workspace</span></button>`);
      wb.onclick = () => (S.ws.open ? closeWorkspace() : openWorkspace(true));
      right.appendChild(wb);
    }
    if (S.conv) {
      const more = h(`<button class="btn ghost sm icon" title="Opsi percakapan">${I.more}</button>`);
      more.onclick = () => App.convMenu(more, S.conv, { onRename: (t) => { S.conv.title = t; }, onDelete: () => (location.hash = '#/chat') });
      right.appendChild(more);
    }
    App.setTopbar(btn, right);
  }

  function openModelPicker(anchor) {
    const dd = h(`<div class="model-dd"></div>`);
    const groups = [['depai', 'DEPAI'], ['external', 'Model eksternal']];
    for (const [fam, label] of groups) {
      const list = App.models.filter((m) => m.family === fam);
      if (!list.length) continue;
      dd.appendChild(h(`<div class="dd-label">${label}</div>`));
      for (const m of list) {
        const it = h(`<button class="dd-item ${m.id === S.modelId ? 'sel' : ''}">
          <span class="dot ${m.availability}" title="${esc(m.availability_reason)}"></span>
          <span style="flex:1;min-width:0"><span class="nm">${esc(m.display_name)}${m.id === S.modelId ? ` <span style="color:var(--accent);display:inline-flex">${I.check}</span>` : ''}</span>
          <span class="ds">${esc(m.description)}</span>
          <span class="ds" style="display:block;margin-top:2px">${m.family === 'depai' ? `Model dasar: <b>${esc(BasePicker.shortName(m))}</b> via ${esc(m.provider_label)}` : esc(m.provider_label)} · <span style="color:${m.availability === 'online' ? 'var(--ok)' : m.availability === 'error' ? 'var(--err)' : 'var(--fg-3)'}">${esc(m.availability_reason)}</span></span></span>
          ${m.switchable ? `<span class="btn sm swap" role="button" tabindex="0" data-swap title="Ganti model dasar (Claude, ChatGPT, DeepSeek, Gemini, Grok, …)">Ganti</span>` : ''}</button>`);
        it.onclick = (e) => {
          UI.closeDropdown();
          if (e.target.closest('[data-swap]')) { if (m.id !== S.modelId) selectModel(m.id); BasePicker.open(m.id, { onDone: () => renderTopbar() }); return; }
          selectModel(m.id);
        };
        dd.appendChild(it);
      }
      dd.appendChild(h(`<div class="dd-sep"></div>`));
    }
    const cur = App.modelById(S.modelId);
    if (cur && cur.switchable) {
      const sw = h(`<button class="dd-item">${I.cpu}<span>Ganti model dasar ${esc(cur.display_name)} <span class="ds" style="display:block">Sekarang: ${esc(BasePicker.shortName(cur))}</span></span></button>`);
      sw.onclick = () => { UI.closeDropdown(); BasePicker.open(cur.id, { onDone: () => renderTopbar() }); };
      dd.appendChild(sw);
    }
    const cfg = h(`<button class="dd-item">${I.key}<span>Kelola API key provider</span></button>`);
    cfg.onclick = () => { UI.closeDropdown(); location.hash = '#/settings/providers'; };
    dd.appendChild(cfg);
    UI.dropdown(anchor, dd);
  }

  async function selectModel(id) {
    const m = App.modelById(id);
    S.modelId = id;
    renderTopbar();
    $('.model-btn', document)?.classList.add('model-switch-anim');
    if (m.availability === 'no_key') toast(`${m.display_name}: ${m.availability_reason}. Tambahkan di Settings → Provider.`, 'err', 5200);
    else if (m.availability === 'error') toast(`${m.display_name}: koneksi provider bermasalah — ${m.availability_reason}`, 'err', 5200);
    if (S.conv) API.patch(`/api/conversations/${S.conv.id}`, { model_id: id }).catch(() => {});
  }

  /* ---------------- composer ---------------- */
  function buildComposer() {
    const c = h(`<div>
      <div class="composer">
        <div class="attachments hidden"></div>
        <textarea rows="1" placeholder="Kirim pesan ke DEPAI…" aria-label="Pesan"></textarea>
        <div class="composer-bar">
          <button class="btn ghost icon" data-a="attach" title="Lampirkan file (ZIP, dokumen, kode, gambar)">${I.paperclip}</button>
          <div class="mode-chips"></div>
          <div class="spacer"></div>
          <button class="btn ghost icon mic hidden" data-a="mic" title="Input suara">${I.mic}</button>
          <button class="send" data-a="send" title="Kirim (Enter)" disabled>${I.send}</button>
        </div>
        <input type="file" multiple accept="${ACCEPT}" class="hidden">
      </div>
      <div class="composer-note">DEPAI dapat membuat kesalahan. Periksa kembali informasi & kode penting. <span class="hide-sm"><kbd>Enter</kbd> kirim · <kbd>Shift</kbd>+<kbd>Enter</kbd> baris baru</span></div></div>`);
    S.el.cwrap.innerHTML = ''; S.el.cwrap.appendChild(c);
    const ta = $('textarea', c), send = $('[data-a="send"]', c), file = $('input[type=file]', c), mic = $('[data-a="mic"]', c);
    S.el.ta = ta; S.el.send = send; S.el.atts = $('.attachments', c); S.el.chips = $('.mode-chips', c);
    const autosize = () => { ta.style.height = 'auto'; ta.style.height = Math.min(ta.scrollHeight, innerHeight * 0.4) + 'px'; updateSend(); };
    ta.addEventListener('input', autosize);
    ta.addEventListener('keydown', (e) => {
      if (e.key === 'Enter' && !e.shiftKey && !e.isComposing && App.pref('send_on_enter', true) && !('ontouchstart' in window && innerWidth < 640)) { e.preventDefault(); if (!send.disabled) submit(); }
    });
    ta.addEventListener('paste', (e) => {
      const files = Array.from(e.clipboardData?.files || []);
      if (files.length) { e.preventDefault(); addFiles(files); }
    });
    send.onclick = () => (S.streaming ? stop() : submit());
    $('[data-a="attach"]', c).onclick = () => file.click();
    file.onchange = () => { addFiles(Array.from(file.files)); file.value = ''; };
    const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (SR) {
      mic.classList.remove('hidden');
      mic.onclick = () => toggleVoice(SR, mic, ta, autosize);
    }
    S.autosize = autosize;
    renderModeChips();
  }

  function renderModeChips() {
    if (!S.el.chips) return;
    S.el.chips.innerHTML = '';
    for (const m of MODES) {
      const b = h(`<button class="mode-chip ${S.mode === m.id ? 'on' : ''}" title="${esc(m.hint)}">${m.icon}<span>${m.label}</span></button>`);
      b.onclick = () => {
        S.mode = m.id; renderModeChips(); renderTopbar();
        S.el.ta.placeholder = { chat: 'Kirim pesan ke DEPAI…', code: 'Tempel kode / error, atau minta kode lengkap…', project: 'Deskripsikan project, atau lampirkan ZIP lalu jelaskan perubahan…', scraper: 'Website apa yang ingin di-scrape dan data apa yang diambil?' }[m.id];
        if (S.conv) API.patch(`/api/conversations/${S.conv.id}`, { mode: m.id }).catch(() => {});
      };
      S.el.chips.appendChild(b);
    }
  }

  function toggleVoice(SR, mic, ta, autosize) {
    if (S.recog) { S.recog.stop(); return; }
    const r = new SR();
    r.lang = (App.settings.language || 'id') === 'en' ? 'en-US' : 'id-ID';
    r.interimResults = true; r.continuous = true;
    const base = ta.value ? ta.value + ' ' : '';
    r.onresult = (e) => { let s = ''; for (const res of e.results) s += res[0].transcript; ta.value = base + s; autosize(); };
    r.onerror = (e) => { toast('Input suara: ' + (e.error === 'not-allowed' ? 'izin mikrofon ditolak' : e.error), 'err'); };
    r.onend = () => { S.recog = null; mic.classList.remove('rec'); };
    S.recog = r; mic.classList.add('rec'); r.start();
  }

  function updateSend() {
    const b = S.el.send; if (!b) return;
    if (S.streaming) { b.disabled = false; b.innerHTML = I.stop; b.title = 'Hentikan'; return; }
    b.innerHTML = I.send; b.title = 'Kirim (Enter)';
    const uploading = S.atts.some((a) => a.status === 'uploading');
    b.disabled = uploading || (!S.el.ta.value.trim() && !S.atts.some((a) => a.status === 'done'));
  }

  /* ---------------- lampiran ---------------- */
  function addFiles(files) {
    const allowed = new Set(ACCEPT.split(',').map((x) => x.slice(1)));
    const maxMb = (App.limits && App.limits.max_upload_mb) || 50;
    const ok = [];
    for (const f of files) {
      const ext = (f.name.split('.').pop() || '').toLowerCase();
      if (!allowed.has(ext)) { toast(`Format .${ext} tidak didukung (${f.name})`, 'err'); continue; }
      if (f.size > maxMb * 1048576) { toast(`${f.name} melebihi ${maxMb} MB`, 'err'); continue; }
      ok.push(f);
    }
    if (S.atts.length + ok.length > 10) { toast('Maksimal 10 lampiran per pesan', 'err'); ok.splice(10 - S.atts.length); }
    for (const f of ok) {
      const a = { key: Math.random().toString(36).slice(2), file: f, name: f.name, size: f.size, ext: f.name.split('.').pop().toLowerCase(), status: 'uploading', progress: 0 };
      if (/^(png|jpe?g|webp)$/.test(a.ext)) a.url = URL.createObjectURL(f);
      S.atts.push(a);
      uploadOne(a);
    }
    renderAtts();
  }

  async function uploadOne(a) {
    try {
      const d = await API.upload([a.file], { conversationId: S.conv?.id, onProgress: (p) => { a.progress = p; const bar = $(`[data-k="${a.key}"] .prog span`); if (bar) bar.style.width = (p * 100).toFixed(0) + '%'; } });
      const r = d.files[0];
      Object.assign(a, { id: r.id, kind: r.kind, status: 'done', meta: r.meta, preview: r.preview, zip: r.zip });
      if (r.zip) {
        S.project = r.zip.project; S.mode = 'project'; renderModeChips(); renderTopbar();
        toast(`ZIP diekstrak: ${r.zip.report.extracted} file (${r.zip.report.skipped_count} dilewati). Workspace siap.`);
        openWorkspace(true);
      }
    } catch (e) { a.status = 'error'; a.error = e.message; toast(`${a.name}: ${e.message}`, 'err', 5000); }
    renderAtts();
  }

  function renderAtts() {
    const box = S.el.atts;
    box.classList.toggle('hidden', !S.atts.length);
    box.innerHTML = '';
    for (const a of S.atts) {
      const sub = a.status === 'uploading' ? `Mengunggah ${(a.progress * 100).toFixed(0)}%` : a.status === 'error' ? 'Gagal' :
        a.zip ? `${a.zip.project.file_count} file · project` : (a.meta && a.meta.pages ? `${a.meta.pages} hal · ` : '') + UI.fmtBytes(a.size);
      const el = h(`<div class="att ${a.status === 'error' ? 'error' : ''}" data-k="${a.key}" title="${esc(a.error || a.name)}">
        <div class="thumb">${a.url ? `<img src="${a.url}" alt="">` : esc(a.ext)}</div>
        <div class="meta"><div class="n">${esc(a.name)}</div><div class="s">${esc(sub)}</div></div>
        <button class="x" title="Hapus lampiran">${I.x}</button>
        ${a.status === 'uploading' ? `<div class="prog"><span style="width:${(a.progress * 100).toFixed(0)}%"></span></div>` : ''}</div>`);
      $('.x', el).onclick = (e) => { e.stopPropagation(); removeAtt(a); };
      el.onclick = () => a.status === 'done' && previewAttachment(a);
      box.appendChild(el);
    }
    updateSend();
  }

  function removeAtt(a) {
    if (a.status === 'uploading' && API.upload.lastXhr) try { API.upload.lastXhr.abort(); } catch {}
    S.atts = S.atts.filter((x) => x !== a);
    if (a.id && !a.zip) API.del(`/api/files/${a.id}`).catch(() => {});
    renderAtts();
  }

  function previewAttachment(a) {
    if (a.url) { UI.modal({ title: a.name, size: 'lg', body: `<img src="${a.url}" style="max-width:100%;border-radius:12px">` }); return; }
    if (a.zip) { openWorkspace(true); return; }
    previewFile({ id: a.id, filename: a.name, ext: a.ext, kind: a.kind, size: a.size });
  }

  async function previewFile(f) {
    const body = h(`<div><div class="status-line"><span class="spinner"></span> Memuat…</div></div>`);
    const foot = h(`<div class="row"><a class="btn" href="/api/files/${f.id}/download" download>${I.download} Unduh</a></div>`);
    UI.modal({ title: f.filename, size: 'lg', body, foot });
    if (f.kind === 'image') { body.innerHTML = `<img src="/api/files/${f.id}/download?inline=1" style="max-width:100%;border-radius:12px">`; return; }
    try {
      const d = await API.get(`/api/files/${f.id}`);
      const txt = d.file.extracted_text || d.file.preview || '';
      const meta = d.file.meta || {};
      body.innerHTML = `<div class="row wrap small muted" style="margin-bottom:10px"><span class="badge">${esc(f.kind)}</span><span>${UI.fmtBytes(f.size)}</span>
        ${meta.pages ? `<span>${meta.pages} halaman</span>` : ''}${meta.sheets ? `<span>${meta.sheets.length || meta.sheets} sheet</span>` : ''}${meta.truncated ? '<span class="badge warn">teks dipotong</span>' : ''}</div>` +
        (txt ? MD.codeBlock(txt.slice(0, 60000), ['json', 'xml', 'html', 'css', 'js', 'py', 'php', 'sql', 'md', 'csv'].includes(f.ext) ? ({ js: 'javascript', py: 'python', md: 'markdown', csv: 'plaintext' }[f.ext] || f.ext) : 'plaintext', { filename: f.filename })
          : `<div class="empty">Tidak ada teks yang dapat ditampilkan.</div>`);
    } catch (e) { body.innerHTML = `<div class="notice err">${esc(e.message)}</div>`; }
  }

  function bindDrop() {
    let depth = 0;
    const col = S.el.col;
    col.addEventListener('dragenter', (e) => { if (e.dataTransfer?.types?.includes('Files')) { e.preventDefault(); depth++; S.el.drop.classList.add('on'); } });
    col.addEventListener('dragover', (e) => { if (e.dataTransfer?.types?.includes('Files')) e.preventDefault(); });
    col.addEventListener('dragleave', () => { depth = Math.max(0, depth - 1); if (!depth) S.el.drop.classList.remove('on'); });
    col.addEventListener('drop', (e) => { e.preventDefault(); depth = 0; S.el.drop.classList.remove('on'); const f = Array.from(e.dataTransfer.files || []); if (f.length) addFiles(f); });
  }

  /* ---------------- scroll ---------------- */
  function nearBottom() { const s = S.el.scroller; return s.scrollHeight - s.scrollTop - s.clientHeight < 120; }
  function toBottom(force) { const s = S.el.scroller; if (force || S.stick) { s.style.scrollBehavior = 'auto'; s.scrollTop = s.scrollHeight; s.style.scrollBehavior = ''; } }
  function bindScroll() {
    S.stick = true;
    S.el.scroller.addEventListener('scroll', () => { S.stick = nearBottom(); S.el.sb.classList.toggle('hidden', S.stick); }, { passive: true });
    S.el.sb.onclick = () => { S.stick = true; S.el.scroller.scrollTo({ top: S.el.scroller.scrollHeight, behavior: 'smooth' }); };
  }

  /* ---------------- render pesan ---------------- */
  function renderAll() {
    const list = S.el.list;
    list.innerHTML = '';
    if (!S.messages.length) { list.appendChild(welcome()); return; }
    S.messages.forEach((m, i) => list.appendChild(renderMsg(m, i === S.messages.length - 1)));
    requestAnimationFrame(() => toBottom(true));
  }

  function welcome() {
    const hr = new Date().getHours();
    const g = hr < 11 ? 'Selamat pagi' : hr < 15 ? 'Selamat siang' : hr < 18 ? 'Selamat sore' : 'Selamat malam';
    const name = (App.user?.name || '').split(' ')[0];
    const w = h(`<div class="welcome"><img src="/static/assets/logo.svg" class="logo-img" alt="DEPAI">
      <h1>${g}${name ? ', ' + esc(name) : ''}.</h1><p class="tag">One AI. Unlimited Possibilities. — Apa yang ingin kita kerjakan hari ini?</p>
      ${S.project ? `<div class="notice" style="text-align:left">${I.folder.replace('<svg', '<svg style="width:15px;height:15px;vertical-align:-2px"')} Project aktif: <b>${esc(S.project.name)}</b> · ${S.project.file_count} file. Jelaskan perubahan yang diinginkan.</div>` : ''}
      <div class="suggests"></div></div>`);
    const sg = $('.suggests', w);
    for (const s of SUGGESTS) {
      const b = h(`<div class="suggest" role="button" tabindex="0"><b>${esc(s.t)}</b><span>${esc(s.d)}</span></div>`);
      b.onclick = () => { S.mode = s.m; renderModeChips(); renderTopbar(); S.el.ta.value = s.p; S.autosize(); S.el.ta.focus(); };
      sg.appendChild(b);
    }
    const noKey = App.modelById(S.modelId)?.availability === 'no_key';
    if (noKey) sg.after(h(`<div class="notice err" style="margin-top:18px;text-align:left">${esc(App.modelById(S.modelId).availability_reason)}. <a href="#/settings/providers" style="color:inherit;font-weight:600">Tambahkan API key</a> agar model dapat digunakan.</div>`));
    return w;
  }

  function attPills(atts) {
    if (!atts || !atts.length) return '';
    return `<div class="att-row">${atts.map((a) => `<span class="att-pill" data-fid="${esc(a.id)}" data-kind="${esc(a.kind)}" data-ext="${esc(a.ext)}" data-name="${esc(a.filename)}" data-size="${a.size}"><span class="ic">${esc(a.ext)}</span><span class="n">${esc(a.filename)}</span></span>`).join('')}</div>`;
  }

  function renderMsg(m, isLast) {
    if (m.role === 'user') {
      const el = h(`<div class="msg user" data-id="${esc(m.id || '')}"><div class="msg-wrap-user">${attPills(m.attachments)}
        <div class="bubble"></div>
        <div class="msg-actions"><button class="btn ghost sm icon" data-a="copy" title="Salin">${I.copy}</button>
        <button class="btn ghost sm icon" data-a="edit" title="Edit prompt">${I.edit}</button></div></div></div>`);
      $('.bubble', el).textContent = m.content || (m.attachments?.length ? '(lampiran)' : '');
      $('[data-a="copy"]', el).onclick = (e) => UI.copyText(m.content, e.currentTarget);
      $('[data-a="edit"]', el).onclick = () => editPrompt(m, el);
      $$('.att-pill', el).forEach((p) => (p.onclick = () => previewFile({ id: p.dataset.fid, filename: p.dataset.name, ext: p.dataset.ext, kind: p.dataset.kind, size: +p.dataset.size })));
      return el;
    }
    const model = App.modelById(m.model_id);
    const el = h(`<div class="msg assistant" data-id="${esc(m.id || '')}"><div class="ai-ico"><img src="/static/assets/logo.svg" class="logo-img" alt=""></div>
      <div class="body"><div class="model-tag">${esc(model ? model.display_name : m.model_id || 'DEPAI')}${m.meta?.base_model && model?.family === 'depai' ? ` <span class="muted" style="font-weight:400" title="Model dasar yang menjawab">· ${esc(m.meta.base_model)}</span>` : ''}${m.status === 'stopped' ? ' <span class="badge warn">dihentikan</span>' : ''}</div>
      <div class="reasoning-slot"></div><div class="status-slot"></div><div class="md"></div><div class="extra"></div>
      <div class="msg-actions"></div></div></div>`);
    const body = $('.md', el);
    body.innerHTML = MD.render(m.content || '');
    const meta = m.meta || {};
    if (m.status === 'error' || meta.error) $('.extra', el).appendChild(errBox(meta.error || 'Terjadi kesalahan'));
    if (meta.files) $('.extra', el).appendChild(changesCard(meta.files));
    if (m.status === 'streaming' && !S.streaming && !m._live) $('.extra', el).appendChild(h(`<div class="muted small">Respons belum selesai (koneksi terputus). Gunakan Regenerate.</div>`));
    actionsFor(el, m, isLast);
    return el;
  }

  function actionsFor(el, m, isLast) {
    const box = $('.msg-actions', el);
    box.innerHTML = '';
    const copy = h(`<button class="btn ghost sm icon" title="Salin respons">${I.copy}</button>`);
    copy.onclick = () => UI.copyText(m.content || '', copy);
    box.appendChild(copy);
    if (isLast) {
      const re = h(`<button class="btn ghost sm icon" title="Regenerate">${I.refresh}</button>`);
      re.onclick = () => regenerate();
      box.appendChild(re);
    }
    if (m.meta?.usage) box.appendChild(h(`<span class="muted small" style="margin-left:8px;align-self:center">${UI.fmtNum(m.meta.usage.input_tokens)} in · ${UI.fmtNum(m.meta.usage.output_tokens)} out token</span>`));
  }

  function errBox(msg) {
    const e = h(`<div class="err-box">${I.alert}<div><div>${esc(msg)}</div>
      <div class="row" style="margin-top:8px"><button class="btn sm" data-a="retry">${I.refresh} Coba lagi</button>
      ${/api key|key|401|403|kredit|credit|billing/i.test(msg) ? '<a class="btn sm ghost" href="#/settings/providers">Kelola API key</a>' : ''}</div></div></div>`);
    $('[data-a="retry"]', e).onclick = () => regenerate();
    return e;
  }

  function changesCard(f, pidOverride) {
    const pid = pidOverride || S?.project?.id || S?.conv?.project_id;
    const inChat = !pidOverride;
    const changed = f.changed || [];
    const checks = f.checks;
    const errs = checks ? checks.results.filter((r) => r.status === 'error') : [];
    const card = h(`<div class="changes-card"><h4>${f.applied ? I.check : I.alert} ${f.applied ? `Perubahan diterapkan${f.version ? ` · versi v${f.version}` : ''}` : 'Perubahan tidak diterapkan'}</h4>
      <div class="rows"></div><div class="chk"></div>
      <div class="row wrap" style="margin-top:10px"></div></div>`);
    const rows = $('.rows', card);
    const actBadge = { created: '<span class="badge ok">baru</span>', modified: '<span class="badge info">diubah</span>', deleted: '<span class="badge err">dihapus</span>' };
    for (const c of changed.slice(0, 200)) {
      const r = h(`<div class="change-row">${actBadge[c.action] || ''}<span class="p">${esc(c.path)}</span><span class="muted small">${c.action === 'deleted' ? '' : UI.fmtBytes(c.size)}</span></div>`);
      if (c.action !== 'deleted' && pid) { r.style.cursor = 'pointer'; r.onclick = () => Pages.fileEditorModal(pid, c.path, () => inChat && S && S.project && loadProject(S.project.id)); }
      rows.appendChild(r);
    }
    if (changed.length > 200) rows.appendChild(h(`<div class="muted small">+${changed.length - 200} file lainnya</div>`));
    const chk = $('.chk', card);
    if (checks) chk.appendChild(h(`<div class="small ${checks.ok ? '' : ''}" style="margin-top:8px">${checks.ok ? '<span class="badge ok">Validasi lulus</span>' : `<span class="badge err">${checks.errors} file gagal validasi</span>`} <span class="muted">${checks.checked} file dicek (syntax/struktur)</span></div>`));
    for (const r of errs.slice(0, 5)) chk.appendChild(h(`<div class="check-err">${esc(r.path)}: ${esc(r.message)}</div>`));
    for (const w of (f.warnings || []).slice(0, 5)) chk.appendChild(h(`<div class="small" style="color:var(--warn);margin-top:4px">⚠ ${esc(w)}</div>`));
    for (const e of (f.errors || []).slice(0, 5)) chk.appendChild(h(`<div class="check-err">${esc(e)}</div>`));
    const acts = card.lastElementChild;
    if (pid && f.applied) {
      const dl = h(`<button class="btn sm primary">${I.download} Download ZIP</button>`);
      dl.onclick = () => exportZip(pid, dl);
      const pg = h(`<a class="btn sm ghost" href="#/projects/${pid}">${I.history} Versi & rollback</a>`);
      if (inChat) { const ws = h(`<button class="btn sm">${I.folder} Lihat workspace</button>`); ws.onclick = () => openWorkspace(true); acts.append(dl, ws, pg); }
      else acts.append(dl);
      if (errs.length && inChat) {
        const fix = h(`<button class="btn sm accent">${I.wand} Perbaiki error otomatis</button>`);
        fix.onclick = () => { S.el.ta.value = `Perbaiki error validasi berikut:\n${errs.map((r) => `- ${r.path}: ${r.message}`).join('\n')}`; S.autosize(); submit(); };
        acts.appendChild(fix);
      }
    }
    return card;
  }

  async function exportZip(pid, btn) {
    const old = btn.innerHTML; btn.disabled = true; btn.innerHTML = `<span class="spinner"></span> Menyiapkan ZIP…`;
    try { await API.download(`/api/projects/${pid}/export`, 'project.zip'); toast('ZIP berhasil diunduh'); }
    catch (e) { toast(e.message, 'err'); }
    btn.disabled = false; btn.innerHTML = old;
  }

  function editPrompt(m, el) {
    if (S.streaming) return;
    if (!m.id) return toast('Pesan belum tersimpan', 'err');
    const wrap = $('.msg-wrap-user', el);
    const box = h(`<div style="width:min(640px,100%)"><textarea class="textarea" style="min-height:90px"></textarea>
      <div class="row" style="justify-content:flex-end;margin-top:8px"><button class="btn sm" data-c>Batal</button><button class="btn sm primary" data-s>Kirim ulang</button></div></div>`);
    const ta = $('textarea', box); ta.value = m.content;
    const old = Array.from(wrap.children);
    old.forEach((c) => (c.style.display = 'none'));
    wrap.appendChild(box); ta.focus();
    $('[data-c]', box).onclick = () => { box.remove(); old.forEach((c) => (c.style.display = '')); };
    $('[data-s]', box).onclick = () => {
      const v = ta.value.trim(); if (!v) return;
      const idx = S.messages.indexOf(m);
      S.messages = S.messages.slice(0, idx + 1); m.content = v;
      renderAll();
      run({ content: v, edit_message_id: m.id }, null);
    };
  }

  function regenerate() {
    if (S.streaming || !S.conv) return;
    let i = S.messages.length - 1;
    while (i >= 0 && S.messages[i].role !== 'user') i--;
    if (i < 0) return;
    S.messages = S.messages.slice(0, i + 1);
    renderAll();
    run({ content: '', regenerate: true }, null);
  }

  /* ---------------- kirim & stream ---------------- */
  function submit() {
    if (S.streaming) return;
    const content = S.el.ta.value.trim();
    const done = S.atts.filter((a) => a.status === 'done');
    if (S.atts.some((a) => a.status === 'uploading')) return toast('Tunggu upload selesai', 'err');
    if (!content && !done.length) return;
    const userMsg = { role: 'user', content, attachments: done.map((a) => ({ id: a.id, filename: a.name, ext: a.ext, kind: a.kind, size: a.size })) };
    if (S.messages.length === 0) S.el.list.innerHTML = '';
    S.messages.push(userMsg);
    $$('.msg.assistant .msg-actions', S.el.list).forEach((b) => b.querySelectorAll('[title="Regenerate"]').forEach((x) => x.remove()));
    S.el.list.appendChild(renderMsg(userMsg));
    S.el.ta.value = ''; S.autosize();
    S.atts.forEach((a) => a.url && URL.revokeObjectURL(a.url));
    S.atts = []; renderAtts();
    S.stick = true; toBottom(true);
    run({ content, attachments: userMsg.attachments.map((a) => a.id) }, userMsg);
  }

  async function run(extra, userMsg) {
    const asst = { role: 'assistant', content: '', model_id: S.modelId, status: 'streaming', meta: {}, _live: true };
    S.messages.push(asst);
    const el = renderMsg(asst, true);
    $('.msg-actions', el).innerHTML = '';
    const md = $('.md', el), statusSlot = $('.status-slot', el), extraEl = $('.extra', el), rSlot = $('.reasoning-slot', el);
    md.innerHTML = `<div class="typing"><span></span><span></span><span></span></div>`;
    S.el.list.appendChild(el); toBottom(true);
    const abort = new AbortController();
    S.streaming = { abort, asstId: null };
    updateSend();
    let pending = false, reasoning = '', rEl = null, gotDelta = false;
    const paint = () => {
      pending = false;
      md.innerHTML = MD.render(asst.content, { streaming: true });
      toBottom();
    };
    const schedule = () => { if (!pending) { pending = true; setTimeout(() => requestAnimationFrame(paint), 50); } };
    const body = { conversation_id: S.conv?.id || null, model_id: S.modelId, mode: S.mode, ...extra };
    if (!S.conv && S.project && S.mode === 'project') body._project = S.project.id;
    try {
      // conversation baru yang terhubung ke project yang sudah ada
      if (!S.conv && S.project) {
        const c = await API.post('/api/conversations', { model_id: S.modelId, mode: S.mode, project_id: S.project.id, title: (extra.content || '').split('\n')[0].slice(0, 70) || 'Percakapan project' });
        S.conv = c.conversation; body.conversation_id = S.conv.id;
      }
      delete body._project;
      await API.stream('/api/chat/stream', body, {
        meta: (d) => {
          S.streaming.asstId = d.assistant_message_id; asst.id = d.assistant_message_id; el.dataset.id = asst.id;
          if (userMsg) userMsg.id = d.user_message_id;
          const mm = App.modelById(d.model?.id);
          if (d.model?.base_model && mm?.family === 'depai') {
            asst.meta.base_model = d.model.base_model;
            const tag = $('.model-tag', el);
            if (tag && !$('[data-base]', tag)) tag.insertAdjacentHTML('beforeend', ` <span class="muted" data-base style="font-weight:400" title="Model dasar yang menjawab">· ${esc(d.model.base_model)}</span>`);
          }
          const isNew = location.hash !== `#/chat/${d.conversation_id}`;
          S.conv = { ...(S.conv || {}), id: d.conversation_id, title: d.title, project_id: d.project_id, mode: S.mode, model_id: S.modelId };
          if (d.project_id && (!S.project || S.project.id !== d.project_id)) loadProject(d.project_id);
          if (isNew) { App.silentNav(`#/chat/${d.conversation_id}`); App.refreshConvs(); renderTopbar(); }
        },
        status: (d) => { statusSlot.innerHTML = `<div class="status-line"><span class="spinner"></span>${esc(d.text)}</div>`; toBottom(); },
        reasoning: (d) => {
          reasoning += d.text;
          if (!rEl) { rEl = h(`<details class="reasoning" open><summary>Proses berpikir model</summary><div class="rtext"></div></details>`); rSlot.appendChild(rEl); }
          $('.rtext', rEl).textContent = reasoning; toBottom();
        },
        delta: (d) => {
          if (!gotDelta) { gotDelta = true; statusSlot.innerHTML = ''; if (rEl) rEl.open = false; }
          asst.content += d.text; schedule();
        },
        files: (d) => { asst.meta.files = d; statusSlot.innerHTML = ''; extraEl.appendChild(changesCard(d)); refreshWorkspace(d.changed || []); App.refreshConvs(); },
        error: (d) => { asst.meta.error = d.message; asst.status = 'error'; statusSlot.innerHTML = ''; extraEl.appendChild(errBox(d.message)); },
        done: (d) => { asst.status = d.status; Object.assign(asst.meta, d.meta || {}); },
      }, abort.signal);
    } catch (e) {
      if (e.name === 'AbortError') { asst.status = 'stopped'; }
      else { asst.status = 'error'; asst.meta.error = e.message; extraEl.appendChild(errBox(e.message)); if (userMsg && !userMsg.id) S.messages.pop(); }
    }
    S.streaming = null;
    statusSlot.innerHTML = '';
    md.innerHTML = MD.render(asst.content);
    if (!asst.content && asst.status === 'stopped') md.innerHTML = '<p class="muted">Generasi dihentikan.</p>';
    if (asst.status === 'stopped') $('.model-tag', el).insertAdjacentHTML('beforeend', ' <span class="badge warn">dihentikan</span>');
    actionsFor(el, asst, true);
    updateSend();
    toBottom();
    App.refreshConvs();
  }

  async function stop() {
    if (!S.streaming) return;
    const st = S.streaming;
    if (st.asstId) API.post(`/api/chat/stop/${st.asstId}`).catch(() => {});
    setTimeout(() => { if (S.streaming === st) st.abort.abort(); }, 1200);
  }

  /* ---------------- workspace panel ---------------- */
  async function loadProject(pid) {
    try { const d = await API.get(`/api/projects/${pid}`); S.project = d.project; S.ws.files = d.files; renderTopbar(); if (S.ws.open) renderWs(); }
    catch {}
  }

  async function openWorkspace(show) {
    if (!S.project) return;
    if (show === false && innerWidth < 1100) { renderTopbar(); return; }
    S.ws.open = true;
    let p = $('.ws-panel', S.el.wrap);
    if (!p) { p = h(`<aside class="ws-panel"></aside>`); S.el.wrap.appendChild(p); }
    p.innerHTML = `<div class="status-line" style="padding:14px"><span class="spinner"></span> Memuat workspace…</div>`;
    try { const d = await API.get(`/api/projects/${S.project.id}`); S.project = d.project; S.ws.files = d.files; } catch (e) { p.innerHTML = `<div class="notice err" style="margin:12px">${esc(e.message)}</div>`; return; }
    renderWs();
  }
  function closeWorkspace() { S.ws.open = false; $('.ws-panel', S.el.wrap)?.remove(); }

  async function refreshWorkspace(changed) {
    changed.forEach((c) => S.ws.changed.add(c.path));
    if (S.project) await loadProject(S.project.id);
    if (S.ws.open) renderWs(); else if (innerWidth >= 1100) openWorkspace(true);
  }

  function renderWs() {
    const p = $('.ws-panel', S.el.wrap); if (!p) return;
    const pr = S.project;
    p.innerHTML = `<div class="ws-head"><div class="row"><div style="min-width:0;flex:1"><div class="nm" style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${esc(pr.name)}</div>
      <div class="muted small">${pr.file_count} file · ${UI.fmtBytes(pr.total_size)} · v${pr.version}${pr.stack ? ' · ' + esc(pr.stack) : ''}</div></div>
      <button class="btn ghost sm icon" data-a="x" title="Tutup">${I.x}</button></div>
      <div class="row" style="margin-top:10px;gap:6px"><button class="btn sm primary" data-a="dl">${I.download} ZIP</button>
      <button class="btn sm" data-a="chk" title="Validasi semua file">${I.check} Cek</button>
      <a class="btn sm ghost" href="#/projects/${pr.id}" title="Buka halaman project">${I.layers}</a>
      <button class="btn sm ghost" data-a="detach" title="Lepas project dari chat">${I.x}</button></div></div>
      <div class="sb-search" style="margin:8px 8px 0"><input class="input" placeholder="Cari file…">${I.search}</div>
      <div class="ws-tree"></div>`;
    $('[data-a="x"]', p).onclick = closeWorkspace;
    $('[data-a="dl"]', p).onclick = (e) => exportZip(pr.id, e.currentTarget);
    $('[data-a="chk"]', p).onclick = () => runCheck(pr.id);
    $('[data-a="detach"]', p).onclick = async () => {
      if (S.conv) await API.patch(`/api/conversations/${S.conv.id}`, { detach_project: true }).catch(() => {});
      S.project = null; if (S.conv) S.conv.project_id = null; closeWorkspace(); if (S.mode === 'project') S.mode = 'code'; renderModeChips(); renderTopbar(); toast('Project dilepas dari percakapan ini');
    };
    const tree = $('.ws-tree', p);
    const draw = (q) => {
      tree.innerHTML = '';
      const files = S.ws.files.filter((f) => !q || f.path.toLowerCase().includes(q));
      if (!files.length) { tree.innerHTML = `<div class="empty small">Belum ada file</div>`; return; }
      let lastDir = null;
      for (const f of files.slice(0, 3000)) {
        const parts = f.path.split('/'); const dir = parts.slice(0, -1).join('/');
        if (dir !== lastDir && dir) { tree.appendChild(h(`<div class="tree-node" style="cursor:default;color:var(--fg-3)">${I.folder}<span>${esc(dir)}/</span></div>`)); }
        lastDir = dir;
        const n = h(`<div class="tree-node ${S.ws.changed.has(f.path) ? 'changed' : ''} ${S.ws.sel === f.path ? 'sel' : ''}" style="padding-left:${dir ? 22 : 8}px" title="${esc(f.path)}">${I.file}<span style="overflow:hidden;text-overflow:ellipsis">${esc(parts[parts.length - 1])}</span><span class="sz">${UI.fmtBytes(f.size)}</span></div>`);
        n.onclick = () => openWsFile(f.path);
        tree.appendChild(n);
      }
    };
    $('.sb-search input', p).oninput = (e) => draw(e.target.value.toLowerCase());
    draw('');
  }

  async function runCheck(pid) {
    const body = h(`<div><div class="status-line"><span class="spinner"></span> Memvalidasi file…</div></div>`);
    UI.modal({ title: 'Validasi project', body, size: 'lg' });
    try {
      const r = await API.post(`/api/projects/${pid}/check`);
      body.innerHTML = Pages.checkReport(r);
    } catch (e) { body.innerHTML = `<div class="notice err">${esc(e.message)}</div>`; }
  }

  async function openWsFile(path) {
    S.ws.sel = path; if (S.ws.open) renderWs();
    Pages.fileEditorModal(S.project.id, path, async () => { await loadProject(S.project.id); });
  }

  window.Chat = { mount, unmount, previewFile, exportZip, changesCard };
})();
