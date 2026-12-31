import logging

from aiohttp import web

from . import config
from .app import App


async def factory():
    return App().build()


logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
print(f"{config.APP_NAME}: http://localhost:{config.PORT}")
# Loopback only, on purpose: anyone who can open this page gets a shell in the lab.
web.run_app(factory(), host="127.0.0.1", port=config.PORT, print=None, access_log=None,
            shutdown_timeout=2)
