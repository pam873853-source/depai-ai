"""Worker terpisah untuk job Project Builder / ZIP editor.
Jalankan: python -m app.worker   (set EMBEDDED_WORKER=false di proses API agar job hanya diproses di sini)."""
from __future__ import annotations

import asyncio
import logging
import signal

from .core import db
from .core.config import settings
from .services import jobs

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


async def main() -> None:
    await db.connect()
    await db.migrate()
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, stop.set)
        except NotImplementedError:
            pass
    await jobs.worker_loop(stop, settings.worker_concurrency)
    await db.close()


if __name__ == "__main__":
    asyncio.run(main())
