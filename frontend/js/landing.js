/* DEPAI AI — halaman pembuka (landing) untuk pengunjung yang belum login.
   Isi halaman hanya menjelaskan fitur yang benar-benar ada; tidak ada angka statistik. */
(function () {
  const { I, esc, $, $$, h } = UI;

  const FEATURES = [
    [I.chat, 'AI Chat streaming', 'Jawaban muncul secara real-time dengan markdown, tabel, blok kode, dan rumus matematika. Riwayat chat tersimpan dan bisa dicari.'],
    [I.code, 'Coding Assistant', 'Kode lengkap siap pakai, debugging, refactor, dan code review untuk berbagai bahasa pemrograman.'],
    [I.zip, 'ZIP Project Editor', 'Upload ZIP, AI membaca struktur project, mengedit file, memvalidasi sintaks, lalu Anda download ZIP versi baru.'],
    [I.wand, 'Project Builder', 'Generate project multi-file dari deskripsi, lengkap dengan README, dependensi, dan .env.example.'],
    [I.globe, 'Scraper Studio', 'Buat scraper Python, Node.js, atau PHP dengan rate limit, retry, logging, dan export JSON/CSV/XLSX.'],
    [I.book, 'Analisis dokumen & gambar', 'Lampirkan PDF, DOCX, XLSX, CSV, JSON, atau gambar untuk dibaca dan dianalisis.'],
  ];
  const MODELS = ['Claude', 'ChatGPT', 'DeepSeek', 'Gemini', 'Grok', 'Qwen', 'Kimi', 'Llama', 'Mistral'];
  const STEPS = [
    ['Upload ZIP', 'File diekstrak dengan aman ke workspace terisolasi (tanpa dieksekusi).'],
    ['Beri instruksi', 'Misalnya: "Tambahkan login JWT" atau "Perbaiki bug di halaman checkout".'],
    ['AI mengedit & memvalidasi', 'Perubahan per file ditampilkan, sintaks dicek, dan versi lama bisa di-rollback.'],
    ['Download hasil', 'Ekspor project terbaru sebagai ZIP, siap dijalankan atau di-deploy.'],
  ];

  function render(root) {
    root.innerHTML = `<div class="landing">
      <header class="ld-nav"><div class="ld-wrap ld-nav-in">
        <a class="brand" href="#/"><img src="/static/assets/logo.svg" alt=""><span>DEPAI AI<small>One AI. Unlimited Possibilities.</small></span></a>
        <nav class="ld-links hide-sm"><button data-go="fitur">Fitur</button><button data-go="model">Model AI</button><button data-go="cara">Cara kerja</button><button data-go="keamanan">Keamanan</button></nav>
        <span class="spacer"></span><span class="ld-theme"></span>
        <a class="btn ghost" href="#/login">Masuk</a><a class="btn primary" href="#/register">Daftar</a>
      </div></header>

      <section class="ld-hero"><div class="ld-wrap">
        <div class="ld-pill">${I.zap}<span>Model dasar bisa diganti bebas lewat OpenRouter</span></div>
        <h1>One AI.<br><span class="ld-grad">Unlimited Possibilities.</span></h1>
        <p class="ld-lead">DEPAI AI adalah platform AI all-in-one untuk chat, coding, analisis file, edit project ZIP, dan membangun aplikasi lengkap — terhubung ke model AI sungguhan seperti Claude, ChatGPT, dan DeepSeek.</p>
        <div class="row wrap ld-cta"><a class="btn primary lg" href="#/register">Mulai sekarang ${I.chevron.replace('<svg', '<svg style="transform:rotate(-90deg)"')}</a><a class="btn lg" href="#/login">Saya sudah punya akun</a></div>
        <div class="ld-preview" aria-hidden="true">
          <div class="ld-pv-top"><span></span><span></span><span></span><b>DEPAI V2.0 <em>· Claude Opus 5.5</em></b></div>
          <div class="ld-pv-body">
            <div class="ld-pv-user">Tambahkan pagination ke scraper.py lalu export hasilnya ke CSV</div>
            <div class="ld-pv-ai"><div class="ld-pv-tag">DEPAI V2.0</div>
              <p>Saya sudah membaca project Anda. Perubahan yang saya buat:</p>
              <div class="ld-pv-files"><div><span class="ok">M</span> scraper.py <em>pagination ?page=1..n</em></div><div><span class="add">A</span> export_csv.py <em>file baru</em></div><div><span class="chk">${I.check}</span> Validasi sintaks lulus</div></div>
            </div>
          </div>
          <div class="ld-pv-note">Ilustrasi tampilan</div>
        </div>
      </div></section>

      <section class="ld-sec" id="ld-fitur"><div class="ld-wrap">
        <div class="ld-head"><h2>Semua yang Anda butuhkan, dalam satu tempat</h2><p>Setiap tombol terhubung ke backend dan model AI sungguhan.</p></div>
        <div class="ld-grid">${FEATURES.map(([ic, t, d]) => `<div class="card ld-card"><div class="ti">${ic}</div><h3>${t}</h3><p>${d}</p></div>`).join('')}</div>
      </div></section>

      <section class="ld-sec alt" id="ld-model"><div class="ld-wrap ld-split">
        <div><h2>Pilih model AI sesuka Anda</h2>
          <p>DEPAI V2.0 dan DEPAI V2 adalah lapisan DEPAI (system prompt, mode kerja, dan tools seperti ZIP editor serta validator) yang berjalan di atas model dasar pihak ketiga melalui OpenRouter. Anda bisa mengganti model dasarnya kapan saja langsung dari chat.</p>
          <p class="muted small">Transparan: DEPAI bukan foundation model yang dilatih sendiri. Model dasar yang menjawab selalu ditampilkan di setiap pesan.</p></div>
        <div class="ld-models">${MODELS.map((m) => `<span>${esc(m)}</span>`).join('')}<span class="more">dan ratusan model lain</span></div>
      </div></section>

      <section class="ld-sec" id="ld-cara"><div class="ld-wrap">
        <div class="ld-head"><h2>Edit project lewat ZIP dalam 4 langkah</h2><p>Dari upload sampai download, tanpa menyalin kode satu per satu.</p></div>
        <ol class="ld-steps">${STEPS.map(([t, d], i) => `<li><span class="n">${i + 1}</span><h3>${t}</h3><p>${d}</p></li>`).join('')}</ol>
      </div></section>

      <section class="ld-sec alt" id="ld-keamanan"><div class="ld-wrap ld-split">
        <div><h2>${I.shield} Aman sejak awal</h2><p>Keamanan bukan tambahan, tetapi bagian dari desain DEPAI.</p></div>
        <ul class="ld-list">
          <li>${I.check}<span>API key dienkripsi AES-256-GCM, disamarkan, dan tidak pernah dikirim ke browser.</span></li>
          <li>${I.check}<span>Semua request AI diproksikan lewat backend dengan rate limit.</span></li>
          <li>${I.check}<span>Ekstraksi ZIP terlindungi dari ZIP Slip & ZIP bomb; file tidak dijalankan otomatis.</span></li>
          <li>${I.check}<span>Password di-hash, sesi aman, dan proteksi CSRF.</span></li>
        </ul>
      </div></section>

      <section class="ld-final"><div class="ld-wrap">
        <h2>Siap mencoba DEPAI AI?</h2><p>Buat akun, tambahkan API key OpenRouter Anda, lalu mulai chat.</p>
        <div class="row wrap" style="justify-content:center;gap:10px"><a class="btn primary lg" href="#/register">Buat akun</a><a class="btn lg" href="#/login">Masuk</a></div>
      </div></section>

      <footer class="ld-foot"><div class="ld-wrap row wrap"><span>© ${new Date().getFullYear()} DEPAI AI · One AI. Unlimited Possibilities.</span><span class="spacer"></span><a href="#/login">Masuk</a><a href="#/register">Daftar</a></div></footer>
    </div>`;
    $('.ld-theme', root).appendChild(UI.themeButton());
    $$('[data-go]', root).forEach((b) => (b.onclick = () => $(`#ld-${b.dataset.go}`, root)?.scrollIntoView({ behavior: 'smooth', block: 'start' })));
    const nav = $('.ld-nav', root); const land = $('.landing', root);
    const onScroll = () => nav.classList.toggle('scrolled', (land.scrollTop || scrollY) > 8);
    land.addEventListener('scroll', onScroll, { passive: true }); addEventListener('scroll', onScroll, { passive: true });
  }

  window.Landing = { render };
})();
