import asyncio
from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv
load_dotenv(Path(__file__).parent.parent / ".env")

# 关闭 PyAutoGUI 的 FailSafe：Bezier 曲线 + 随机过冲有小概率使鼠标瞬间擦到屏幕角落，
# 触发 FailSafe 会导致整个 Agent 主循环被异常打断（一次运行崩掉 = 一次熔断误报）。
# 生产环境用前端的"停止 Agent"按钮作为紧急停止手段，比 FailSafe 更可靠。
import pyautogui
pyautogui.FAILSAFE = False

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from src.api.calendar import router as calendar_router
from src.api.candidates import router as candidates_router
from src.api.positions import router as positions_router
from src.api.agent import router as agent_router
from src.api.settings import router as settings_router
from src.api.ws import router as ws_router
from src.db.database import get_pool, close_pool
from src.graph.builder import build_graph
from src.utils.config_loader import load_config
from src.utils.logger import get_logger

log = get_logger("main")


@asynccontextmanager
async def lifespan(app: FastAPI):
    await get_pool()
    log.info("database_connected")

    graph = build_graph()
    app.state.graph = graph
    log.info("graph_built", nodes=list(graph.get_graph().nodes.keys()))

    # 启动每日汇总后台任务
    from src.notify.daily_summary import daily_summary_loop
    app.state.daily_summary_task = asyncio.create_task(daily_summary_loop())
    log.info("daily_summary_loop_started")

    yield

    # 关停时取消后台任务
    app.state.daily_summary_task.cancel()
    try:
        await app.state.daily_summary_task
    except asyncio.CancelledError:
        pass

    await close_pool()
    log.info("shutdown_complete")


app = FastAPI(title="HR Recruitment Agent", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
async def health():
    from src.api.agent import _agent_running
    return {"status": "ok", "agent_running": _agent_running}

app.include_router(calendar_router)
app.include_router(candidates_router)
app.include_router(positions_router)
app.include_router(agent_router)
app.include_router(settings_router)
app.include_router(ws_router)


if __name__ == "__main__":
    import uvicorn
    config = load_config()
    uvicorn.run(
        "src.main:app",
        host=config.server.host,
        port=config.server.port,
        reload=False,
    )
