import logging
import os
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

    from . import config
    from .startup import verify_credentials, prompt_credentials

    # === 步骤1：验证登录凭证 ===
    for attempt in range(3):
        if not config.CLIENT_USERNAME or not config.CLIENT_PASSWORD:
            if prompt_credentials(config.SERVER_URL):
                break
        else:
            if verify_credentials(config.SERVER_URL, config.CLIENT_USERNAME, config.CLIENT_PASSWORD):
                break
            print("\n配置文件中的用户名或密码错误！")
            config.CLIENT_USERNAME = ""
            config.CLIENT_PASSWORD = ""

        if attempt == 2:
            print("\n登录失败次数过多。")
            print("请联系开发者: 773605509@qq.com\n")
            input("按 Enter 键退出...")
            sys.exit(1)
    else:
        print("\n登录失败次数过多。")
        print("请联系开发者: 773605509@qq.com\n")
        input("按 Enter 键退出...")
        sys.exit(1)

    # === 步骤2：确保监视文件夹 ===
    if not config.WATCH_FOLDER:
        from .startup import pick_watch_folder
        folder = pick_watch_folder()
        if not folder:
            print("未选择监视文件夹，程序退出。")
            input("按 Enter 键退出...")
            sys.exit(1)
        config.WATCH_FOLDER = folder
        config.SYNCED_DIR = os.path.join(folder, "已同步")

    # === 步骤3：启动监视 ===
    try:
        observer = start_watching()
    except RuntimeError as e:
        logger.error(f"启动失败: {e}")
        print(f"\n启动失败: {e}")
        print("请联系开发者: 773605509@qq.com\n")
        input("按 Enter 键退出...")
        sys.exit(1)

    # === 步骤4：开机自启 ===
    try:
        from .startup import enable_auto_start
        if not config.AUTO_START_ENABLED:
            enable_auto_start()
    except Exception as e:
        logger.warning(f"开机自启设置失败: {e}")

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
