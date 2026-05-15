"""PDF 处理：首页提取、旋转校正"""
import logging
from PIL import Image
from pdf2image import convert_from_path

from . import config
from .baidu_ocr import recognize, get_correction_angle

logger = logging.getLogger(__name__)


def extract_first_page(pdf_path: str) -> Image.Image:
    """从 PDF 提取首页为 PIL Image。"""
    images = convert_from_path(pdf_path, first_page=1, last_page=1, dpi=200)
    if not images:
        raise RuntimeError(f"无法从 PDF 提取页面: {pdf_path}")
    return images[0]


def _get_rotation_angle(image: Image.Image) -> int:
    """通过百度 OCR 检测首页旋转角度。返回 PIL rotate 所需度数。"""
    result = recognize(image, config.BAIDU_OCR_API_KEY, config.BAIDU_OCR_SECRET_KEY)
    angle = get_correction_angle(result["direction"])
    logger.info(f"百度 OCR 检测: direction={result['direction']} → 旋转校正 {angle}°")
    return angle


def auto_rotate(image: Image.Image) -> Image.Image:
    """检测文字方向并旋转校正单张图片。"""
    angle = _get_rotation_angle(image)
    if angle == 0:
        return image
    return image.rotate(angle, expand=True)


def rotate_pdf(pdf_path: str):
    """旋转整个 PDF 文件的所有页面（首页判断角度，全页应用）。"""
    images = convert_from_path(pdf_path, dpi=200)
    if not images:
        raise RuntimeError(f"无法从 PDF 提取页面: {pdf_path}")

    angle = _get_rotation_angle(images[0])
    if angle == 0:
        return  # 不需要旋转

    # 全页统一旋转
    rotated_images = [img.rotate(angle, expand=True) for img in images]
    first = rotated_images[0].convert("RGB")
    rest = [img.convert("RGB") for img in rotated_images[1:]]
    first.save(pdf_path, "PDF", save_all=True, append_images=rest)
    logger.info(f"PDF 旋转完成: {angle}°，共 {len(images)} 页")
