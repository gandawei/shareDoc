import base64
import logging
import re
from io import BytesIO
from PIL import Image
import requests

logger = logging.getLogger(__name__)

PROMPT = """请根据这张扫描件首页图片，提取文档主题作为文件名。
要求：
- 只返回文件名，不要包含扩展名
- 使用中文，10个字以内
- 不要包含标点符号和特殊字符（如 . , / \\ : * ? " < > |）
- 如果无法识别内容，返回"未知文档"
- 只返回文件名本身，不要有任何其他文字"""


def get_topic_name(image: Image.Image, api_key: str, base_url: str) -> str:
    """通过 DeepSeek Vision API 获取文件主题名。"""
    buf = BytesIO()
    image.save(buf, format="PNG")
    img_base64 = base64.b64encode(buf.getvalue()).decode()

    try:
        resp = requests.post(
            f"{base_url}/chat/completions",
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": "deepseek-chat",
                "messages": [{
                    "role": "user",
                    "content": [
                        {"type": "text", "text": PROMPT},
                        {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{img_base64}"}},
                    ],
                }],
                "max_tokens": 50,
                "temperature": 0.1,
            },
            timeout=30,
        )
        resp.raise_for_status()
        data = resp.json()
        name = data["choices"][0]["message"]["content"].strip()
    except Exception as e:
        logger.error(f"DeepSeek API 调用失败: {e}")
        raise

    name = re.sub(r"\.pdf$", "", name, flags=re.IGNORECASE)
    name = re.sub(r'[<>:"/\\|?*]', "", name)
    name = name.strip()

    return name if name else "未知文档"
