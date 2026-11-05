from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from .db import Database
from .settings_store import SettingsStore

from . import dashboard, settings_page, state
from .auth import LoginRequired
from .auth import router as auth_router
from .editable_settings import AUTHORITY_EDITABLE_SETTINGS
from .settings import get_settings


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    settings.authority_data_dir.mkdir(parents=True, exist_ok=True)

    state.settings = settings
    db = Database(settings.db_path)
    state.settings_store = SettingsStore(
        db, secret_key=settings.authority_secret_key, editable=AUTHORITY_EDITABLE_SETTINGS
    )
    state.rebuild_thehive_client()
    yield


app = FastAPI(title="sand5g-authorities-portal", version="0.1.0", lifespan=lifespan)
app.mount(
    "/static",
    StaticFiles(directory=Path(__file__).resolve().parent / "static"),
    name="static",
)


@app.exception_handler(LoginRequired)
async def login_required_handler(request, exc: LoginRequired):
    return RedirectResponse(f"/login?next={exc.next_url}", status_code=303)


@app.get("/health")
def health():
    return {"status": "ok"}


app.include_router(auth_router)
app.include_router(settings_page.router)
app.include_router(dashboard.router)
