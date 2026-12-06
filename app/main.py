"""FastAPI 应用入口，只负责组合路由和提供首页。"""

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.api import detect, save, upload
from app.core.config import HOST, MAX_UPLOAD_MB, PORT, WEB_DIR
from app.core.db import init_db


@asynccontextmanager
async def lifespan(app: FastAPI):
    """网站启动时初始化本地数据库。"""
    init_db()
    yield


app = FastAPI(
    title="Homework Writer",
    description="手写作业识别与处理网站——OCR 前图片处理",
    docs_url="/api/docs",
    redoc_url=None,
    lifespan=lifespan,
)

# 注册三个业务接口，上传已开放，识别和保存仍是占位提示。
app.include_router(upload.router)
app.include_router(detect.router)
app.include_router(save.router)

# 原生 HTML、CSS、JS 统一从 web 目录提供。
app.mount("/static", StaticFiles(directory=WEB_DIR), name="static")


@app.get("/", include_in_schema=False)
def read_index():
    """返回网站首页。"""
    return FileResponse(Path(WEB_DIR) / "index.html")


@app.get("/api/health")
def health_check():
    """供前端检查后端是否正常通信。"""
    return {
        "status": "ok",
        "stage": 9,
        "max_upload_mb": MAX_UPLOAD_MB,
        "message": "后端连接正常",
    }


if __name__ == "__main__":
    # 直接运行 python -m app.main 时，使用 .env 中的地址和端口。
    import uvicorn

    uvicorn.run(app, host=HOST, port=PORT)
