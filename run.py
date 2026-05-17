import sys
import os

try:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from client.main import main
except Exception as e:
    print(f"\n配置文件错误: {e}")
    print("请联系开发者: 773605509@qq.com\n")
    input("按 Enter 键退出...")
    sys.exit(1)

if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(f"\n程序启动失败: {e}")
        print("请联系开发者: 773605509@qq.com\n")
        input("按 Enter 键退出...")
        sys.exit(1)
