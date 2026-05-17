import logging
import os
import time
from datetime import datetime
from watchdog.events import FileSystemEventHandler
from watchdog.observers import Observer

from . import config
from .pdf_processor import extract_first_page, rotate_pdf
from .baidu_ocr import recognize
from .ai_namer import summarize_to_filename
from .uploader import Uploader
from .server_config import ServerConfig

logger = logging.getLogger(__name__)


class ScanHandler(FileSystemEventHandler):
    def __init__(self, uploader: Uploader, server_cfg: ServerConfig):
        self.uploader = uploader
        self.server_cfg = server_cfg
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

    def _ocr_text(self, image):
        """百度 OCR 提取文字，同时上报用量。"""
        result = recognize(image, config.BAIDU_OCR_API_KEY, config.BAIDU_OCR_SECRET_KEY)
        self.server_cfg.report_usage("baidu_ocr")
        words = result["words"]
        text = " ".join(words)
        logger.info(f"百度 OCR: {len(words)}行 ({len(text)}字)")
        return text

    def _handle(self, filepath: str):
        logger.info(f"检测到新文件: {filepath}")

        # 1. 等待写入完成
        if not self._wait_stable(filepath):
            logger.error(f"文件写入超时: {filepath}")
            return

        # 2. 从服务端获取当前配置
        scfg = self.server_cfg.fetch()
        need_rename = scfg["enable_rename"]
        need_rotate = scfg["enable_rotate"]
        size_limit_bytes = scfg["file_size_limit_mb"] * 1024 * 1024

        new_path = filepath
        new_name = os.path.basename(filepath)

        # 3. 旋转校正
        if need_rotate:
            try:
                rotate_pdf(filepath)
            except Exception as e:
                logger.warning(f"旋转校正失败，使用原文件上传: {e}")

        # 4. AI 重命名（PDF 已完成旋转，直接 OCR 首页文字）
        if need_rename:
            try:
                image = extract_first_page(new_path)
                ocr_text = self._ocr_text(image)
            except Exception as e:
                logger.warning(f"OCR 失败，使用默认名: {e}")
                ocr_text = ""

            if ocr_text:
                try:
                    topic = summarize_to_filename(ocr_text, config.DEEPSEEK_API_KEY, config.DEEPSEEK_BASE_URL)
                    self.server_cfg.report_usage("deepseek")
                except Exception:
                    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
                    topic = f"扫描件_{ts}"
                    logger.warning(f"DeepSeek 命名失败，使用默认名: {topic}")
            else:
                ts = datetime.now().strftime("%Y%m%d_%H%M%S")
                topic = f"扫描件_{ts}"

            safe_topic = "".join(c for c in topic if c not in r'<>:"/\|?*').strip()
            if not safe_topic:
                safe_topic = "未知文档"

            dir_name = os.path.dirname(new_path)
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
                new_path = [p for p in (filepath, new_path) if os.path.exists(p)]
                new_path = new_path[0] if new_path else filepath
                new_name = os.path.basename(new_path)

        # 5. 大小检查
        if not os.path.exists(new_path):
            logger.error(f"文件不存在: {new_path}")
            return

        final_size = os.path.getsize(new_path)
        if size_limit_bytes > 0 and final_size > size_limit_bytes:
            logger.info(f"文件超过大小限制 ({final_size / 1024 / 1024:.1f}MB > {scfg['file_size_limit_mb']}MB)，跳过同步")
            return

        # 6. 上传（检查服务端是否允许上传）
        if not scfg.get("enable_upload", True):
            logger.info(f"上传功能已被管理员限制，跳过: {new_name}")
            return

        success = self.uploader.upload(new_path, new_name)

        # 7. 移动到已同步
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
    server_cfg = ServerConfig(config.SERVER_URL, config.CLIENT_USERNAME, config.CLIENT_PASSWORD)

    # 早期鉴权检查，避免静默失败
    if not uploader._ensure_auth():
        raise RuntimeError(
            f"登录失败，请检查用户名和密码是否正确: "
            f"{config.CLIENT_USERNAME}@{config.SERVER_URL}"
        )

    # 从服务端拉取 API 密钥配置
    secret = server_cfg.fetch_secret_config()
    if secret.get("baidu_api_key"):
        config.BAIDU_OCR_API_KEY = secret["baidu_api_key"]
        config.BAIDU_OCR_SECRET_KEY = secret.get("baidu_secret_key", "")
        config.DEEPSEEK_API_KEY = secret.get("deepseek_api_key", "")
        config.DEEPSEEK_BASE_URL = secret.get("deepseek_base_url", "https://api.deepseek.com")
        logger.info("已从服务端加载 API 密钥")
    else:
        logger.warning("未从服务端获取到 API 密钥，将使用本地默认值")

    handler = ScanHandler(uploader, server_cfg)
    observer = Observer()
    observer.schedule(handler, config.WATCH_FOLDER, recursive=False)
    observer.start()
    logger.info(f"开始监视: {config.WATCH_FOLDER}  |  功能开关由服务端控制")
    return observer
