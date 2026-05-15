import logging
import os
import time
from datetime import datetime
from watchdog.events import FileSystemEventHandler
from watchdog.observers import Observer

from . import config
from .pdf_processor import extract_first_page, auto_rotate, rotate_pdf
from .ai_namer import get_topic_name
from .uploader import Uploader

logger = logging.getLogger(__name__)


class ScanHandler(FileSystemEventHandler):
    def __init__(self, uploader: Uploader):
        self.uploader = uploader
        self._processing: set[str] = set()

    def on_created(self, event):
        if event.is_directory:
            return
        filepath = event.src_path
        if not filepath.lower().endswith(".pdf"):
            return
        if filepath in self._processing:
            return

        self._processing.add(filepath)
        try:
            self._handle(filepath)
        except Exception:
            logger.exception(f"处理文件失败: {filepath}")
        finally:
            self._processing.discard(filepath)

    def _wait_stable(self, filepath: str, timeout: float = 30) -> bool:
        """等待文件写入完成（大小不再变化）。"""
        start = time.time()
        last_size = -1
        while time.time() - start < timeout:
            try:
                size = os.path.getsize(filepath)
                if size == last_size and size > 0:
                    return True
                last_size = size
            except OSError:
                pass
            time.sleep(1)
        return False

    def _handle(self, filepath: str):
        logger.info(f"检测到新文件: {filepath}")

        # 1. 等待写入完成
        if not self._wait_stable(filepath):
            logger.error(f"文件写入超时: {filepath}")
            return

        # 2. 确定最终文件路径（可能需要重命名）
        new_path = filepath
        new_name = os.path.basename(filepath)

        if config.ENABLE_RENAME:
            # 提取首页 + 可选旋转
            try:
                image = extract_first_page(filepath)
                if config.ENABLE_ROTATE:
                    image = auto_rotate(image)
            except Exception as e:
                logger.error(f"PDF 首页提取失败: {e}")
                return

            # AI 命名
            try:
                topic = get_topic_name(image, config.DEEPSEEK_API_KEY, config.DEEPSEEK_BASE_URL)
            except Exception:
                ts = datetime.now().strftime("%Y%m%d_%H%M%S")
                topic = f"扫描件_{ts}"
                logger.warning(f"DeepSeek 命名失败，使用默认名: {topic}")

            # 清理文件名
            safe_topic = "".join(c for c in topic if c not in r'<>:"/\|?*').strip()
            if not safe_topic:
                safe_topic = "未知文档"

            # 重命名
            dir_name = os.path.dirname(filepath)
            new_name = f"{safe_topic}.pdf"
            new_path = os.path.join(dir_name, new_name)

            counter = 1
            while os.path.exists(new_path):
                new_name = f"{safe_topic}_{counter}.pdf"
                new_path = os.path.join(dir_name, new_name)
                counter += 1

            os.rename(filepath, new_path)
            logger.info(f"已重命名: {os.path.basename(filepath)} → {new_name}")

        elif config.ENABLE_ROTATE:
            # 不重命名但需要旋转
            try:
                rotate_pdf(filepath, filepath)
                logger.info(f"已旋转校正: {new_name}")
            except Exception as e:
                logger.error(f"PDF 旋转失败: {e}")
                return

        # 3. 大小检查
        final_size = os.path.getsize(new_path)
        if config.FILE_SIZE_LIMIT_MB > 0 and final_size > config.FILE_SIZE_LIMIT_BYTES:
            logger.info(f"文件超过大小限制 ({final_size / 1024 / 1024:.1f}MB > {config.FILE_SIZE_LIMIT_MB}MB)，跳过同步")
            return

        # 4. 上传
        success = self.uploader.upload(new_path, new_name)

        # 5. 移动到已同步
        if success:
            os.makedirs(config.SYNCED_DIR, exist_ok=True)
            synced_path = os.path.join(config.SYNCED_DIR, new_name)
            counter = 1
            while os.path.exists(synced_path):
                base, ext = os.path.splitext(new_name)
                synced_path = os.path.join(config.SYNCED_DIR, f"{base}_{counter}{ext}")
                counter += 1
            os.rename(new_path, synced_path)
            logger.info(f"已移动到: {synced_path}")


def start_watching():
    os.makedirs(config.WATCH_FOLDER, exist_ok=True)
    os.makedirs(config.SYNCED_DIR, exist_ok=True)

    uploader = Uploader(config.SERVER_URL, config.CLIENT_USERNAME, config.CLIENT_PASSWORD)
    handler = ScanHandler(uploader)
    observer = Observer()
    observer.schedule(handler, config.WATCH_FOLDER, recursive=False)
    observer.start()
    logger.info(f"开始监视: {config.WATCH_FOLDER}")
    logger.info(f"重命名: {'开启' if config.ENABLE_RENAME else '关闭'} | 旋转校正: {'开启' if config.ENABLE_ROTATE else '关闭'} | 大小限制: {config.FILE_SIZE_LIMIT_MB}MB")
    return observer
