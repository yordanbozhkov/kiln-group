"""Start the API on loopback: python -m quanta_api (normally via scripts/dev.ps1)."""
import uvicorn

from .app import create_app
from .config import Settings


def main() -> None:
    settings = Settings.from_env()
    lock = settings.claim_data_dir()      # one API per data folder; held until this process ends
    # Loopback only. There is deliberately no option to bind another interface in this pre-alpha.
    try:
        uvicorn.run(create_app(settings), host="127.0.0.1", port=settings.port, log_level="warning", access_log=False)
    finally:
        lock.close()


if __name__ == "__main__":
    main()
