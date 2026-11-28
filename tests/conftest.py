import os

# aiohttp reads AIOHTTP_NOSENDFILE at import time (web_fileresponse.NOSENDFILE),
# so it must be set BEFORE any test module (or main.py) imports aiohttp.
# Native sendfile stalls aiohttp static responses on some Windows hosts and
# deadlocks TestClient when many test modules are collected in one process.
os.environ.setdefault("AIOHTTP_NOSENDFILE", "1")
