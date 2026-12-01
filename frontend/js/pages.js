/* DEPAI AI — halaman: Projects, Builder, Scraper, File Library, AI Models, Explore Tools, Dashboard */
(function () {
  const { I, esc, $, $$, h, toast } = UI;
  const SRC = { zip: 'ZIP', builder: 'Builder', scraper: 'Scraper', chat: 'Chat' };
  const JOB = { zip_import: 'Import ZIP', generate: 'Generate project', edit: 'Edit AI', fix: 'Perbaiki bug', optimize: 'Optimasi', explain: 'Jelaskan kode', scraper: 'Generate scraper' };
  const JST = { queued: ['info', 'Antre'], running: ['accent', 'Berjalan'], succeeded: ['ok', 'Selesai'], failed: ['err', 'Gagal'], cancelled: ['warn', 'Dibatalkan'] };
  const jobBadge = (s) => `<span class="badge ${JST[s]?.[0] || ''}">${JST[s]?.[1] || esc(s)}</span>`;
  let timers = [];
  const charts = [];
  function cleanup() { timers.forEach(clearInterval); timers = []; charts.splice(0).forEach((c) => c.destroy()); }

  function head(title, sub, actions = '') {
    return `<div class="page-head"><div style="flex:1;min-width:240px"><h1>${title}</h1>${sub ? `<p>${sub}</p>` : ''}</div><div class="row wrap">${actions}</div></div>`;
  }

  function modelSelect(sel, name = 'model_id') {
    const opts = App.models.map((m) => `<option value="${esc(m.id)}" ${m.id === sel ? 'selected' : ''}>${esc(m.display_name)}${m.availability !== 'online' ? ` — ${m.availability === 'no_key' ? 'belum ada API key' : m.availability === 'untested' ? 'belum dites' : m.availability}` : ''}</option>`).join('');
    return `<select class="select" name="${name}">${opts}</select>`;
  }

  /* ---------------- laporan validasi ---------------- */
  function checkReport(r) {
    const errs = r.results.filter((x) => x.status === 'error');
    const okc = r.results.filter((x) => x.status === 'ok').length;
    const tools = Object.entries(r.tools || {}).map(([k, v]) => `<span class="badge ${v ? 'ok' : ''}">${esc(k)} ${v ? '✓' : '—'}</span>`).join(' ');
    return `<div class="row wrap" style="margin-bottom:12px">${r.ok ? '<span class="badge ok">Semua lulus</span>' : `<span class="badge err">${r.errors} error</span>`}
      <span class="muted small">${r.checked} file dicek · ${okc} OK · ${r.results.length - r.checked} dilewati (tidak ada validator)</span></div>
      <div class="small muted" style="margin-bottom:10px">Validator tersedia: ${tools}</div>
      ${errs.map((e) => `<div class="check-err"><b>${esc(e.path)}</b> [${esc(e.tool || '')}]\n${esc(e.message)}</div>`).join('')}
      ${(r.warnings || []).map((w) => `<div class="small" style="color:var(--warn);margin:4px 0">⚠ ${esc(w)}</div>`).join('')}
      ${!errs.length && !(r.warnings || []).length ? '<div class="muted">Tidak ada error sintaks atau masalah struktur yang terdeteksi.</div>' : ''}`;
  }

  /* ---------------- editor file (modal) ---------------- */
  async function fileEditorModal(pid, path, onSaved) {
    const body = h(`<div><div class="status-line"><span class="spinner"></span> Memuat ${esc(path)}…</div></div>`);
    const foot = h(`<div class="row wrap" style="width:100%"><button class="btn danger sm" data-a="del">${I.trash} Hapus</button><div class="spacer"></div>
      <button class="btn sm" data-a="dl">${I.download} Unduh</button><button class="btn sm" data-a="view">${I.code} Highlight</button><button class="btn sm primary" data-a="save" disabled>Simpan</button></div>`);
    const m = UI.modal({ title: path, body, foot, size: 'lg' });
    let d;
    try { d = await API.get(`/api/projects/${pid}/file?path=${encodeURIComponent(path)}`); }
    catch (e) { body.innerHTML = `<div class="notice err">${esc(e.message)}</div>`; return; }
    if (d.binary) { body.innerHTML = `<div class="empty">${I.file}<div>File biner (${UI.fmtBytes(d.size)}) — tidak dapat diedit di browser.</div></div>`; $('[data-a="save"]', foot).remove(); $('[data-a="view"]', foot).remove(); $('[data-a="dl"]', foot).remove(); }
    else {
      body.innerHTML = `<div class="row small muted" style="margin-bottom:8px"><span class="badge">${esc(d.language || 'text')}</span>${UI.fmtBytes(d.size)} · ${d.content.split('\n').length} baris</div><textarea class="editor" spellcheck="false"></textarea>`;
      const ed = $('textarea', body); ed.value = d.content;
      const save = $('[data-a="save"]', foot);
      ed.addEventListener('input', () => (save.disabled = ed.value === d.content));
      ed.addEventListener('keydown', (e) => {
        if (e.key === 'Tab') { e.preventDefault(); const s = ed.selectionStart; ed.setRangeText('    ', s, ed.selectionEnd, 'end'); ed.dispatchEvent(new Event('input')); }
        if ((e.ctrlKey || e.metaKey) && e.key === 's') { e.preventDefault(); if (!save.disabled) save.click(); }
      });
      save.onclick = async () => {
        save.disabled = true; save.innerHTML = '<span class="spinner"></span>';
        try {
          const r = await API.put(`/api/projects/${pid}/file`, { path, content: ed.value });
          d.content = ed.value;
          const bad = r.checks && !r.checks.ok ? r.checks.results.filter((x) => x.status === 'error') : [];
          toast(bad.length ? `Tersimpan (v${r.version}) — validasi: ${bad[0].message.slice(0, 120)}` : `Tersimpan sebagai versi v${r.version}`, bad.length ? 'err' : 'ok', 5000);
          onSaved && onSaved(r);
        } catch (e) { toast(e.message, 'err'); save.disabled = false; }
        save.innerHTML = 'Simpan';
      };
      $('[data-a="dl"]', foot).onclick = () => UI.downloadBlob(new Blob([ed.value], { type: 'text/plain' }), path.split('/').pop());
      let hl = false;
      $('[data-a="view"]', foot).onclick = (e) => {
        hl = !hl; e.currentTarget.innerHTML = hl ? `${I.edit} Edit` : `${I.code} Highlight`;
        const prev = $('.code-block', body); if (prev) prev.remove();
        ed.classList.toggle('hidden', hl);
        if (hl) ed.insertAdjacentHTML('afterend', MD.codeBlock(ed.value, d.language, { filename: path.split('/').pop() }));
      };
    }
    $('[data-a="del"]', foot).onclick = async () => {
      if (!(await UI.confirmBox('Hapus file?', `${path} akan dihapus (snapshot versi sebelumnya tetap tersimpan untuk rollback).`))) return;
      try { await API.del(`/api/projects/${pid}/file?path=${encodeURIComponent(path)}`); toast('File dihapus'); m.close(); onSaved && onSaved(); }
      catch (e) { toast(e.message, 'err'); }
    };
  }

  /* ---------------- monitor job (polling) ---------------- */
  function jobMonitor(container, jobId, { onDone } = {}) {
    container.innerHTML = `<div class="card" style="display:grid;gap:12px"><div class="row"><b class="jt">Memuat job…</b><span class="js"></span><div class="spacer"></div>
      <button class="btn sm danger hidden" data-a="cancel">${I.stop} Batalkan</button></div>
      <div class="progress"><span style="width:0%"></span></div><div class="job-log"></div>
      <details class="live-wrap hidden"><summary class="small muted" style="cursor:pointer">Output model (live)</summary><div class="live-out" style="margin-top:8px"></div></details>
      <div class="job-result"></div></div>`;
    const logEl = $('.job-log', container);
    let finished = false, lastLogs = -1;
    $('[data-a="cancel"]', container).onclick = async () => { try { await API.post(`/api/jobs/${jobId}/cancel`); toast('Pembatalan diminta'); } catch (e) { toast(e.message, 'err'); } };
    const tick = async () => {
      if (finished) return;
      let j;
      try { j = (await API.get(`/api/jobs/${jobId}`)).job; } catch (e) { logEl.innerHTML += `<div style="color:var(--err)">${esc(e.message)}</div>`; return; }
      $('.jt', container).textContent = JOB[j.type] || j.type;
      $('.js', container).innerHTML = jobBadge(j.status);
      $('.progress span', container).style.width = (j.progress || 0) + '%';
      $('[data-a="cancel"]', container).classList.toggle('hidden', !['queued', 'running'].includes(j.status));
      if ((j.logs || []).length !== lastLogs) {
        lastLogs = j.logs.length;
        logEl.innerHTML = (j.logs.length ? j.logs : [{ t: '', msg: j.status === 'queued' ? 'Menunggu worker…' : '…' }]).map((l) => `<div><span class="t">${esc(l.t)}</span>${esc(l.msg)}</div>`).join('');
        logEl.scrollTop = logEl.scrollHeight;
      }
      const live = j.result?.live;
      if (live) { const w = $('.live-wrap', container); w.classList.remove('hidden'); const lo = $('.live-out', container); lo.textContent = live.slice(-6000); lo.scrollTop = lo.scrollHeight; }
      if (['succeeded', 'failed', 'cancelled'].includes(j.status)) {
        finished = true; clearInterval(iv);
        $('.live-wrap', container).classList.add('hidden');
        const res = $('.job-result', container);
        if (j.status === 'failed') res.innerHTML = `<div class="err-box">${I.alert}<div>${esc(j.error || 'Job gagal')}</div></div>`;
        if (j.status === 'succeeded') {
          const r = j.result || {};
          if (r.explanation) res.appendChild(h(`<div class="md card" style="background:var(--bg)">${MD.render(r.explanation)}</div>`));
          if ((r.changed || []).length || r.checks) {
            res.appendChild(Chat.changesCard({ applied: true, changed: r.changed || [], checks: r.checks, warnings: r.warnings, errors: r.errors, version: r.version }, j.project_id));
          }
          if (r.sandbox && r.sandbox.status !== 'skipped') res.appendChild(h(`<div class="small muted" style="margin-top:8px">Sandbox test: <span class="badge ${r.sandbox.status === 'passed' ? 'ok' : r.sandbox.status === 'failed' ? 'err' : ''}">${esc(r.sandbox.status)}</span> ${esc(r.sandbox.message || '')}</div>`));
          if (r.sandbox?.output) res.appendChild(h(`<pre class="live-out">${esc(r.sandbox.output)}</pre>`));
        }
        onDone && onDone(j);
      }
    };
    const iv = setInterval(tick, 1500); timers.push(iv); tick();
  }

  /* ---------------- Projects ---------------- */
  async function projects(view) {
    view.innerHTML = `<div class="page">${head('Projects', 'Workspace project dari ZIP, Project Builder, Scraper Studio, dan chat.',
      `<button class="btn" data-a="zip">${I.upload} Upload ZIP</button><a class="btn" href="#/builder">${I.wand} Project Builder</a><button class="btn primary" data-a="new">${I.plus} Project kosong</button>`)}
      <input type="file" accept=".zip" class="hidden"><div class="grid tool-grid list"><div class="status-line"><span class="spinner"></span> Memuat…</div></div></div>`;
    const fi = $('input[type=file]', view);
    $('[data-a="zip"]', view).onclick = () => fi.click();
    fi.onchange = async () => {
      const f = fi.files[0]; fi.value = ''; if (!f) return;
      const t = h(`<div class="card" style="margin-bottom:16px"><div class="row"><span class="spinner"></span><b>Mengunggah & mengekstrak ${esc(f.name)}</b><span class="spacer"></span><span class="pc muted small">0%</span></div><div class="progress" style="margin-top:10px"><span style="width:0%"></span></div></div>`);
      $('.page-head', view).after(t);
      try {
        const d = await API.upload([f], { onProgress: (p) => { $('.pc', t).textContent = Math.round(p * 100) + '%'; $('.progress span', t).style.width = p * 100 + '%'; } });
        const z = d.files[0].zip;
        toast(`ZIP diekstrak: ${z.report.extracted} file`);
        location.hash = `#/projects/${z.project.id}`;
      } catch (e) { t.remove(); toast(e.message, 'err', 6000); }
    };
    $('[data-a="new"]', view).onclick = () => {
      const body = h(`<div><div class="field"><label class="label">Nama project</label><input class="input" name="name" maxlength="120"></div>
        <div class="field"><label class="label">Deskripsi</label><textarea class="textarea" name="description" maxlength="2000"></textarea></div></div>`);
      const foot = h(`<div class="row"><button class="btn primary">Buat</button></div>`);
      const m = UI.modal({ title: 'Project baru', body, foot });
      $('button', foot).onclick = async () => {
        try { const r = await API.post('/api/projects', { name: $('[name=name]', body).value.trim() || 'Project baru', description: $('[name=description]', body).value }); m.close(); location.hash = `#/projects/${r.project.id}`; }
        catch (e) { toast(e.message, 'err'); }
      };
    };
    const list = $('.list', view);
    try {
      const { projects } = await API.get('/api/projects');
      list.innerHTML = '';
      if (!projects.length) { list.outerHTML = `<div class="card empty">${I.folder}<div>Belum ada project. Upload ZIP atau gunakan Project Builder.</div></div>`; return; }
      for (const p of projects) {
        const c = h(`<a class="card hover" href="#/projects/${p.id}" style="text-decoration:none;display:block">
          <div class="row" style="margin-bottom:8px"><span class="badge">${SRC[p.source] || p.source}</span>${p.status === 'processing' ? '<span class="badge accent">memproses</span>' : ''}<span class="spacer"></span><span class="muted small">v${p.version}</span></div>
          <h3 style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${esc(p.name)}</h3>
          <div class="muted small" style="min-height:20px">${esc(p.stack || '—')}</div>
          <div class="row small muted" style="margin-top:10px"><span>${p.file_count} file</span><span>·</span><span>${UI.fmtBytes(p.total_size)}</span><span class="spacer"></span><span>${UI.timeAgo(p.updated_at)}</span></div></a>`);
        list.appendChild(c);
      }
    } catch (e) { list.innerHTML = `<div class="notice err">${esc(e.message)}</div>`; }
  }

  async function projectDetail(view, pid, tab = 'files') {
    view.innerHTML = `<div class="page"><div class="status-line"><span class="spinner"></span> Memuat project…</div></div>`;
    let d;
    try { d = await API.get(`/api/projects/${pid}`); } catch (e) { view.innerHTML = `<div class="page"><div class="notice err">${esc(e.message)}</div><a class="btn" href="#/projects">Kembali</a></div>`; return; }
    const p = d.project;
    view.innerHTML = `<div class="page">
      <div class="row small muted" style="margin-bottom:8px"><a href="#/projects" style="text-decoration:none">Projects</a> ${I.chevronR.replace('<svg', '<svg style="width:13px;height:13px"')} <span>${esc(p.name)}</span></div>
      ${head(esc(p.name), `${SRC[p.source] || p.source} · ${esc(p.stack || 'stack belum terdeteksi')} · ${p.file_count} file · ${UI.fmtBytes(p.total_size)} · versi v${p.version}`,
      `<button class="btn" data-a="chat">${I.chat} Buka di chat</button><button class="btn" data-a="check">${I.check} Validasi</button>
       <button class="btn primary" data-a="export" ${p.file_count ? '' : 'disabled'}>${I.download} Download ZIP</button>
       <button class="btn ghost icon" data-a="more" title="Opsi">${I.more}</button>`)}
      ${p.description ? `<p class="muted" style="margin-top:-12px">${esc(p.description)}</p>` : ''}
      <div class="tabs"><button class="tab" data-t="files">File (${d.files.length})</button><button class="tab" data-t="ai">Tugas AI</button><button class="tab" data-t="versions">Versi (${d.versions.length})</button><button class="tab" data-t="jobs">Riwayat job (${d.jobs.length})</button></div>
      <div class="tab-body"></div></div>`;
    $('[data-a="chat"]', view).onclick = () => { if (d.conversations.length) location.hash = `#/chat/${d.conversations[0].id}`; else App.newChat({ projectId: pid, mode: 'project' }); };
    $('[data-a="check"]', view).onclick = async () => {
      const body = h(`<div><div class="status-line"><span class="spinner"></span> Memvalidasi…</div></div>`);
      UI.modal({ title: 'Validasi project', body, size: 'lg' });
      try { body.innerHTML = checkReport(await API.post(`/api/projects/${pid}/check`)); } catch (e) { body.innerHTML = `<div class="notice err">${esc(e.message)}</div>`; }
    };
    $('[data-a="export"]', view).onclick = (e) => Chat.exportZip(pid, e.currentTarget);
    $('[data-a="more"]', view).onclick = (e) => {
      const dd = h(`<div><button class="dd-item" data-x="rename">${I.edit} Ganti nama</button><button class="dd-item" data-x="del" style="color:var(--err)">${I.trash} Hapus project</button></div>`);
      UI.dropdown(e.currentTarget, dd, { align: 'right' });
      $('[data-x="rename"]', dd).onclick = async () => { UI.closeDropdown(); const n = await UI.promptBox('Ganti nama project', 'Nama', p.name); if (n) { await API.patch(`/api/projects/${pid}`, { name: n }).catch((er) => toast(er.message, 'err')); projectDetail(view, pid, cur); } };
      $('[data-x="del"]', dd).onclick = async () => {
        UI.closeDropdown();
        if (!(await UI.confirmBox('Hapus project?', `“${p.name}” beserta semua file, versi, dan job akan dihapus permanen.`))) return;
        try { await API.del(`/api/projects/${pid}`); toast('Project dihapus'); location.hash = '#/projects'; } catch (er) { toast(er.message, 'err'); }
      };
    };
    let cur = tab;
    const tb = $('.tab-body', view);
    const reload = (t) => projectDetail(view, pid, t || cur);
    const show = (t) => {
      cur = t; $$('.tab', view).forEach((x) => x.classList.toggle('on', x.dataset.t === t));
      cleanup();
      if (t === 'files') filesTab(tb, d, reload);
      if (t === 'ai') aiTab(tb, d, reload);
      if (t === 'versions') versionsTab(tb, d, reload);
      if (t === 'jobs') jobsTab(tb, d);
    };
    $$('.tab', view).forEach((x) => (x.onclick = () => show(x.dataset.t)));
    show(tab);
  }

  function filesTab(tb, d, reload) {
    const pid = d.project.id;
    tb.innerHTML = `<div class="proj-layout"><div class="card" style="padding:10px;display:flex;flex-direction:column;min-height:0">
        <div class="row" style="margin-bottom:8px"><input class="input" placeholder="Cari file…" style="height:34px"><button class="btn sm icon" data-a="nf" title="File baru">${I.plus}</button></div>
        <div class="ws-tree" style="max-height:560px;padding:0"></div></div>
      <div class="ed-pane card" style="padding:14px;min-width:0"><div class="empty">${I.file}<div>Pilih file untuk melihat & mengedit.</div></div></div></div>`;
    const tree = $('.ws-tree', tb), pane = $('.ed-pane', tb);
    let sel = null;
    const draw = (q = '') => {
      tree.innerHTML = '';
      const fs = d.files.filter((f) => !q || f.path.toLowerCase().includes(q));
      if (!fs.length) { tree.innerHTML = `<div class="empty small">Belum ada file</div>`; return; }
      let lastDir = null;
      for (const f of fs.slice(0, 5000)) {
        const parts = f.path.split('/'); const dir = parts.slice(0, -1).join('/');
        if (dir && dir !== lastDir) tree.appendChild(h(`<div class="tree-node" style="cursor:default;color:var(--fg-3)">${I.folder}<span>${esc(dir)}/</span></div>`));
        lastDir = dir;
        const n = h(`<div class="tree-node ${sel === f.path ? 'sel' : ''}" style="padding-left:${dir ? 22 : 8}px" title="${esc(f.path)}">${I.file}<span style="overflow:hidden;text-overflow:ellipsis">${esc(parts[parts.length - 1])}</span><span class="sz">${UI.fmtBytes(f.size)}</span></div>`);
        n.onclick = () => { sel = f.path; draw($('input', tb).value.toLowerCase()); openInline(f.path); };
        tree.appendChild(n);
      }
    };
    $('input', tb).oninput = (e) => draw(e.target.value.toLowerCase());
    $('[data-a="nf"]', tb).onclick = async () => {
      const path = await UI.promptBox('File baru', 'Path relatif (mis. src/utils.py)');
      if (!path) return;
      try { await API.put(`/api/projects/${pid}/file`, { path, content: '' }); toast('File dibuat'); reload('files'); } catch (e) { toast(e.message, 'err'); }
    };
    async function openInline(path) {
      pane.innerHTML = `<div class="status-line"><span class="spinner"></span> Memuat…</div>`;
      let f;
      try { f = await API.get(`/api/projects/${pid}/file?path=${encodeURIComponent(path)}`); } catch (e) { pane.innerHTML = `<div class="notice err">${esc(e.message)}</div>`; return; }
      if (f.binary) { pane.innerHTML = `<div class="empty">${I.file}<div>${esc(path)}</div><div class="small">File biner · ${UI.fmtBytes(f.size)}</div></div>`; return; }
      pane.innerHTML = `<div class="row" style="margin-bottom:10px"><span class="mono small" style="flex:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${esc(path)}</span>
        <span class="badge">${esc(f.language || 'text')}</span><button class="btn sm" data-a="dl" title="Unduh">${I.download}</button><button class="btn sm danger" data-a="del" title="Hapus">${I.trash}</button><button class="btn sm primary" data-a="save" disabled>Simpan</button></div>
        <textarea class="editor" spellcheck="false"></textarea><div class="help">Ctrl/⌘+S untuk menyimpan. Setiap simpan membuat versi baru (bisa di-rollback) dan menjalankan validasi sintaks.</div>`;
      const ed = $('textarea', pane), save = $('[data-a="save"]', pane);
      ed.value = f.content;
      ed.addEventListener('input', () => (save.disabled = ed.value === f.content));
      ed.addEventListener('keydown', (e) => {
        if (e.key === 'Tab') { e.preventDefault(); ed.setRangeText('    ', ed.selectionStart, ed.selectionEnd, 'end'); ed.dispatchEvent(new Event('input')); }
        if ((e.ctrlKey || e.metaKey) && e.key === 's') { e.preventDefault(); if (!save.disabled) save.click(); }
      });
      $('[data-a="dl"]', pane).onclick = () => UI.downloadBlob(new Blob([ed.value]), path.split('/').pop());
      $('[data-a="del"]', pane).onclick = async () => {
        if (!(await UI.confirmBox('Hapus file?', path))) return;
        try { await API.del(`/api/projects/${pid}/file?path=${encodeURIComponent(path)}`); toast('File dihapus'); reload('files'); } catch (e) { toast(e.message, 'err'); }
      };
      save.onclick = async () => {
        save.disabled = true;
        try {
          const r = await API.put(`/api/projects/${pid}/file`, { path, content: ed.value });
          f.content = ed.value;
          const bad = r.checks && r.checks.results.filter((x) => x.status === 'error');
          $('.help', pane).innerHTML = bad && bad.length ? `<div class="check-err">${esc(bad[0].message)}</div>` : `<span style="color:var(--ok)">Tersimpan sebagai v${r.version} · validasi ${r.checks?.checked ? 'lulus' : 'dilewati'}</span>`;
          toast(`Tersimpan (v${r.version})`);
        } catch (e) { toast(e.message, 'err'); save.disabled = false; }
      };
    }
    draw();
  }

  function aiTab(tb, d, reload) {
    const pid = d.project.id;
    const running = d.jobs.find((j) => ['queued', 'running'].includes(j.status));
    tb.innerHTML = `<div class="grid" style="grid-template-columns:minmax(0,1fr)"><form class="card">
      <div class="grid" style="grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:12px">
        <div class="field"><label class="label">Jenis tugas</label><select class="select" name="type">
          <option value="edit">Edit / tambah fitur</option><option value="fix">Perbaiki bug & error</option><option value="optimize">Optimasi & refactor</option><option value="explain">Jelaskan kode (tanpa mengubah file)</option></select></div>
        <div class="field"><label class="label">Model</label>${modelSelect(App.defaultModel())}</div></div>
      <div class="field"><label class="label">Instruksi</label><textarea class="textarea" name="prompt" placeholder="Contoh: Tambahkan autentikasi JWT di backend dan halaman login di frontend." style="min-height:120px"></textarea></div>
      <div class="row wrap" style="gap:18px;margin-bottom:14px"><label class="switch"><input type="checkbox" name="auto_fix" checked> Auto-fix jika validasi gagal</label>
        <label class="switch"><input type="checkbox" name="run_tests"> Jalankan test di sandbox Docker (jika diaktifkan server)</label></div>
      <button class="btn primary" type="submit">${I.play} Jalankan</button>
      <div class="help">Tugas diproses oleh worker terpisah: membaca struktur project → memilih file relevan → mengedit → validasi → versi baru. Hasil bisa di-download sebagai ZIP atau di-rollback.</div></form>
      <div class="mon"></div></div>`;
    const mon = $('.mon', tb);
    if (running) jobMonitor(mon, running.id, { onDone: () => reload('ai') });
    $('form', tb).onsubmit = async (e) => {
      e.preventDefault();
      const f = e.target;
      const btn = $('button[type=submit]', f); btn.disabled = true;
      try {
        const r = await API.post(`/api/projects/${pid}/jobs`, { type: f.type.value, prompt: f.prompt.value, model_id: f.model_id.value, auto_fix: f.auto_fix.checked, run_tests: f.run_tests.checked });
        jobMonitor(mon, r.job.id, { onDone: () => { btn.disabled = false; } });
      } catch (er) { toast(er.message, 'err', 6000); btn.disabled = false; }
    };
  }

  function versionsTab(tb, d, reload) {
    const pid = d.project.id;
    if (!d.versions.length) { tb.innerHTML = `<div class="card empty">${I.history}<div>Belum ada riwayat versi.</div></div>`; return; }
    tb.innerHTML = `<div class="table-wrap"><table class="table"><thead><tr><th>Versi</th><th>Catatan</th><th>File berubah</th><th>Waktu</th><th></th></tr></thead><tbody></tbody></table></div>
      <div class="help">Rollback membuat versi baru dari snapshot — kondisi saat ini tetap tersimpan sehingga rollback juga bisa dibatalkan.</div>`;
    const tbody = $('tbody', tb);
    for (const v of d.versions) {
      const ch = v.changed_files || [];
      const tr = h(`<tr><td><b>v${v.version}</b>${v.version === d.project.version ? ' <span class="badge ok">aktif</span>' : ''}</td><td>${esc(v.note || '—')}</td>
        <td class="small"><details><summary style="cursor:pointer">${ch.length} file</summary><div class="mono" style="font-size:12px;max-height:160px;overflow:auto">${ch.map((c) => `${esc(c.action)} ${esc(c.path)}`).join('<br>')}</div></details></td>
        <td class="muted small">${UI.fmtDate(v.created_at)}</td><td>${v.can_rollback ? `<button class="btn sm">Rollback ke v${v.version}</button>` : ''}</td></tr>`);
      const b = $('button', tr);
      if (b) b.onclick = async () => {
        if (!(await UI.confirmBox('Rollback project?', `Kembalikan semua file ke kondisi versi v${v.version}?`, 'Rollback', false))) return;
        try { const r = await API.post(`/api/projects/${pid}/rollback/${v.version}`); toast(`Rollback berhasil → v${r.version ?? ''}`); reload('versions'); } catch (e) { toast(e.message, 'err'); }
      };
      tbody.appendChild(tr);
    }
  }

  function jobsTab(tb, d) {
    if (!d.jobs.length) { tb.innerHTML = `<div class="card empty">Belum ada job.</div>`; return; }
    tb.innerHTML = `<div class="table-wrap"><table class="table"><thead><tr><th>Job</th><th>Status</th><th>Progres</th><th>Dibuat</th><th></th></tr></thead><tbody></tbody></table></div><div class="mon" style="margin-top:16px"></div>`;
    for (const j of d.jobs) {
      const tr = h(`<tr><td>${JOB[j.type] || j.type}${j.error ? `<div class="small" style="color:var(--err)">${esc(j.error.slice(0, 140))}</div>` : ''}</td><td>${jobBadge(j.status)}</td><td style="min-width:120px"><div class="progress"><span style="width:${j.progress}%"></span></div></td>
        <td class="muted small">${UI.fmtDate(j.created_at)}</td><td><button class="btn sm">Detail</button></td></tr>`);
      $('button', tr).onclick = () => { jobMonitor($('.mon', tb), j.id); $('.mon', tb).scrollIntoView({ behavior: 'smooth' }); };
      $('tbody', tb).appendChild(tr);
    }
  }

  /* ---------------- Project Builder ---------------- */
  function builder(view) {
    view.innerHTML = `<div class="page">${head('Project Builder', 'Deskripsikan aplikasi — DEPAI merencanakan struktur, menulis semua file, memvalidasi, lalu menyiapkan ZIP siap download.')}
      <form class="card"><div class="field"><label class="label">Deskripsi project</label>
        <textarea class="textarea" name="prompt" required minlength="5" style="min-height:160px" placeholder="Contoh: Aplikasi kasir sederhana dengan Laravel-style PHP native + MySQL, fitur produk, transaksi, laporan harian, login admin."></textarea></div>
        <div class="grid" style="grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:12px">
          <div class="field"><label class="label">Nama project (opsional)</label><input class="input" name="name" maxlength="120"></div>
          <div class="field"><label class="label">Stack / bahasa (opsional)</label><input class="input" name="stack" placeholder="mis. FastAPI + React, Node.js Express" maxlength="300"></div>
          <div class="field"><label class="label">Model</label>${modelSelect(App.defaultModel())}</div></div>
        <div class="row wrap" style="gap:18px;margin-bottom:14px"><label class="switch"><input type="checkbox" name="auto_fix" checked> Auto-fix error validasi</label>
          <label class="switch"><input type="checkbox" name="run_tests"> Jalankan test di sandbox (jika tersedia)</label></div>
        <button class="btn primary" type="submit">${I.wand} Generate project</button></form>
      <div class="mon" style="margin-top:16px"></div></div>`;
    $('form', view).onsubmit = async (e) => {
      e.preventDefault(); const f = e.target; const b = $('button[type=submit]', f); b.disabled = true;
      try {
        const r = await API.post('/api/builder/generate', { prompt: f.prompt.value, name: f.name.value, stack: f.stack.value, model_id: f.model_id.value, auto_fix: f.auto_fix.checked, run_tests: f.run_tests.checked });
        const mon = $('.mon', view);
        jobMonitor(mon, r.job.id, { onDone: (j) => { b.disabled = false; if (j.status === 'succeeded') mon.querySelector('.card').appendChild(h(`<a class="btn" href="#/projects/${r.project.id}" style="justify-self:start">${I.folder} Buka project</a>`)); } });
      } catch (er) { toast(er.message, 'err', 6000); b.disabled = false; }
    };
  }

  /* ---------------- Scraper Studio ---------------- */
  const LIBS = { python: [['requests+beautifulsoup4', 'Requests + BeautifulSoup'], ['playwright', 'Playwright (halaman dinamis/JS)'], ['selenium', 'Selenium']],
    nodejs: [['axios+cheerio', 'Axios + Cheerio'], ['playwright', 'Playwright (Node)']], php: [['guzzle+domcrawler', 'Guzzle + Symfony DomCrawler'], ['curl+domdocument', 'cURL + DOMDocument (tanpa dependency)']] };
  function scraper(view) {
    view.innerHTML = `<div class="page">${head('Scraper Studio', 'Generate scraper Python / Node.js / PHP lengkap dengan konfigurasi, rate limit, retry, logging, dan export data.')}
      <div class="notice" style="margin-bottom:16px">${I.shield.replace('<svg', '<svg style="width:15px;height:15px;vertical-align:-2px"')} Gunakan hanya untuk data publik dan patuhi Terms of Service, robots.txt, serta hukum perlindungan data. DEPAI tidak membuat scraper untuk melewati login, paywall, CAPTCHA, atau mengumpulkan data pribadi.</div>
      <form class="card">
        <div class="field"><label class="label">URL target</label><div class="row"><input class="input" name="url" type="url" required placeholder="https://contoh.com/katalog"><button class="btn" type="button" data-a="robots">Cek robots.txt</button></div><div class="robots help"></div></div>
        <div class="grid" style="grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:12px">
          <div class="field"><label class="label">Bahasa</label><select class="select" name="language"><option value="python">Python</option><option value="nodejs">Node.js</option><option value="php">PHP</option></select></div>
          <div class="field"><label class="label">Library</label><select class="select" name="library"></select></div>
          <div class="field"><label class="label">Model</label>${modelSelect(App.defaultModel())}</div></div>
        <div class="field"><label class="label">Data yang diambil (field & selector jika tahu)</label><textarea class="textarea" name="fields" placeholder="judul: h3 a[title]\nharga: .price_color\nketersediaan: .availability"></textarea></div>
        <div class="field"><label class="label">Pagination</label><input class="input" name="pagination" placeholder="mis. tombol .next a, atau ?page=1..50"></div>
        <div class="grid" style="grid-template-columns:repeat(auto-fit,minmax(130px,1fr));gap:12px">
          <div class="field"><label class="label">Timeout (dtk)</label><input class="input" name="timeout" type="number" value="20" min="1" max="300"></div>
          <div class="field"><label class="label">Delay antar request (dtk)</label><input class="input" name="delay" type="number" value="1.5" step="0.1" min="0.2" max="120"></div>
          <div class="field"><label class="label">Retry</label><input class="input" name="retries" type="number" value="3" min="0" max="10"></div>
          <div class="field"><label class="label">Maks request</label><input class="input" name="max_requests" type="number" value="100" min="1" max="100000"></div></div>
        <div class="field"><label class="label">Format export</label><div class="row wrap" style="gap:18px">
          <label class="switch"><input type="checkbox" name="ex" value="json" checked> JSON</label><label class="switch"><input type="checkbox" name="ex" value="csv" checked> CSV</label><label class="switch"><input type="checkbox" name="ex" value="xlsx"> Excel (XLSX)</label></div></div>
        <div class="field"><label class="label">Instruksi tambahan (opsional)</label><textarea class="textarea" name="prompt" style="min-height:70px"></textarea></div>
        <button class="btn primary" type="submit">${I.globe} Generate scraper</button></form>
      <div class="mon" style="margin-top:16px"></div></div>`;
    const f = $('form', view);
    const fillLibs = () => { f.library.innerHTML = LIBS[f.language.value].map(([v, l]) => `<option value="${v}">${l}</option>`).join(''); };
    f.language.onchange = fillLibs; fillLibs();
    $('[data-a="robots"]', view).onclick = async () => {
      const out = $('.robots', view);
      if (!f.url.value) return toast('Isi URL dulu', 'err');
      out.innerHTML = '<span class="spinner"></span> Memeriksa…';
      try {
        const r = await API.post('/api/scraper/robots', { url: f.url.value });
        out.innerHTML = (r.allowed ? `<span style="color:var(--ok)">✓ URL diizinkan oleh robots.txt</span>` : `<span style="color:var(--err)">✕ URL dilarang oleh robots.txt — scraper tidak akan dibuat untuk path ini.</span>`)
          + (r.crawl_delay ? ` · crawl-delay ${r.crawl_delay}s` : '') + (r.notes || []).map((n) => `<div>${esc(n)}</div>`).join('');
      } catch (e) { out.innerHTML = `<span style="color:var(--err)">${esc(e.message)}</span>`; }
    };
    f.onsubmit = async (e) => {
      e.preventDefault(); const b = $('button[type=submit]', f); b.disabled = true;
      const exp = $$('[name=ex]:checked', f).map((x) => x.value);
      try {
        const r = await API.post('/api/scraper/generate', { model_id: f.model_id.value, prompt: f.prompt.value, config: { url: f.url.value, language: f.language.value, library: f.library.value, fields: f.fields.value, pagination: f.pagination.value, export: exp.length ? exp : ['json'], timeout: +f.timeout.value, delay: +f.delay.value, retries: +f.retries.value, max_requests: +f.max_requests.value } });
        if (r.robots) $('.robots', view).innerHTML = r.robots.allowed ? '<span style="color:var(--ok)">✓ robots.txt mengizinkan URL ini</span>' : '<span style="color:var(--err)">✕ robots.txt melarang URL ini</span>';
        const mon = $('.mon', view);
        jobMonitor(mon, r.job.id, { onDone: (j) => { b.disabled = false; if (j.status === 'succeeded') mon.querySelector('.card').appendChild(h(`<a class="btn" href="#/projects/${r.project.id}" style="justify-self:start">${I.folder} Buka project scraper</a>`)); } });
      } catch (er) { toast(er.message, 'err', 6000); b.disabled = false; }
    };
  }

  /* ---------------- File Library ---------------- */
  async function files(view) {
    const KINDS = [['', 'Semua'], ['document', 'Dokumen'], ['code', 'Kode'], ['text', 'Teks'], ['spreadsheet', 'Spreadsheet'], ['image', 'Gambar'], ['zip', 'ZIP']];
    let kind = '', q = '';
    view.innerHTML = `<div class="page">${head('File Library', 'Semua file yang pernah Anda unggah — preview, unduh, atau hapus.', `<button class="btn primary" data-a="up">${I.upload} Upload file</button>`)}
      <input type="file" multiple class="hidden" accept=".zip,.txt,.pdf,.docx,.xlsx,.csv,.json,.xml,.html,.htm,.css,.js,.py,.php,.sql,.md,.png,.jpg,.jpeg,.webp">
      <div class="row wrap" style="margin-bottom:14px"><div class="mode-chips">${KINDS.map(([k, l]) => `<button class="mode-chip ${k === '' ? 'on' : ''}" data-k="${k}">${l}</button>`).join('')}</div><div class="spacer"></div>
      <input class="input" placeholder="Cari nama file…" style="max-width:240px;height:34px"></div>
      <div class="up-status"></div><div class="list"></div><div class="help usage"></div></div>`;
    const fi = $('input[type=file]', view);
    $('[data-a="up"]', view).onclick = () => fi.click();
    fi.onchange = async () => {
      const fs = Array.from(fi.files); fi.value = ''; if (!fs.length) return;
      const st = $('.up-status', view);
      st.innerHTML = `<div class="card" style="margin-bottom:12px"><div class="row"><span class="spinner"></span> Mengunggah ${fs.length} file… <span class="spacer"></span><span class="pc">0%</span></div><div class="progress" style="margin-top:8px"><span style="width:0"></span></div></div>`;
      try { await API.upload(fs, { onProgress: (p) => { $('.pc', st).textContent = Math.round(p * 100) + '%'; $('.progress span', st).style.width = p * 100 + '%'; } }); toast(`${fs.length} file diunggah`); }
      catch (e) { toast(e.message, 'err', 6000); }
      st.innerHTML = ''; load();
    };
    $$('.mode-chip', view).forEach((b) => (b.onclick = () => { kind = b.dataset.k; $$('.mode-chip', view).forEach((x) => x.classList.toggle('on', x === b)); load(); }));
    let deb; $('.page-head ~ .row input', view).oninput = (e) => { clearTimeout(deb); deb = setTimeout(() => { q = e.target.value.trim(); load(); }, 250); };
    async function load() {
      const list = $('.list', view);
      list.innerHTML = `<div class="status-line"><span class="spinner"></span> Memuat…</div>`;
      try {
        const d = await API.get(`/api/files?kind=${kind}&q=${encodeURIComponent(q)}`);
        $('.usage', view).textContent = `Penyimpanan terpakai: ${UI.fmtBytes(d.storage_used)}${App.limits?.storage_quota_mb ? ' dari ' + App.limits.storage_quota_mb + ' MB' : ''}`;
        if (!d.files.length) { list.innerHTML = `<div class="card empty">${I.files}<div>Tidak ada file.</div></div>`; return; }
        list.innerHTML = `<div class="table-wrap"><table class="table"><thead><tr><th>Nama</th><th class="hide-sm">Jenis</th><th>Ukuran</th><th class="hide-sm">Terkait</th><th class="hide-sm">Diunggah</th><th></th></tr></thead><tbody></tbody></table></div>`;
        for (const f of d.files) {
          const tr = h(`<tr><td><div class="row" style="gap:8px"><span class="att-pill" style="padding:0;border:0;background:none"><span class="ic">${esc(f.ext)}</span></span><span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap;max-width:300px">${esc(f.filename)}</span></div></td>
            <td class="hide-sm"><span class="badge">${esc(f.kind)}</span></td><td class="small">${UI.fmtBytes(f.size)}</td>
            <td class="hide-sm small">${f.project_id ? `<a href="#/projects/${f.project_id}">Project</a>` : ''} ${f.conversation_id ? `<a href="#/chat/${f.conversation_id}">Chat</a>` : ''}</td>
            <td class="hide-sm muted small">${UI.timeAgo(f.created_at)}</td>
            <td style="white-space:nowrap"><button class="btn ghost sm icon" data-a="pv" title="Preview">${I.search}</button><a class="btn ghost sm icon" href="/api/files/${f.id}/download" title="Unduh" download>${I.download}</a><button class="btn ghost sm icon danger" data-a="rm" title="Hapus">${I.trash}</button></td></tr>`);
          $('[data-a="pv"]', tr).onclick = () => Chat.previewFile(f);
          $('[data-a="rm"]', tr).onclick = async () => { if (await UI.confirmBox('Hapus file?', f.filename)) { try { await API.del(`/api/files/${f.id}`); tr.remove(); toast('File dihapus'); } catch (e) { toast(e.message, 'err'); } } };
          $('tbody', list).appendChild(tr);
        }
      } catch (e) { list.innerHTML = `<div class="notice err">${esc(e.message)}</div>`; }
    }
    load();
  }

  /* ---------------- AI Models ---------------- */
  async function models(view) {
    await App.loadModels();
    const ps = App.providers;
    const card = (m) => `<div class="card"><div class="row" style="margin-bottom:6px"><span class="dot ${m.availability}"></span><h3 style="margin:0;flex:1">${esc(m.display_name)}</h3>${m.family === 'depai' ? '<span class="badge accent">DEPAI</span>' : `<span class="badge">${esc(m.provider_label)}</span>`}</div>
      <p class="muted small" style="margin:0 0 10px">${esc(m.description)}</p>
      <div class="kv small" style="grid-template-columns:110px 1fr;gap:4px 10px"><span class="k">Provider</span><span>${esc(m.provider_label)}</span><span class="k">Model dasar</span><span><span class="mono small">${esc(m.base_model).replace('/', '/<wbr>')}</span>${m.switchable ? ` <span class="badge ${m.base_source === 'user' ? 'accent' : ''}">${m.base_source === 'user' ? 'pilihan Anda' : 'default'}</span>` : ''}</span>
      <span class="k">Max output</span><span>${UI.fmtNum(m.max_tokens)} token</span><span class="k">Vision</span><span>${m.supports_vision ? 'Ya' : 'Tidak'}</span><span class="k">Status</span><span>${esc(m.availability_reason)}</span></div>
      <div class="row wrap" style="margin-top:12px"><button class="btn sm" data-use="${esc(m.id)}">${I.chat} Gunakan di chat</button>${m.switchable ? `<button class="btn sm primary" data-base="${esc(m.id)}">${I.cpu} Ganti model dasar</button>` : ''}${App.settings.default_model === m.id ? '<span class="badge ok">default</span>' : `<button class="btn sm ghost" data-def="${esc(m.id)}">Jadikan default</button>`}</div></div>`;
    view.innerHTML = `<div class="page">${head('AI Models', 'Semua model di bawah benar-benar terhubung ke API provider melalui backend. Status diperbarui dari test koneksi API key.', `<a class="btn" href="#/settings/providers">${I.key} Kelola API key</a>`)}
      <div class="notice">DEPAI V2 dan DEPAI V2.0 adalah konfigurasi DEPAI (system prompt, routing, dan tools seperti ZIP editor, file ops, validator) yang berjalan di atas model dasar pihak ketiga melalui OpenRouter — bukan foundation model yang dilatih sendiri. Model dasarnya bisa Anda ganti bebas: Claude, ChatGPT, DeepSeek, Gemini, Grok, Qwen, dan ratusan lainnya.</div>
      <div class="row wrap" style="margin:6px 0 18px">${Object.entries(ps).map(([k, p]) => `<span class="badge"><span class="dot ${p.status}"></span>${esc(p.label)}: ${p.configured ? (p.status === 'ok' ? 'terhubung' : p.status === 'error' ? 'error' : 'belum dites') : 'belum ada key'}</span>`).join('')}</div>
      <h3 style="margin:0 0 10px">DEPAI</h3><div class="grid tool-grid" style="margin-bottom:24px">${App.models.filter((m) => m.family === 'depai').map(card).join('')}</div>
      <h3 style="margin:0 0 10px">Model eksternal</h3><div class="grid tool-grid">${App.models.filter((m) => m.family === 'external').map(card).join('')}</div></div>`;
    $$('[data-base]', view).forEach((b) => (b.onclick = () => BasePicker.open(b.dataset.base, { onDone: () => models(view) })));
    $$('[data-use]', view).forEach((b) => (b.onclick = () => App.newChat({ modelId: b.dataset.use })));
    $$('[data-def]', view).forEach((b) => (b.onclick = async () => { try { const r = await API.patch('/api/settings', { default_model: b.dataset.def }); App.settings = r.settings; toast('Model default diperbarui'); models(view); } catch (e) { toast(e.message, 'err'); } }));
  }

  /* ---------------- Explore Tools ---------------- */
  function tools(view) {
    const T = [
      [I.chat, 'AI Chat', 'Asisten umum dengan streaming, markdown, tabel, dan rumus matematika.', () => App.newChat({ mode: 'chat' })],
      [I.code, 'Coding Assistant', 'Kode lengkap siap pakai, debugging, refactor, dan code review.', () => App.newChat({ mode: 'code' })],
      [I.zip, 'ZIP Project Editor', 'Upload ZIP → AI membaca struktur, mengedit file, validasi, lalu export ZIP baru.', () => App.newChat({ mode: 'project' })],
      [I.wand, 'Project Builder', 'Generate project multi-file lengkap dari deskripsi, siap download.', () => (location.hash = '#/builder')],
      [I.globe, 'Web Scraper Generator', 'Scraper Python/Node.js/PHP dengan rate limit, retry, logging, export JSON/CSV/XLSX.', () => (location.hash = '#/scraper')],
      [I.bug, 'Debug & Fix', 'Jalankan tugas “Perbaiki bug” pada project yang sudah ada.', () => (location.hash = '#/projects')],
      [I.book, 'Analisis Dokumen', 'Lampirkan PDF, DOCX, XLSX, CSV, JSON — DEPAI membaca isinya.', () => App.newChat({ mode: 'chat' })],
      [I.image, 'Analisis Gambar', 'Lampirkan PNG/JPG/WEBP untuk dianalisis oleh model yang mendukung vision.', () => App.newChat({ mode: 'chat' })],
      [I.files, 'File Library', 'Kelola semua file yang pernah diunggah.', () => (location.hash = '#/files')],
      [I.chart, 'Dashboard', 'Statistik penggunaan nyata dari database.', () => (location.hash = '#/dashboard')],
    ];
    view.innerHTML = `<div class="page">${head('Explore Tools', 'Semua kemampuan DEPAI AI di satu tempat.')}<div class="grid tool-grid"></div></div>`;
    const g = $('.tool-grid', view);
    for (const [ic, t, dsc, fn] of T) { const c = h(`<div class="card hover tool-card" role="button" tabindex="0"><div class="ti">${ic}</div><h3>${t}</h3><p>${dsc}</p></div>`); c.onclick = fn; c.onkeydown = (e) => e.key === 'Enter' && fn(); g.appendChild(c); }
  }

  /* ---------------- Dashboard ---------------- */
  async function dashboard(view, days = 30) {
    view.innerHTML = `<div class="page">${head('Dashboard', 'Statistik nyata dari database Anda.', `<select class="select" style="width:auto;height:34px"><option value="7">7 hari</option><option value="30">30 hari</option><option value="90">90 hari</option></select>`)}
      <div class="body"><div class="status-line"><span class="spinner"></span> Memuat statistik…</div></div></div>`;
    const sel = $('.page-head select', view); sel.value = days; sel.onchange = () => { cleanup(); dashboard(view, +sel.value); };
    let d;
    try { d = await API.get(`/api/dashboard/stats?days=${days}`); } catch (e) { $('.body', view).innerHTML = `<div class="notice err">${esc(e.message)}</div>`; return; }
    const t = d.totals;
    const stat = (ic, k, v) => `<div class="card stat"><div class="k">${ic}${k}</div><div class="v">${UI.fmtNum(v)}</div></div>`;
    $('.body', view).innerHTML = `<div class="grid stats-grid" style="margin-bottom:16px">
      ${stat(I.chat, 'Percakapan', t.conversations)}${stat(I.sparkle, 'Pesan', t.messages)}${stat(I.folder, 'Project', t.projects)}${stat(I.files, 'File diproses', t.files_processed)}
      ${stat(I.zip, 'Project ZIP', t.zip_projects)}${stat(I.layers, 'Job diproses', t.jobs)}${stat(I.arrowDown, 'Token input', t.input_tokens)}${stat(I.send, 'Token output', t.output_tokens)}</div>
      <div class="grid" style="grid-template-columns:repeat(auto-fit,minmax(min(100%,420px),1fr));margin-bottom:16px">
        <div class="card"><h3>Aktivitas harian</h3><p class="muted small" style="margin:0 0 10px">Pesan, request AI, dan file per hari</p><div class="chart-box"><canvas id="c-daily"></canvas></div></div>
        <div class="card"><h3>Statistik bulanan</h3><p class="muted small" style="margin:0 0 10px">12 bulan terakhir</p><div class="chart-box"><canvas id="c-month"></canvas></div></div></div>
      <div class="grid" style="grid-template-columns:repeat(auto-fit,minmax(min(100%,420px),1fr))">
        <div class="card"><h3>Penggunaan model</h3><div class="mu" style="margin-top:10px"></div></div>
        <div class="card"><h3>Aktivitas terbaru</h3><div class="ra" style="margin-top:10px"></div></div></div>`;
    const mu = $('.mu', view);
    mu.innerHTML = d.model_usage.length ? `<table class="table"><thead><tr><th>Model</th><th>Request</th><th>Token</th><th>Error</th></tr></thead><tbody>${d.model_usage.map((m) => `<tr><td>${esc(m.name)}</td><td>${UI.fmtNum(m.requests)}</td><td>${UI.fmtNum(m.tokens)}</td><td>${m.errors ? `<span class="badge err">${m.errors}</span>` : '0'}</td></tr>`).join('')}</tbody></table>` : `<div class="empty small">Belum ada penggunaan model.</div>`;
    $('.ra', view).innerHTML = d.recent_activity.length ? d.recent_activity.map((a) => `<div class="row small" style="padding:6px 0;border-bottom:1px solid var(--line)"><span class="mono" style="flex:1">${esc(a.action)}</span><span class="muted">${UI.timeAgo(a.created_at)}</span></div>`).join('') : `<div class="empty small">Belum ada aktivitas.</div>`;
    if (typeof Chart === 'undefined') return;
    const cs = getComputedStyle(document.documentElement);
    const fg3 = cs.getPropertyValue('--fg-3').trim(), line = cs.getPropertyValue('--line').trim(), acc = cs.getPropertyValue('--accent').trim(), fg = cs.getPropertyValue('--fg').trim(), ok = cs.getPropertyValue('--ok').trim();
    Chart.defaults.color = fg3; Chart.defaults.font.family = 'Inter, system-ui, sans-serif'; Chart.defaults.borderColor = line;
    const opts = { responsive: true, maintainAspectRatio: false, interaction: { mode: 'index', intersect: false }, plugins: { legend: { labels: { boxWidth: 10, boxHeight: 10, usePointStyle: true } } }, scales: { y: { beginAtZero: true, ticks: { precision: 0 }, grid: { color: line } }, x: { grid: { display: false } } } };
    charts.push(new Chart($('#c-daily', view), { type: 'line', data: { labels: d.daily.map((x) => x.day.slice(5)), datasets: [
      { label: 'Pesan', data: d.daily.map((x) => x.messages), borderColor: fg, backgroundColor: fg, tension: 0.35, pointRadius: 0, borderWidth: 2 },
      { label: 'Request AI', data: d.daily.map((x) => x.ai_requests), borderColor: acc, backgroundColor: acc, tension: 0.35, pointRadius: 0, borderWidth: 2 },
      { label: 'File', data: d.daily.map((x) => x.files), borderColor: ok, backgroundColor: ok, tension: 0.35, pointRadius: 0, borderWidth: 2 }] }, options: structuredClone(opts) }));
    charts.push(new Chart($('#c-month', view), { type: 'bar', data: { labels: d.monthly.map((x) => x.month), datasets: [
      { label: 'Percakapan', data: d.monthly.map((x) => x.conversations), backgroundColor: fg, borderRadius: 4 },
      { label: 'Pesan', data: d.monthly.map((x) => x.messages), backgroundColor: acc, borderRadius: 4 },
      { label: 'Project', data: d.monthly.map((x) => x.projects), backgroundColor: ok, borderRadius: 4 }] }, options: { ...structuredClone(opts), scales: { ...structuredClone(opts.scales), x: { grid: { display: false }, offset: true } } } }));
  }

  window.Pages = { cleanup, projects, projectDetail, builder, scraper, files, models, tools, dashboard, checkReport, fileEditorModal, modelSelect, head };
})();
