import pymysql
import aiomysql
from src.utils.config_loader import load_config

_pool = None


def get_db_config():
    config = load_config()
    return config.database


def get_sync_connection():
    db = get_db_config()
    return pymysql.connect(
        host=db.host,
        port=db.port,
        user=db.user,
        password=db.password,
        database=db.database,
        charset="utf8mb4",
        cursorclass=pymysql.cursors.DictCursor,
    )


async def get_pool():
    global _pool
    if _pool is None:
        db = get_db_config()
        _pool = await aiomysql.create_pool(
            host=db.host,
            port=db.port,
            user=db.user,
            password=db.password,
            db=db.database,
            charset="utf8mb4",
            autocommit=True,
            minsize=2,
            maxsize=10,
            pool_recycle=10800,
        )
    return _pool


async def get_db():
    pool = await get_pool()
    conn = await pool.acquire()
    try:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            yield cur
    finally:
        pool.release(conn)


async def close_pool():
    global _pool
    if _pool is not None:
        _pool.close()
        await _pool.wait_closed()
        _pool = None
