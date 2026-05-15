import logging
import os
import time
from datetime import datetime
from watchdog.events import FileSystemEventHandler
from watchdog.observers import Observer

from . import config
from .pdf_processor import extract_first_page
from .baidu_ocr import recognize, get_correction_angle
from .ai_namer import summarize_to_filename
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

    def _do_ocr(self, image):
        """调用百度 OCR，返回 (angle, text)。失败抛异常。"""
        result = recognize(image, config.BAIDU_OCR_API_KEY, config.BAIDU_OCR_SECRET_KEY)
        angle = get_correction_angle(result["direction"])
        text = " ".join(result["words"])
        logger.info(f"百度 OCR: direction={result['direction']}, 文字={len(result['words'])}行")
        return angle, text

    def _handle(self, filepath: str):
        logger.info(f"检测到新文件: {filepath}")

        # 1. 等待写入完成
        if not self._wait_stable(filepath):
            logger.error(f"文件写入超时: {filepath}")
            return

        new_path = filepath
        new_name = os.path.basename(filepath)
        need_rename = config.ENABLE_RENAME
        need_rotate = config.ENABLE_ROTATE
        angle = 0
        ocr_text = ""

        # 2. OCR + 旋转 + 命名
        if need_rename or need_rotate:
            try:
                image = extract_first_page(filepath)
                angle, ocr_text = self._do_ocr(image)
            except Exception as e:
                logger.warning(f"百度 OCR 失败，跳过处理: {e}")
                need_rotate = False
                need_rename = False

        # 旋转处理
        if need_rotate and angle != 0:
            try:
                image = extract_first_page(filepath)
                from .pdf_processor import rotate_pdf
                rotate_pdf(filepath)
                logger.info(f"已旋转校正: {new_name} ({angle}°)")
            except Exception as e:
                logger.warning(f"旋转校正失败，使用原文件: {e}")
        elif need_rotate:
            logger.info(f"无需旋转: {new_name}")

        # 重命名
        if need_rename and ocr_text:
            try:
                topic = summarize_to_filename(ocr_text, config.DEEPSEEK_API_KEY, config.DEEPSEEK_BASE_URL)
            except Exception:
                ts = datetime.now().strftime("%Y%m%d_%H%M%S")
                topic = f"扫描件_{ts}"
                logger.warning(f"DeepSeek 命名失败，使用默认名: {topic}")

            safe_topic = "".join(c for c in topic if c not in r'<>:"/\|?*').strip()
            if not safe_topic:
                safe_topic = "未知文档"

            dir_name = os.path.dirname(filepath)
            new_name = f"{safe_topic}.pdf"
            new_path = os.path.join(dir_name, new_name)

            counter = 1
            while os.path.exists(new_path):
                new_name = f"{safe_topic}_{counter}.pdf"
                new_path = os.path.join(dir_name, new_name)
                counter += 1

            try:
                os.rename(filepath, new_path)
                logger.info(f"已重命名: {os.path.basename(filepath)} → {new_name}")
            except OSError as e:
                logger.warning(f"重命名失败，使用原文件名上传: {e}")
                new_path = filepath
                new_name = os.path.basename(filepath)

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
    logger.info(
        f"重命名: {'开启' if config.ENABLE_RENAME else '关闭'} | "
        f"旋转校正: {'开启' if config.ENABLE_ROTATE else '关闭'} | "
        f"大小限制: {config.FILE_SIZE_LIMIT_MB}MB"
    )
    return observer
