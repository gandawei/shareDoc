"""DeepSeek 文本总结：将 OCR 识别结果总结为文件名"""
import logging
import re
import requests

logger = logging.getLogger(__name__)

PROMPT = """请根据以下扫描件首页的 OCR 识别文字，提取文档主题作为文件名。
要求：
- 只返回文件名，不要包含扩展名
- 使用中文，10个字以内
- 不要包含标点符号和特殊字符（如 . , / \\ : * ? " < > |）
- 如果无法判断内容，返回"未知文档"
- 只返回文件名本身，不要有任何其他文字

OCR 识别内容：
"""


def summarize_to_filename(ocr_text: str, api_key: str, base_url: str) -> str:
    """将 OCR 文字通过 DeepSeek 总结为文件名。"""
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
                    "content": PROMPT + ocr_text,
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
