"""Alat bantu Web Scraping Assistant: pemeriksaan robots.txt dengan proteksi SSRF."""
from __future__ import annotations

import asyncio
import ipaddress
import socket
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser

import httpx

UA = "DEPAI-AI-ScraperAssistant/2.0 (+robots-check)"
PERSONAL_HINTS = ("email", "e-mail", "phone", "telepon", "nomor hp", "whatsapp", "ktp", "nik", "alamat rumah", "password",
                  "kartu kredit", "credit card", "ssn", "tanggal lahir")


class UnsafeURL(ValueError):
    pass


async def assert_public_url(url: str) -> str:
    p = urlparse(url)
    if p.scheme not in {"http", "https"} or not p.hostname:
        raise UnsafeURL("URL harus http(s) dengan hostname")
    try:
        infos = await asyncio.to_thread(socket.getaddrinfo, p.hostname, p.port or (443 if p.scheme == "https" else 80))
    except socket.gaierror as e:
        raise UnsafeURL(f"Host tidak dapat di-resolve: {p.hostname}") from e
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast or ip.is_unspecified:
            raise UnsafeURL("Alamat internal/privat tidak diizinkan (proteksi SSRF)")
    return f"{p.scheme}://{p.netloc}"


async def check_robots(url: str, user_agent: str = "*") -> dict:
    origin = await assert_public_url(url)
    robots_url = origin + "/robots.txt"
    out = {"url": url, "robots_url": robots_url, "allowed": True, "crawl_delay": None, "status": None, "sitemaps": [], "notes": []}
    try:
        async with httpx.AsyncClient(timeout=10, follow_redirects=False, headers={"User-Agent": UA}) as c:
            r = await c.get(robots_url)
        out["status"] = r.status_code
        if r.status_code in (401, 403):
            out["allowed"] = False
            out["notes"].append("robots.txt mengembalikan 401/403 — anggap seluruh situs tidak boleh diakses otomatis.")
        elif r.status_code >= 400:
            out["notes"].append("robots.txt tidak ditemukan — tidak ada larangan eksplisit, tetap patuhi Terms of Service situs.")
        else:
            rp = RobotFileParser()
            rp.parse(r.text[:500_000].splitlines())
            out["allowed"] = rp.can_fetch(user_agent, url)
            out["crawl_delay"] = rp.crawl_delay(user_agent)
            out["sitemaps"] = rp.site_maps() or []
            out["robots_excerpt"] = r.text[:2000]
    except httpx.HTTPError as e:
        out["notes"].append(f"Gagal mengambil robots.txt: {e.__class__.__name__}")
    out["notes"].append("Selalu baca Terms of Service situs. Jangan mengambil data pribadi atau konten di balik login tanpa izin.")
    return out


def personal_data_warning(fields: str) -> str | None:
    f = fields.lower()
    hits = [h for h in PERSONAL_HINTS if h in f]
    if hits:
        return f"Field berpotensi data pribadi ({', '.join(hits)}). DEPAI tidak akan membuat scraper untuk pengumpulan data pribadi secara massal."
    return None
