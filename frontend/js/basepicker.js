/* DEPAI AI — pemilih model dasar (OpenRouter) untuk DEPAI V2 / V2.0.
   Daftar model diambil dari backend (/api/openrouter/models → proxy katalog resmi OpenRouter). */
(function () {
  const { I, esc, $, $$, h, toast } = UI;

  // Pintasan populer — hanya ditampilkan bila ID-nya memang ada di katalog OpenRouter saat ini.
  const QUICK = [
    ['anthropic/claude-opus-5.5', 'Claude Opus 5.5'], ['anthropic/claude-sonnet-5.5', 'Claude Sonnet 5.5'],
    ['openai/gpt-6.2-sol', 'ChatGPT GPT-6.2 Sol'], ['openai/gpt-6.2-astra', 'ChatGPT GPT-6.2 Astra'],
    ['deepseek/deepseek-v4-pro-0813', 'DeepSeek V4 Pro'], ['deepseek/deepseek-v4.1-flash', 'DeepSeek V4.1 Flash'],
    ['google/gemini-4-carbon', 'Gemini 4 Carbon'], ['x-ai/grok-4.7', 'Grok 4.7'],
    ['moonshotai/kimi-k3.1-pro', 'Kimi K3.1 Pro'], ['qwen/qwen3.8-max-prime', 'Qwen 3.8 Max'],
  ];
  const TOP_VENDORS = ['anthropic', 'openai', 'deepseek', 'google', 'x-ai', 'qwen', 'moonshotai', 'mistralai', 'meta-llama', 'z-ai'];
  let CACHE = null;

  function shortName(m) {
    if (!m) return '';
    const n = m.base_model_name || m.base_model || '';
    return n.includes(': ') ? n.split(': ').slice(1).join(': ') : n.split('/').pop();
  }
  const price = (v) => (v == null ? '?' : v === 0 ? 'gratis' : `$${v < 1 ? v.toFixed(2) : v.toFixed(v < 10 ? 2 : 0)}`);
  const ctx = (n) => (!n ? '' : n >= 1e6 ? `${(n / 1e6).toFixed(n % 1e6 ? 1 : 0)}M` : `${Math.round(n / 1000)}K`);

  async function load(force) {
    if (CACHE && !force) return CACHE;
    CACHE = await API.get('/api/openrouter/models');
    return CACHE;
  }

  async function open(modelId, { onDone } = {}) {
    const m = App.modelById(modelId);
    if (!m || !m.switchable) return toast('Model ini tidak mendukung penggantian model dasar', 'err');
    const body = h(`<div class="bp">
      <div class="notice" style="margin-top:0">${esc(m.display_name)} tetap memakai system prompt, tools, dan fitur DEPAI — yang berubah hanya model AI dasarnya, dipanggil lewat OpenRouter dengan API key OpenRouter Anda. Harga per 1 juta token mengikuti OpenRouter.</div>
      <div class="bp-cur small">Saat ini: <b>${esc(shortName(m))}</b> <span class="mono muted">${esc(m.base_model)}</span> ${m.base_source === 'user' ? '<span class="badge accent">pilihan Anda</span>' : '<span class="badge">default</span>'}</div>
      <div class="bp-quick"></div>
      <input class="input" type="search" placeholder="Cari model… (mis. claude, gpt, deepseek, gemini, grok, llama)" aria-label="Cari model">
      <div class="bp-vendors"></div>
      <div class="bp-list"><div class="status-line"><span class="spinner"></span> Memuat daftar model dari OpenRouter…</div></div></div>`);
    const foot = h(`<div class="row" style="width:100%"><span class="muted small bp-count"></span><span class="spacer"></span>
      ${m.base_source === 'user' ? `<button class="btn" data-a="reset">Kembali ke default (${esc(m.default_base_model)})</button>` : ''}</div>`);
    const md = UI.modal({ title: `Model dasar ${m.display_name}`, body, foot, size: 'bp-modal' });
    const st = { q: '', vendor: '' };

    async function choose(id) {
      try {
        const r = await API.put(`/api/models/${m.id}/base`, { base_model: id });
        await App.loadModels();
        toast(`${m.display_name} sekarang memakai ${r.base_model_name || r.base_model}`, 'ok');
        md.close(); onDone && onDone(r);
      } catch (e) { toast(e.message, 'err'); }
    }
    const rs = $('[data-a="reset"]', foot);
    if (rs) rs.onclick = () => choose(null);

    let data;
    try { data = await load(); } catch (e) { $('.bp-list', body).innerHTML = `<div class="notice err">${esc(e.message)}</div>`; return; }
    const ids = new Set(data.models.map((x) => x.id));
    const quick = QUICK.filter(([id]) => ids.has(id));
    $('.bp-quick', body).innerHTML = quick.length ? `<div class="label" style="margin-bottom:6px">Ganti cepat</div><div class="row wrap" style="gap:6px">${quick.map(([id, n]) => `<button class="mode-chip ${id === m.base_model ? 'on' : ''}" data-q="${esc(id)}">${esc(n)}</button>`).join('')}</div>` : '';
    $$('[data-q]', body).forEach((b) => (b.onclick = () => choose(b.dataset.q)));
    const vlist = [...data.vendors].sort((a, b) => (TOP_VENDORS.indexOf(a.id) + 1 || 99) - (TOP_VENDORS.indexOf(b.id) + 1 || 99) || b.count - a.count);
    const vbox = $('.bp-vendors', body);
    const renderVendors = () => {
      vbox.innerHTML = [['', `Semua (${data.total})`], ...vlist.slice(0, 14).map((v) => [v.id, `${v.label} (${v.count})`])]
        .map(([id, n]) => `<button class="mode-chip ${st.vendor === id ? 'on' : ''}" data-v="${esc(id)}">${esc(n)}</button>`).join('');
      $$('[data-v]', vbox).forEach((b) => (b.onclick = () => { st.vendor = b.dataset.v; renderVendors(); renderList(); }));
    };
    const list = $('.bp-list', body);
    function renderList() {
      const q = st.q.toLowerCase();
      const res = data.models.filter((x) => (!st.vendor || x.vendor === st.vendor) && (!q || x.id.toLowerCase().includes(q) || x.name.toLowerCase().includes(q)));
      $('.bp-count', foot).textContent = `${res.length} model`;
      if (!res.length) { list.innerHTML = '<div class="muted small" style="padding:16px">Tidak ada model yang cocok.</div>'; return; }
      list.innerHTML = res.slice(0, 200).map((x) => `<button class="dd-item ${x.id === m.base_model ? 'sel' : ''}" data-id="${esc(x.id)}">
        <span style="flex:1;min-width:0"><span class="nm">${esc(x.name)}${x.id === m.base_model ? ` <span style="color:var(--accent);display:inline-flex">${I.check}</span>` : ''}</span>
        <span class="ds mono">${esc(x.id)}</span>
        <span class="ds" style="display:block;margin-top:2px">${x.context_length ? `Konteks ${ctx(x.context_length)}` : ''}${x.max_output ? ` · output ${ctx(x.max_output)}` : ''} · ${x.free ? 'gratis' : `${price(x.prompt_per_m)} in / ${price(x.completion_per_m)} out per 1M`}${x.vision ? ' · <span class="badge info">vision</span>' : ''}${x.reasoning ? ' · <span class="badge">reasoning</span>' : ''}</span></span></button>`).join('') +
        (res.length > 200 ? `<div class="muted small" style="padding:10px">Menampilkan 200 dari ${res.length}. Persempit pencarian.</div>` : '');
      $$('[data-id]', list).forEach((b) => (b.onclick = () => choose(b.dataset.id)));
    }
    const inp = $('input[type=search]', body);
    inp.oninput = () => { st.q = inp.value.trim(); renderList(); };
    renderVendors(); renderList();
    setTimeout(() => inp.focus(), 50);
  }

  window.BasePicker = { open, shortName };
})();
