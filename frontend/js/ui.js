/* DEPAI AI — helper UI: ikon, toast, modal, dropdown, format */
(function () {
  const P = (d) => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">${d}</svg>`;
  const I = {
    plus: P('<path d="M12 5v14M5 12h14"/>'),
    search: P('<circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/>'),
    chat: P('<path d="M21 12a8 8 0 0 1-11.8 7L4 20l1-4.6A8 8 0 1 1 21 12Z"/>'),
    folder: P('<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2Z"/>'),
    file: P('<path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8Z"/><path d="M14 3v5h5"/>'),
    files: P('<path d="M15 3H9a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h8a2 2 0 0 0 2-2V7Z"/><path d="M15 3v4h4"/><path d="M5 7v12a2 2 0 0 0 2 2h8"/>'),
    cpu: P('<rect x="5" y="5" width="14" height="14" rx="2"/><rect x="9" y="9" width="6" height="6"/><path d="M9 2v3M15 2v3M9 19v3M15 19v3M2 9h3M2 15h3M19 9h3M19 15h3"/>'),
    grid: P('<rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/>'),
    settings: P('<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1Z"/>'),
    chart: P('<path d="M3 3v18h18"/><path d="m7 15 4-4 3 3 5-6"/>'),
    paperclip: P('<path d="m21 11-8.5 8.5a5 5 0 0 1-7-7L14 4a3.5 3.5 0 0 1 5 5l-8.6 8.6a2 2 0 0 1-2.8-2.8L15.5 7"/>'),
    send: P('<path d="M12 19V5M5 12l7-7 7 7"/>'),
    stop: '<svg viewBox="0 0 24 24" fill="currentColor"><rect x="7" y="7" width="10" height="10" rx="2"/></svg>',
    mic: P('<rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0 0 14 0M12 18v3"/>'),
    copy: P('<rect x="9" y="9" width="12" height="12" rx="2"/><path d="M5 15V5a2 2 0 0 1 2-2h10"/>'),
    check: P('<path d="M20 6 9 17l-5-5"/>'),
    download: P('<path d="M12 3v12M7 10l5 5 5-5M5 21h14"/>'),
    upload: P('<path d="M12 21V9M7 14l5-5 5 5M5 3h14"/>'),
    refresh: P('<path d="M3 12a9 9 0 0 1 15.5-6.3L21 8M21 3v5h-5M21 12a9 9 0 0 1-15.5 6.3L3 16M3 21v-5h5"/>'),
    edit: P('<path d="M12 20h9"/><path d="M16.5 3.5a2.1 2.1 0 1 1 3 3L7 19l-4 1 1-4Z"/>'),
    trash: P('<path d="M3 6h18M8 6V4h8v2M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6"/>'),
    x: P('<path d="M18 6 6 18M6 6l12 12"/>'),
    chevron: P('<path d="m6 9 6 6 6-6"/>'),
    chevronR: P('<path d="m9 6 6 6-6 6"/>'),
    menu: P('<path d="M4 6h16M4 12h16M4 18h16"/>'),
    sidebar: P('<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M9 4v16"/>'),
    more: P('<circle cx="5" cy="12" r="1"/><circle cx="12" cy="12" r="1"/><circle cx="19" cy="12" r="1"/>'),
    code: P('<path d="m16 18 6-6-6-6M8 6l-6 6 6 6"/>'),
    zip: P('<path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8Z"/><path d="M14 3v5h5M10 7h2M10 10h2M10 13h2v3h-2z"/>'),
    globe: P('<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3a14 14 0 0 1 0 18M12 3a14 14 0 0 0 0 18"/>'),
    wand: P('<path d="m15 4 1 2 2 1-2 1-1 2-1-2-2-1 2-1ZM5 19 16 8M19 14l.7 1.3L21 16l-1.3.7L19 18l-.7-1.3L17 16l1.3-.7Z"/>'),
    box: P('<path d="M21 8 12 3 3 8v8l9 5 9-5Z"/><path d="m3 8 9 5 9-5M12 13v8"/>'),
    bug: P('<rect x="7" y="7" width="10" height="13" rx="5"/><path d="M12 7V4M9 4l1 3M15 4l-1 3M3 13h4M17 13h4M4 7l3 3M20 7l-3 3M4 19l3-2M20 19l-3-2"/>'),
    zap: P('<path d="M13 2 4 14h7l-1 8 9-12h-7Z"/>'),
    book: P('<path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20V3H6.5A2.5 2.5 0 0 0 4 5.5Z"/><path d="M4 19.5A2.5 2.5 0 0 0 6.5 22H20v-5"/>'),
    sun: P('<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>'),
    moon: P('<path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8Z"/>'),
    eye: P('<path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12Z"/><circle cx="12" cy="12" r="3"/>'),
    eyeOff: P('<path d="M9.9 4.24A9.1 9.1 0 0 1 12 4c6.4 0 10 8 10 8a17.6 17.6 0 0 1-2.16 3.19M6.6 6.6A17.6 17.6 0 0 0 2 12s3.6 8 10 8a9.7 9.7 0 0 0 5.4-1.6"/><path d="M14.1 14.1a3 3 0 1 1-4.2-4.2M2 2l20 20"/>'),
    logout: P('<path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4M16 17l5-5-5-5M21 12H9"/>'),
    key: P('<circle cx="7.5" cy="15.5" r="4.5"/><path d="m10.7 12.3 9.3-9.3M17 6l3 3M14 9l2 2"/>'),
    db: P('<ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v14c0 1.7 3.6 3 8 3s8-1.3 8-3V5M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3"/>'),
    shield: P('<path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10Z"/>'),
    hdd: P('<rect x="2" y="13" width="20" height="8" rx="2"/><path d="M2 15 5.5 4h13L22 15M6 17h.01M10 17h.01"/>'),
    gauge: P('<path d="M12 14l4-4"/><path d="M3.3 19a10 10 0 1 1 17.4 0"/>'),
    palette: P('<circle cx="13.5" cy="6.5" r="1"/><circle cx="17.5" cy="10.5" r="1"/><circle cx="8.5" cy="7.5" r="1"/><circle cx="6.5" cy="12.5" r="1"/><path d="M12 2a10 10 0 0 0 0 20c1 0 1.6-.8 1.6-1.7 0-.4-.2-.8-.4-1.1-.3-.3-.4-.7-.4-1.1 0-.9.8-1.7 1.7-1.7h2A5.6 5.6 0 0 0 22 11c0-5-4.5-9-10-9Z"/>'),
    info: P('<circle cx="12" cy="12" r="9"/><path d="M12 16v-4M12 8h.01"/>'),
    alert: P('<path d="M10.3 3.9 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0ZM12 9v4M12 17h.01"/>'),
    user: P('<circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/>'),
    pin: P('<path d="M12 17v5M9 3h6l-1 7 4 3v2H6v-2l4-3Z"/>'),
    play: P('<path d="m6 4 14 8-14 8Z"/>'),
    history: P('<path d="M3 12a9 9 0 1 0 3-6.7L3 8M3 3v5h5M12 7v5l3 3"/>'),
    image: P('<rect x="3" y="3" width="18" height="18" rx="2"/><circle cx="9" cy="9" r="2"/><path d="m21 15-5-5L5 21"/>'),
    arrowDown: P('<path d="M12 5v14M5 12l7 7 7-7"/>'),
    sparkle: P('<path d="M12 3l1.9 5.6L19.5 10.5l-5.6 1.9L12 18l-1.9-5.6L4.5 10.5l5.6-1.9Z"/>'),
    layers: P('<path d="m12 2 10 5-10 5L2 7Z"/><path d="m2 17 10 5 10-5M2 12l10 5 10-5"/>'),
  };

  const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));
  const h = (html) => { const t = document.createElement('template'); t.innerHTML = html.trim(); return t.content.firstElementChild; };

  function fmtBytes(n) {
    n = Number(n || 0);
    if (n < 1024) return n + ' B';
    const u = ['KB', 'MB', 'GB', 'TB']; let i = -1;
    do { n /= 1024; i++; } while (n >= 1024 && i < u.length - 1);
    return n.toFixed(n < 10 ? 1 : 0) + ' ' + u[i];
  }
  function fmtNum(n) { return new Intl.NumberFormat('id-ID').format(Number(n || 0)); }
  function timeAgo(iso) {
    if (!iso) return '-';
    const s = (Date.now() - new Date(iso).getTime()) / 1000;
    if (s < 60) return 'baru saja';
    if (s < 3600) return Math.floor(s / 60) + ' mnt lalu';
    if (s < 86400) return Math.floor(s / 3600) + ' jam lalu';
    if (s < 86400 * 7) return Math.floor(s / 86400) + ' hari lalu';
    return new Date(iso).toLocaleDateString('id-ID', { day: 'numeric', month: 'short', year: 'numeric' });
  }
  function fmtDate(iso) { return iso ? new Date(iso).toLocaleString('id-ID', { dateStyle: 'medium', timeStyle: 'short' }) : '-'; }

  function toast(msg, type = 'ok', ms = 3600) {
    const t = h(`<div class="toast ${type === 'err' ? 'err' : ''}">${type === 'err' ? I.alert : I.check}<div>${esc(msg)}</div></div>`);
    $('#toasts').appendChild(t);
    setTimeout(() => { t.style.transition = 'opacity .25s, transform .25s'; t.style.opacity = '0'; t.style.transform = 'translateY(6px)'; setTimeout(() => t.remove(), 260); }, ms);
  }

  function modal({ title, body, foot, size = '', onClose } = {}) {
    const back = h(`<div class="modal-back"><div class="modal ${size}" role="dialog" aria-modal="true">
      <div class="modal-head"><h3>${esc(title || '')}</h3><button class="btn ghost icon sm" data-x aria-label="Tutup">${I.x}</button></div>
      <div class="modal-body"></div>${foot ? '<div class="modal-foot"></div>' : ''}</div></div>`);
    const bodyEl = $('.modal-body', back);
    if (typeof body === 'string') bodyEl.innerHTML = body; else if (body) bodyEl.appendChild(body);
    if (foot) { const f = $('.modal-foot', back); if (typeof foot === 'string') f.innerHTML = foot; else f.appendChild(foot); }
    const close = () => { back.style.transition = 'opacity .18s'; back.style.opacity = '0'; setTimeout(() => back.remove(), 180); document.removeEventListener('keydown', onKey); onClose && onClose(); };
    const onKey = (e) => { if (e.key === 'Escape') close(); };
    back.addEventListener('mousedown', (e) => { if (e.target === back) close(); });
    $('[data-x]', back).onclick = close;
    document.addEventListener('keydown', onKey);
    $('#modal-root').appendChild(back);
    setTimeout(() => { const f = $('input, textarea', bodyEl); f && f.focus(); }, 50);
    return { el: back, body: bodyEl, close };
  }

  function confirmBox(title, text, okLabel = 'Hapus', danger = true) {
    return new Promise((resolve) => {
      const foot = h(`<div class="row"><button class="btn" data-c>Batal</button><button class="btn ${danger ? 'danger' : 'primary'}" data-o>${esc(okLabel)}</button></div>`);
      const m = modal({ title, body: `<p class="muted" style="margin:0">${esc(text)}</p>`, foot, onClose: () => resolve(false) });
      $('[data-c]', foot).onclick = () => m.close();
      $('[data-o]', foot).onclick = () => { resolve(true); m.close(); };
    });
  }

  function promptBox(title, label, value = '') {
    return new Promise((resolve) => {
      const body = h(`<div><label class="label">${esc(label)}</label><input class="input" value="${esc(value)}"></div>`);
      const foot = h(`<div class="row"><button class="btn" data-c>Batal</button><button class="btn primary" data-o>Simpan</button></div>`);
      let done = false;
      const m = modal({ title, body, foot, onClose: () => { if (!done) resolve(null); } });
      const inp = $('input', body);
      const ok = () => { done = true; resolve(inp.value.trim()); m.close(); };
      inp.addEventListener('keydown', (e) => { if (e.key === 'Enter') ok(); });
      $('[data-c]', foot).onclick = () => m.close();
      $('[data-o]', foot).onclick = ok;
    });
  }

  let openDD = null;
  function dropdown(anchor, content, { align = 'left', width } = {}) {
    closeDropdown();
    const dd = typeof content === 'string' ? h(`<div class="dropdown">${content}</div>`) : content;
    dd.classList.add('dropdown');
    if (width) dd.style.width = width + 'px';
    document.body.appendChild(dd);
    const r = anchor.getBoundingClientRect();
    const ddr = dd.getBoundingClientRect();
    let left = align === 'right' ? r.right - ddr.width : r.left;
    left = Math.max(8, Math.min(left, innerWidth - ddr.width - 8));
    let top = r.bottom + 6;
    if (top + ddr.height > innerHeight - 8) top = Math.max(8, r.top - ddr.height - 6);
    dd.style.left = left + 'px'; dd.style.top = top + 'px'; dd.style.position = 'fixed';
    openDD = dd;
    setTimeout(() => document.addEventListener('mousedown', outside), 0);
    function outside(e) { if (!dd.contains(e.target) && !anchor.contains(e.target)) closeDropdown(); }
    dd._outside = outside;
    return dd;
  }
  function closeDropdown() { if (openDD) { document.removeEventListener('mousedown', openDD._outside); openDD.remove(); openDD = null; } }

  async function copyText(text, btn) {
    try { await navigator.clipboard.writeText(text); }
    catch { const ta = document.createElement('textarea'); ta.value = text; document.body.appendChild(ta); ta.select(); document.execCommand('copy'); ta.remove(); }
    if (btn) { const old = btn.innerHTML; btn.innerHTML = I.check + (btn.dataset.label ? ' Disalin' : ''); setTimeout(() => (btn.innerHTML = old), 1400); }
  }
  function downloadBlob(blob, name) {
    const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = name; document.body.appendChild(a); a.click();
    setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 500);
  }
  const EXT = { python: 'py', py: 'py', javascript: 'js', js: 'js', typescript: 'ts', ts: 'ts', tsx: 'tsx', jsx: 'jsx', html: 'html', css: 'css', json: 'json',
    php: 'php', java: 'java', c: 'c', cpp: 'cpp', 'c++': 'cpp', csharp: 'cs', cs: 'cs', go: 'go', rust: 'rs', rs: 'rs', sql: 'sql', bash: 'sh', sh: 'sh', shell: 'sh',
    yaml: 'yml', yml: 'yml', markdown: 'md', md: 'md', xml: 'xml', vue: 'vue', dockerfile: 'Dockerfile', toml: 'toml', ini: 'ini', kotlin: 'kt', ruby: 'rb', swift: 'swift', dart: 'dart' };
  const langExt = (l) => EXT[(l || '').toLowerCase()] || 'txt';
  const initials = (n) => (n || '?').split(/\s+/).map((x) => x[0]).slice(0, 2).join('').toUpperCase();

  /* Tombol mata pada semua input password di dalam container (tampilkan / sembunyikan). */
  function pwToggle(container) {
    $$('input[type=password]', container).forEach((inp) => {
      if (inp.dataset.pw) return;
      inp.dataset.pw = '1';
      const wrap = h('<div class="pw-wrap"></div>');
      if (inp.style.cssText) { wrap.style.cssText = inp.style.cssText; inp.style.cssText = ''; }
      inp.parentNode.insertBefore(wrap, inp); wrap.appendChild(inp);
      const b = h(`<button type="button" class="pw-eye" aria-label="Tampilkan password" title="Tampilkan password" aria-pressed="false">${I.eye}</button>`);
      b.onclick = () => {
        const show = inp.type === 'password';
        inp.type = show ? 'text' : 'password';
        b.innerHTML = show ? I.eyeOff : I.eye;
        b.setAttribute('aria-pressed', String(show));
        b.title = show ? 'Sembunyikan password' : 'Tampilkan password';
        b.setAttribute('aria-label', b.title);
        inp.focus({ preventScroll: true });
        try { const n = inp.value.length; inp.setSelectionRange(n, n); } catch {}
      };
      wrap.appendChild(b);
    });
  }

  /* Tombol mode gelap / terang. Memanggil App.applyTheme agar tersimpan (localStorage + akun bila login). */
  function themeButton(cls = 'btn ghost icon') {
    const cur = () => document.documentElement.dataset.theme === 'light' ? 'light' : 'dark';
    const b = h(`<button type="button" class="${cls} theme-btn"></button>`);
    const sync = () => { const t = cur(); b.innerHTML = t === 'dark' ? I.sun : I.moon; b.title = t === 'dark' ? 'Ganti ke mode terang' : 'Ganti ke mode gelap'; b.setAttribute('aria-label', b.title); };
    b.onclick = () => { window.App.applyTheme(cur() === 'dark' ? 'light' : 'dark', true); };
    const onTheme = () => (b.isConnected ? sync() : document.removeEventListener('depai:theme', onTheme));
    document.addEventListener('depai:theme', onTheme);
    sync();
    return b;
  }

  window.UI = { I, esc, $, $$, h, fmtBytes, fmtNum, timeAgo, fmtDate, toast, modal, confirmBox, promptBox, dropdown, closeDropdown, copyText, downloadBlob, langExt, initials, pwToggle, themeButton };
})();
