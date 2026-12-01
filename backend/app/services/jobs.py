"""Worker pemrosesan project (Project Builder, ZIP editor, fix/optimize/explain, scraper generator).

Job disimpan di tabel processing_jobs dan diambil dengan `FOR UPDATE SKIP LOCKED`, sehingga worker bisa
berjalan embedded di proses API (EMBEDDED_WORKER=true) ATAU sebagai proses terpisah: `python -m app.worker`.
"""
from __future__ import annotations

import asyncio
import logging
import os
import time

from ..core import db
from . import checks, fileops, projects
from . import workspace as ws
from .llm import gateway, prompts
from .llm.providers import ProviderError

log = logging.getLogger("depai.jobs")
BUILDER_MAX_TOKENS = int(os.getenv("BUILDER_MAX_TOKENS", "32000"))
MAX_CONTINUATIONS = int(os.getenv("BUILDER_MAX_CONTINUATIONS", "3"))

TASK_TEXT = {
    "edit": "Lakukan perubahan berikut pada project. Pertahankan fitur yang tidak diminta untuk diubah.",
    "fix": "Temukan dan perbaiki SEMUA error (sintaks, runtime yang jelas terlihat, import salah, dependency hilang, bug logika, endpoint/API yang tidak berfungsi). Jelaskan akar masalah setiap perbaikan.",
    "optimize": "Optimalkan kode: performa, keterbacaan, keamanan (validasi input, parameterized query, secret di env), dan struktur — tanpa mengubah perilaku/fitur yang ada.",
    "explain": "Jelaskan project ini secara menyeluruh: tujuan, arsitektur, alur data, peran setiap file/folder penting, hubungan antarfile, cara menjalankan, serta potensi bug/risiko keamanan. JANGAN menulis blok <depai_file>.",
}


class JobCancelled(Exception):
    pass


async def _log(job_id: str, msg: str, progress: int | None = None) -> None:
    entry = {"t": time.strftime("%H:%M:%S"), "msg": msg}
    if progress is None:
        await db.execute("UPDATE processing_jobs SET logs = logs || $2::jsonb WHERE id=$1", job_id, [entry])
    else:
        await db.execute("UPDATE processing_jobs SET logs = logs || $2::jsonb, progress=$3 WHERE id=$1", job_id, [entry], progress)
    status = await db.fetchval("SELECT status FROM processing_jobs WHERE id=$1", job_id)
    if status == "cancelled":
        raise JobCancelled()


async def _stream_to_job(job_id: str, user_id: str, model: dict, system: str, messages: list[dict]) -> tuple[str, str | None]:
    buf, stop_reason, last = [], None, time.monotonic()
    async for ev in gateway.stream(user_id, model, system, messages, kind="build", max_tokens=max(BUILDER_MAX_TOKENS, model["max_tokens"])):
        if ev["type"] == "text":
            buf.append(ev["text"])
            if time.monotonic() - last > 2:
                last = time.monotonic()
                await db.execute("UPDATE processing_jobs SET result = result || jsonb_build_object('live', $2::text) WHERE id=$1",
                                 job_id, "".join(buf)[-6000:])
                if await db.fetchval("SELECT status FROM processing_jobs WHERE id=$1", job_id) == "cancelled":
                    raise JobCancelled()
        elif ev["type"] == "stop":
            stop_reason = ev["reason"]
    return "".join(buf), stop_reason


def _spec_text(job: dict) -> str:
    p = job["payload"]
    if job["type"] == "scraper":
        cfg = p.get("scraper", {})
        return (f"Buat project web scraper LENGKAP.\nBahasa: {cfg.get('language','python')}\nLibrary: {cfg.get('library','requests+beautifulsoup4')}\n"
                f"Target URL: {cfg.get('url','')}\nData yang diambil: {cfg.get('fields','')}\nPagination: {cfg.get('pagination','tidak')}\n"
                f"Export: {', '.join(cfg.get('export', ['json']))}\nTimeout: {cfg.get('timeout',20)} detik\nDelay antar request (rate limit): {cfg.get('delay',1.5)} detik\n"
                f"Retry: {cfg.get('retries',3)}x dengan exponential backoff\nBatas maksimal request: {cfg.get('max_requests',100)}\n"
                f"Hasil pemeriksaan robots.txt dari server DEPAI: {cfg.get('robots_report','belum diperiksa')}\n"
                f"Instruksi tambahan: {p.get('prompt','')}\n\n"
                "Wajib: file config terpisah (config.json / .env.example), logging ke file & console, error handling, pemeriksaan robots.txt saat runtime, "
                "User-Agent yang jujur, tidak mengambil data pribadi, README berisi cara install & menjalankan.")
    stack = f"\nStack yang diminta: {p['stack']}" if p.get("stack") else ""
    return f"{p.get('prompt','')}{stack}"


async def run_job(job: dict) -> None:
    job_id, user_id, pid = str(job["id"]), str(job["user_id"]), str(job["project_id"])
    model = await gateway.get_model(job["model_id"] or "depai-v2.0")
    auto_fix = bool(job["payload"].get("auto_fix", True))
    jtype = job["type"]
    result: dict = {"changed": [], "summary_text": ""}
    proj = await projects.get_project(user_id, pid)
    await _log(job_id, f"Model: {model['display_name']} ({model['provider']}/{model['base_model']})", 5)

    if jtype in {"generate", "scraper"}:
        await _log(job_id, "Menganalisis instruksi & menentukan teknologi…", 10)
        system = prompts.system_prompt_for(model, "scraper" if jtype == "scraper" else "code", with_file_ops=True,
                                           extra=prompts.PROJECT_BUILDER)
        messages = [{"role": "user", "content": _spec_text(job) + "\n\nMulai dengan rencana singkat (teknologi + struktur folder), lalu tulis SEMUA file dengan blok <depai_file>."}]
    else:
        await _log(job_id, "Membaca struktur & isi workspace project…", 10)
        ctx, loaded, partial = projects.build_context(pid, job["payload"].get("prompt", ""))
        await _log(job_id, f"{len(loaded)} file dimuat ke konteks{' (sebagian, project besar)' if partial else ''}", 15)
        system = prompts.system_prompt_for(model, "code", with_file_ops=(jtype != "explain"), extra=ctx)
        messages = [{"role": "user", "content": f"{TASK_TEXT[jtype]}\n\nInstruksi pengguna: {job['payload'].get('prompt') or '(tidak ada tambahan)'}"}]

    await _log(job_id, "Menghasilkan kode…" if jtype != "explain" else "Menyusun penjelasan…", 20)
    text, stop = await _stream_to_job(job_id, user_id, model, system, messages)
    all_text = [text]
    if jtype == "explain":
        result["explanation"] = text
        result["summary_text"] = text
    else:
        summary = await projects.apply_ai_output(user_id, pid, text, f"{jtype}: {job['payload'].get('prompt','')[:150]}")
        result["changed"] += summary["changed"]
        await _log(job_id, f"{len(summary['changed'])} file diterapkan ke workspace (v{summary.get('version','-')})", 55)
        # pemrosesan bertahap: lanjutkan bila output terpotong karena batas token
        rounds = 0
        while (stop in {"max_tokens", "length"} or fileops.has_partial_block(text)) and rounds < MAX_CONTINUATIONS:
            rounds += 1
            await _log(job_id, f"Output mencapai batas token — melanjutkan bagian {rounds + 1}…", 55 + rounds * 5)
            tree = ws.tree_text(ws.list_tree(ws.workspace(pid)))
            messages = [messages[0], {"role": "assistant", "content": fileops.strip_ops_for_display(text)},
                        {"role": "user", "content": f"Output sebelumnya terpotong. File yang SUDAH ada di workspace:\n{tree}\n\n"
                                                    "Lanjutkan: tulis file yang belum dibuat/terpotong sesuai rencana (isi lengkap). Jangan ulangi file yang sudah lengkap."}]
            text, stop = await _stream_to_job(job_id, user_id, model, system, messages)
            all_text.append(text)
            s2 = await projects.apply_ai_output(user_id, pid, text, f"{jtype} (lanjutan {rounds})")
            result["changed"] += s2["changed"]

        await _log(job_id, "Memvalidasi struktur & sintaks (statis, tanpa mengeksekusi kode)…", 75)
        root = ws.workspace(pid)
        files = ws.list_tree(root)
        changed_paths = sorted({c["path"] for c in result["changed"] if c["action"] != "deleted"})
        chk = checks.check_files(root, changed_paths)
        warnings = checks.validate_structure(files)
        await _log(job_id, f"Pemeriksaan: {chk['checked']} file dicek, {chk['errors']} error", 80)

        if chk["errors"] and auto_fix:
            await _log(job_id, "Memperbaiki error yang ditemukan secara otomatis…", 85)
            errs = "\n".join(f"- {r['path']} ({r['tool']}): {r['message']}" for r in chk["results"] if r["status"] == "error")
            bad = [r["path"] for r in chk["results"] if r["status"] == "error"]
            ctx, _, _ = projects.build_context(pid, "", selected=bad)
            fix_system = prompts.system_prompt_for(model, "code", with_file_ops=True, extra=ctx)
            fix_text, _ = await _stream_to_job(job_id, user_id, model, fix_system,
                                               [{"role": "user", "content": f"Pemeriksaan sintaks DEPAI menemukan error berikut:\n{errs}\n\nPerbaiki file tersebut (tulis ulang isi lengkap)."}])
            all_text.append(fix_text)
            s3 = await projects.apply_ai_output(user_id, pid, fix_text, "auto-fix sintaks")
            result["changed"] += s3["changed"]
            chk = checks.check_files(root, sorted({c["path"] for c in result["changed"] if c["action"] != "deleted"}))
            await _log(job_id, f"Setelah auto-fix: {chk['errors']} error tersisa", 90)

        test = await asyncio.to_thread(checks.run_tests_in_sandbox, root) if job["payload"].get("run_tests") else None
        if test:
            await _log(job_id, f"Sandbox test: {test['status']}", 92)
        # gabungkan daftar perubahan (path unik, aksi terakhir)
        merged: dict[str, dict] = {}
        for c in result["changed"]:
            prev = merged.get(c["path"])
            merged[c["path"]] = {**c, "action": prev["action"] if prev and prev["action"] == "created" and c["action"] != "deleted" else c["action"]}
        result["changed"] = list(merged.values())
        result.update(checks=chk, warnings=warnings, sandbox=test,
                      summary_text=fileops.strip_ops_for_display("\n\n".join(all_text))[-20000:])
        if jtype in {"generate", "scraper"} and proj:
            await db.execute("UPDATE projects SET stack=$2 WHERE id=$1", pid, projects.detect_stack(files))

    p2 = await projects.get_project(user_id, pid)
    result["version"] = p2["version"] if p2 else None
    result["download_url"] = f"/api/projects/{pid}/export"
    result.pop("live", None)
    await db.execute("UPDATE processing_jobs SET status='succeeded', progress=100, result=$2, finished_at=now() WHERE id=$1",
                     job_id, result)
    await _log(job_id, "Selesai ✓", 100)


async def claim_job() -> dict | None:
    row = await db.fetchrow("""UPDATE processing_jobs SET status='running', started_at=now()
        WHERE id = (SELECT id FROM processing_jobs WHERE status='queued' ORDER BY created_at FOR UPDATE SKIP LOCKED LIMIT 1)
        RETURNING *""")
    return dict(row) if row else None


async def execute(job: dict) -> None:
    job_id = str(job["id"])
    try:
        await run_job(job)
    except JobCancelled:
        await db.execute("UPDATE processing_jobs SET finished_at=now() WHERE id=$1", job_id)
    except ProviderError as e:
        await db.execute("UPDATE processing_jobs SET status='failed', error=$2, finished_at=now() WHERE id=$1", job_id, e.user_message)
    except Exception as e:  # noqa: BLE001
        log.exception("job %s gagal", job_id)
        await db.execute("UPDATE processing_jobs SET status='failed', error=$2, finished_at=now() WHERE id=$1", job_id,
                         f"{e.__class__.__name__}: {str(e)[:400]}")
    finally:
        await db.execute("UPDATE projects SET status='ready' WHERE id=$1", job["project_id"])


async def worker_loop(stop: asyncio.Event, concurrency: int = 2) -> None:
    await db.execute("UPDATE processing_jobs SET status='failed', error='Worker restart saat job berjalan', finished_at=now() "
                     "WHERE status='running' AND started_at < now() - interval '30 minutes'")
    sem = asyncio.Semaphore(concurrency)
    tasks: set[asyncio.Task] = set()
    log.info("DEPAI worker aktif (concurrency=%s)", concurrency)
    while not stop.is_set():
        try:
            if sem.locked():
                await asyncio.sleep(0.5)
                continue
            job = await claim_job()
            if not job:
                try:
                    await asyncio.wait_for(stop.wait(), timeout=1.5)
                except asyncio.TimeoutError:
                    pass
                continue
            await sem.acquire()

            async def _run(j=job):
                try:
                    await execute(j)
                finally:
                    sem.release()
            t = asyncio.create_task(_run())
            tasks.add(t)
            t.add_done_callback(tasks.discard)
        except Exception:  # noqa: BLE001
            log.exception("worker loop error")
            await asyncio.sleep(3)
    for t in tasks:
        t.cancel()
