import uvicorn

from .settings import get_settings


def main() -> None:
    settings = get_settings()
    uvicorn.run("authorities_portal.app:app", host="0.0.0.0", port=settings.authority_port)


if __name__ == "__main__":
    main()
