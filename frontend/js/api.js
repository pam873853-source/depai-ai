/* DEPAI AI — klien API: fetch + CSRF, upload dengan progres, streaming SSE */
(function () {
  let csrf = null;
  const cookie = (n) => (document.cookie.split('; ').find((c) => c.startsWith(n + '=')) || '').split('=')[1] || null;
  const token = () => csrf || cookie('depai_csrf');

  class ApiError extends Error {
    constructor(status, message, data) { super(message); this.status = status; this.data = data; }
  }
  function errMsg(data, status) {
    if (!data) return `Permintaan gagal (HTTP ${status})`;
    const d = data.detail ?? data.message ?? data.error;
    if (Array.isArray(d)) return d.map((x) => `${(x.loc || []).slice(1).join('.') || 'input'}: ${x.msg}`).join('; ');
    return typeof d === 'string' ? d : `Permintaan gagal (HTTP ${status})`;
  }

  async function req(method, url, body, opts = {}) {
    const headers = { Accept: 'application/json' };
    if (method !== 'GET' && token()) headers['x-csrf-token'] = token();
    let payload;
    if (body instanceof FormData) payload = body;
    else if (body !== undefined) { headers['Content-Type'] = 'application/json'; payload = JSON.stringify(body); }
    let res;
    try { res = await fetch(url, { method, headers, body: payload, credentials: 'same-origin', signal: opts.signal }); }
    catch (e) { if (e.name === 'AbortError') throw e; throw new ApiError(0, 'Tidak dapat terhubung ke server. Periksa koneksi Anda.'); }
    const ct = res.headers.get('content-type') || '';
    const data = ct.includes('json') ? await res.json().catch(() => null) : null;
    if (!res.ok) {
      if (res.status === 401 && !opts.noAuthRedirect) window.dispatchEvent(new CustomEvent('depai:unauth'));
      throw new ApiError(res.status, errMsg(data, res.status), data);
    }
    if (data && data.csrf_token) csrf = data.csrf_token;
    return data;
  }

  function upload(files, { conversationId, onProgress } = {}) {
    return new Promise((resolve, reject) => {
      const fd = new FormData();
      for (const f of files) fd.append('files', f, f.name);
      if (conversationId) fd.append('conversation_id', conversationId);
      const xhr = new XMLHttpRequest();
      xhr.open('POST', '/api/files/upload');
      xhr.withCredentials = true;
      if (token()) xhr.setRequestHeader('x-csrf-token', token());
      xhr.upload.onprogress = (e) => { if (e.lengthComputable && onProgress) onProgress(e.loaded / e.total); };
      xhr.onload = () => {
        let data = null; try { data = JSON.parse(xhr.responseText); } catch {}
        if (xhr.status >= 200 && xhr.status < 300) resolve(data);
        else reject(new ApiError(xhr.status, errMsg(data, xhr.status), data));
      };
      xhr.onerror = () => reject(new ApiError(0, 'Upload gagal: koneksi terputus'));
      xhr.send(fd);
      upload.lastXhr = xhr;
    });
  }

  /** Streaming chat via SSE di atas fetch POST. handlers: {meta, status, delta, reasoning, files, error, done} */
  async function stream(url, body, handlers, signal) {
    const headers = { 'Content-Type': 'application/json', Accept: 'text/event-stream' };
    if (token()) headers['x-csrf-token'] = token();
    const res = await fetch(url, { method: 'POST', headers, body: JSON.stringify(body), credentials: 'same-origin', signal });
    if (!res.ok) {
      const data = await res.json().catch(() => null);
      if (res.status === 401) window.dispatchEvent(new CustomEvent('depai:unauth'));
      throw new ApiError(res.status, errMsg(data, res.status), data);
    }
    const reader = res.body.getReader();
    const dec = new TextDecoder();
    let buf = '';
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      buf += dec.decode(value, { stream: true });
      let idx;
      while ((idx = buf.indexOf('\n\n')) >= 0) {
        const chunk = buf.slice(0, idx); buf = buf.slice(idx + 2);
        let ev = 'message', data = '';
        for (const line of chunk.split('\n')) {
          if (line.startsWith('event:')) ev = line.slice(6).trim();
          else if (line.startsWith('data:')) data += line.slice(5).trim();
        }
        if (!data) continue;
        let parsed; try { parsed = JSON.parse(data); } catch { parsed = data; }
        handlers[ev] && handlers[ev](parsed);
      }
    }
  }

  window.API = {
    ApiError,
    setCsrf: (t) => (csrf = t),
    get: (u, o) => req('GET', u, undefined, o),
    post: (u, b, o) => req('POST', u, b ?? {}, o),
    put: (u, b) => req('PUT', u, b ?? {}),
    patch: (u, b) => req('PATCH', u, b ?? {}),
    del: (u) => req('DELETE', u),
    upload, stream,
    /** unduh file biner (export ZIP / file) dengan nama dari header */
    async download(url, fallbackName) {
      const res = await fetch(url, { credentials: 'same-origin' });
      if (!res.ok) { const d = await res.json().catch(() => null); throw new ApiError(res.status, errMsg(d, res.status)); }
      const cd = res.headers.get('content-disposition') || '';
      const m = /filename\*?=(?:UTF-8'')?"?([^";]+)"?/i.exec(cd);
      UI.downloadBlob(await res.blob(), m ? decodeURIComponent(m[1]) : fallbackName || 'download');
    },
  };
})();
