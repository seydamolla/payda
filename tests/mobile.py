"""Exercise the real phone listener on loopback only, with synthetic credentials."""
import os
import subprocess
from threading import Thread
from time import monotonic, sleep
from unittest.mock import patch

import uvicorn

from backend import phone
from backend.demo import app


def run():
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=18231, log_level="error"))
    worker = Thread(target=server.run, daemon=True)
    worker.start()
    try:
        timeout = monotonic()+6
        while not server.started and monotonic()<timeout:
            sleep(0.05)
        assert server.started
        key = "x"*43
        with (patch.object(phone, "lan_address", return_value="127.0.0.1"),
              patch.object(phone, "PORT", 18232),
              patch.object(phone, "secrets", wraps=phone.secrets) as secrets):
            secrets.token_urlsafe.return_value = key
            return subprocess.run(["node", "tests/mobile.cjs"],
                                  env={**os.environ, "PAYDA_TEST_PAIR": key}).returncode
    finally:
        server.should_exit = True
        if phone._session:
            phone._session.server.should_exit = True
        worker.join(timeout=4)


if __name__ == "__main__":
    raise SystemExit(run())
