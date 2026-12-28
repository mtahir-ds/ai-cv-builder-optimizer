"""Start the server locally or in production: python run.py"""

import os
import sys

import uvicorn

if __name__ == "__main__":
    uvicorn.run(
        "app.main:app",
        host=os.getenv("HOST", "127.0.0.1"),
        port=int(os.getenv("PORT", "8000")),
        # the Postgres driver cannot use Windows' default event loop
        loop="asyncio:SelectorEventLoop" if sys.platform == "win32" else "auto",
        proxy_headers=True,
        forwarded_allow_ips="*",   # behind the host's proxy: use the real client IP for rate limits
        access_log=False,          # we log requests ourselves, with session ids shortened
    )
