"""Run the local web harness on loopback by default."""

import os

import uvicorn


def main() -> None:
    uvicorn.run(
        "web_harness.app:app",
        host=os.getenv("GEOMETRY_WEB_HOST", "127.0.0.1"),
        port=int(os.getenv("GEOMETRY_WEB_PORT", "8000")),
        access_log=False,
    )


if __name__ == "__main__":
    main()
