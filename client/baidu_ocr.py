"""百度云 OCR：文字识别 + 方向检测"""
import base64
import logging
from io import BytesIO
from PIL import Image
import requests

logger = logging.getLogger(__name__)

TOKEN_URL = "https://aip.baidubce.com/oauth/2.0/token"
OCR_URL = "https://aip.baidubce.com/rest/2.0/ocr/v1/accurate_basic"

# Baidu direction → PIL rotate angle (CCW degrees)
DIRECTION_TO_ANGLE = {0: 0, 1: 270, 2: 180, 3: 90}

_token_cache: dict[str, str] = {}


def _get_access_token(api_key: str, secret_key: str) -> str:
    cache_key = f"{api_key}:{secret_key}"
    if cache_key in _token_cache:
        return _token_cache[cache_key]

    resp = requests.post(
        TOKEN_URL,
        params={
            "grant_type": "client_credentials",
            "client_id": api_key,
            "client_secret": secret_key,
        },
        timeout=10,
    )
    resp.raise_for_status()
    data = resp.json()
    token = data["access_token"]
    _token_cache[cache_key] = token
    return token


def _image_to_base64(image: Image.Image) -> str:
    buf = BytesIO()
    image.save(buf, format="JPEG", quality=85)
    return base64.b64encode(buf.getvalue()).decode()


def recognize(image: Image.Image, api_key: str, secret_key: str) -> dict:
    """调用百度 OCR 高精度文字识别。

    Returns:
        {"direction": int,     # 0=正, 1=逆90°, 2=逆180°, 3=逆270°
         "words": list[str]}   # 过滤后的高置信度文字行
    """
    token = _get_access_token(api_key, secret_key)
    img_b64 = _image_to_base64(image)

    resp = requests.post(
        f"{OCR_URL}?access_token={token}",
        data={
            "image": img_b64,
            "language_type": "CHN_ENG",
            "detect_direction": "true",
            "probability": "true",
        },
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        timeout=30,
    )
    resp.raise_for_status()
    data = resp.json()

    if "error_code" in data:
        raise RuntimeError(f"百度 OCR 错误: {data.get('error_msg', data)}")

    direction = data.get("direction", 0)
    words = _extract_high_confidence(data.get("words_result", []))

    return {"direction": direction, "words": words}


def _extract_high_confidence(words_result: list) -> list[str]:
    """提取高置信度文字行，过滤低质量结果。"""
    if not words_result:
        return []

    text_lines = []
    for item in words_result:
        text = item.get("words", "")
        prob = item.get("probability", {}).get("average", 0.5)
        text_lines.append((text, prob))

    # 按置信度降序排列
    text_lines.sort(key=lambda x: x[1], reverse=True)

    # 只取置信度最高的前 70% 行
    keep_count = max(1, int(len(text_lines) * 0.7))
    return [text for text, _ in text_lines[:keep_count]]


def get_correction_angle(direction: int) -> int:
    """将百度方向码转为 PIL 旋转校正角度。"""
    return DIRECTION_TO_ANGLE.get(direction, 0)
