/* DEPAI AI — render Markdown: GFM, tabel, math (KaTeX), syntax highlight, kartu file, sanitasi */
(function () {
  const { I, esc } = UI;
  const hasKatex = () => typeof katex !== 'undefined';
  const renderMath = (tex, display) => {
    if (!hasKatex()) return `<code>${esc(tex)}</code>`;
    try { return katex.renderToString(tex, { displayMode: display, throwOnError: false, output: 'htmlAndMathml' }); }
    catch { return `<code>${esc(tex)}</code>`; }
  };

  function highlight(code, lang) {
    if (typeof hljs === 'undefined') return esc(code);
    try {
      if (lang && hljs.getLanguage(lang)) return hljs.highlight(code, { language: lang, ignoreIllegals: true }).value;
      if (code.length < 20000) return hljs.highlightAuto(code).value;
    } catch {}
    return esc(code);
  }

  function codeBlock(code, lang, { filename } = {}) {
    const l = (lang || '').split(/\s+/)[0].toLowerCase();
    const name = filename || `depai-snippet.${UI.langExt(l)}`;
    return `<div class="code-block"><div class="code-head"><span class="lang">${esc(l || 'text')}</span>
      <button class="btn ghost sm" data-act="copy-code" data-label="1" title="Salin kode">${I.copy} Salin</button>
      <button class="btn ghost sm icon" data-act="dl-code" data-name="${esc(name)}" title="Unduh kode">${I.download}</button></div>
      <pre><code class="hljs language-${esc(l || 'plaintext')}">${highlight(code.replace(/\n$/, ''), l)}</code></pre></div>`;
  }

  if (typeof marked !== 'undefined') {
    const renderer = new marked.Renderer();
    renderer.code = (code, info) => codeBlock(code, info);
    marked.use({ gfm: true, breaks: false, renderer });
    marked.use({
      extensions: [
        { name: 'mathBlock', level: 'block',
          start(src) { const a = src.indexOf('$$'), b = src.indexOf('\\['); const c = [a, b].filter((x) => x >= 0); return c.length ? Math.min(...c) : undefined; },
          tokenizer(src) {
            const m = /^\$\$([\s\S]+?)\$\$/.exec(src) || /^\\\[([\s\S]+?)\\\]/.exec(src);
            if (m) return { type: 'mathBlock', raw: m[0], text: m[1].trim() };
          },
          renderer(t) { return `<div class="math-block">${renderMath(t.text, true)}</div>`; } },
        { name: 'mathInline', level: 'inline',
          start(src) { const a = src.indexOf('$'), b = src.indexOf('\\('); const c = [a, b].filter((x) => x >= 0); return c.length ? Math.min(...c) : undefined; },
          tokenizer(src) {
            const m = /^\$\$([^$]+?)\$\$/.exec(src) || /^\$(?![\s$])([^$\n]+?)(?<![\s\\])\$(?![\d])/.exec(src) || /^\\\(([\s\S]+?)\\\)/.exec(src);
            if (m) return { type: 'mathInline', raw: m[0], text: m[1].trim(), display: m[0].startsWith('$$') };
          },
          renderer(t) { return renderMath(t.text, !!t.display); } },
      ],
    });
  }

  if (typeof DOMPurify !== 'undefined') {
    DOMPurify.addHook('afterSanitizeAttributes', (node) => {
      if (node.tagName === 'A' && node.getAttribute('href')) { node.setAttribute('target', '_blank'); node.setAttribute('rel', 'noopener noreferrer'); }
    });
  }

  const FILE_RE = /<depai_file\s+path="([^"]+)"\s*>\n?([\s\S]*?)<\/depai_file>/g;
  const DEL_RE = /<depai_delete\s+path="([^"]+)"\s*\/?>/g;
  const CARD_RE = /<depai-file-card\s+path="([^"]+)"(?:\s+lines="(\d+)")?(?:\s+deleted="1")?\s*><\/depai-file-card>/g;

  function fileCard(f) {
    const ext = (f.path.split('.').pop() || '').toLowerCase();
    let badge;
    if (f.deleted) badge = `<span class="badge err">dihapus</span>`;
    else if (f.partial) badge = `<span class="badge accent"><span class="spinner" style="width:10px;height:10px"></span> menulis…</span>`;
    else badge = `<span class="badge">${f.lines ?? (f.content || '').split('\n').length} baris</span>`;
    const icon = f.deleted ? I.trash : I.file;
    if (f.content == null || f.deleted) {
      return `<div class="file-card"><summary style="cursor:default"><span class="fi">${icon}</span><span class="fp">${esc(f.path)}</span>${badge}</summary></div>`;
    }
    return `<details class="file-card"${f.partial ? ' open' : ''}><summary><span class="fi">${icon}</span><span class="fp">${esc(f.path)}</span>${badge}${I.chevron.replace('<svg', '<svg style="width:15px;height:15px;color:var(--fg-3)"')}</summary>
      ${codeBlock(f.content, ext, { filename: f.path.split('/').pop() })}</details>`;
  }

  /** text → HTML aman. opts.streaming: tangani blok file yang belum ditutup. */
  function render(text, opts = {}) {
    if (!text) return '';
    const files = [];
    const ph = (f) => { files.push(f); return `\n\nDEPAIFILEX${files.length - 1}X\n\n`; };
    let t = String(text);
    t = t.replace(FILE_RE, (_, p, c) => ph({ path: p, content: c.replace(/\n$/, '') }));
    t = t.replace(DEL_RE, (_, p) => ph({ path: p, deleted: true }));
    t = t.replace(CARD_RE, (m, p, lines) => ph({ path: p, lines: lines ? +lines : null, deleted: /deleted="1"/.test(m) }));
    const open = /<depai_file\s+path="([^"]+)"\s*>\n?([\s\S]*)$/.exec(t);
    if (open) t = t.slice(0, open.index) + ph({ path: open[1], content: open[2], partial: !!opts.streaming });
    if (opts.streaming) t = t.replace(/<depai[_-]?[^>\n]*$/, '');
    let html;
    try { html = typeof marked !== 'undefined' ? marked.parse(t) : `<p>${esc(t).replace(/\n/g, '<br>')}</p>`; }
    catch { html = `<p>${esc(t).replace(/\n/g, '<br>')}</p>`; }
    if (typeof DOMPurify !== 'undefined') {
      html = DOMPurify.sanitize(html, { ADD_ATTR: ['target', 'data-act', 'data-name', 'data-label'], FORBID_TAGS: ['style', 'form', 'input'] });
    }
    return html.replace(/(?:<p>)?DEPAIFILEX(\d+)X(?:<\/p>)?/g, (_, i) => fileCard(files[+i]));
  }

  // delegasi: salin / unduh kode di mana pun
  document.addEventListener('click', (e) => {
    const b = e.target.closest('[data-act="copy-code"],[data-act="dl-code"]');
    if (!b) return;
    const code = b.closest('.code-block').querySelector('pre code').textContent;
    if (b.dataset.act === 'copy-code') UI.copyText(code, b);
    else UI.downloadBlob(new Blob([code], { type: 'text/plain;charset=utf-8' }), b.dataset.name || 'snippet.txt');
  });

  window.MD = { render, codeBlock, highlight };
})();
