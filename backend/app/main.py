from fastapi import FastAPI

from app.api.admin import router as admin_router
from app.api.auth import router as auth_router
from app.api.chapters import router as chapters_router
from app.api.download import router as download_router
from app.api.tasks import router as tasks_router
from app.ws.progress import router as ws_router
from app.ws.user import router as ws_user_router

app = FastAPI(title="Novel Analyzer", version="0.1.0")
app.include_router(auth_router)
app.include_router(tasks_router)
app.include_router(chapters_router)
app.include_router(admin_router)
app.include_router(download_router)
app.include_router(ws_router)
app.include_router(ws_user_router)


@app.get("/api/health")
async def health():
    return {"status": "ok"}
