import asyncio
import os
import shutil
from pathlib import Path

from src.utils.logger import get_logger

log = get_logger("utils.file_watcher")


async def find_resume_pdf(directory: str, boss_chat_name: str, timeout: int = 10) -> str | None:
    """在目录中查找包含候选人名字的 PDF 文件，等待最多 timeout 秒"""
    dir_path = Path(directory)
    log.info("find_resume_pdf_start", directory=directory, name=boss_chat_name)

    elapsed = 0.0
    interval = 0.5
    while elapsed < timeout:
        for f in sorted(dir_path.glob("*.pdf"), key=os.path.getmtime, reverse=True):
            if boss_chat_name in f.name:
                full_path = str(f)
                log.info("find_resume_pdf_found", file=full_path, elapsed=elapsed)
                return full_path
        await asyncio.sleep(interval)
        elapsed += interval

    log.warning("find_resume_pdf_not_found", name=boss_chat_name, timeout=timeout)
    return None


def move_pdf_to_dest(src_path: str, dest_dir: str) -> str:
    """将 PDF 从下载目录移动到目标目录，返回最终路径"""
    dest = Path(dest_dir)
    dest.mkdir(parents=True, exist_ok=True)
    filename = os.path.basename(src_path)
    dest_path = str(dest / filename)
    shutil.move(src_path, dest_path)
    log.info("move_pdf_done", src=src_path, dest=dest_path)
    return dest_path
