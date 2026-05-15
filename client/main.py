import logging
import signal
import sys
from .watcher import start_watching

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler("scanner_sync.log", encoding="utf-8"),
        logging.StreamHandler(sys.stdout),
    ],
)
logger = logging.getLogger(__name__)


def main():
    logger.info("扫描件同步客户端启动")

    try:
        observer = start_watching()
    except RuntimeError as e:
        logger.error(f"启动失败: {e}")
        sys.exit(1)

    def shutdown(sig, frame):
        logger.info("正在退出...")
        observer.stop()
        observer.join()
        sys.exit(0)

    signal.signal(signal.SIGINT, shutdown)
    signal.signal(signal.SIGTERM, shutdown)

    try:
        observer.join()
    except KeyboardInterrupt:
        shutdown(None, None)


if __name__ == "__main__":
    main()
