"""PDF 处理：首页提取、旋转校正"""
import logging
import numpy as np
import cv2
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


def _opencv_deskew_angle(image: Image.Image) -> float:
    """用 OpenCV Canny + 霍夫变换检测文本行倾斜角度。

    Returns:
        旋转角度（正数为顺时针），不需要旋转时返回 0
    """
    cv_img = cv2.cvtColor(np.array(image), cv2.COLOR_RGB2BGR)
    gray = cv2.cvtColor(cv_img, cv2.COLOR_BGR2GRAY)
    edges = cv2.Canny(gray, 50, 150, apertureSize=3)
    lines = cv2.HoughLinesP(edges, 1, np.pi / 180, 100,
                            minLineLength=100, maxLineGap=10)

    if lines is None:
        return 0

    angles = []
    for line in lines:
        x1, y1, x2, y2 = line[0]
        angle = np.degrees(np.arctan2(y2 - y1, x2 - x1))
        angles.append(angle)

    # 取中位数角度，排除接近水平的线
    main_angle = np.median([a for a in angles if abs(a) > 1])

    if abs(main_angle) <= 1:
        return 0

    # 取反：霍夫检测的线条角度 → 旋转校正角度
    return -main_angle


def _baidu_rotation_angle(image: Image.Image) -> int:
    """通过百度 OCR 检测 90°/180°/270° 翻转角度。"""
    result = recognize(image, config.BAIDU_OCR_API_KEY, config.BAIDU_OCR_SECRET_KEY)
    angle = get_correction_angle(result["direction"])
    logger.info(f"百度 OCR 方向: direction={result['direction']} → {angle}°")
    return angle


def auto_rotate(image: Image.Image) -> Image.Image:
    """自动旋转单张图片：OpenCV 纠斜 + 百度 OCR 翻转。"""
    # 1. OpenCV 局部纠斜
    deskew_angle = _opencv_deskew_angle(image)
    if abs(deskew_angle) > 1:
        logger.info(f"OpenCV 纠斜: {deskew_angle:.1f}°")
        image = image.rotate(deskew_angle, expand=True, fillcolor=(255, 255, 255))

    # 2. 百度 OCR 检测 90° 翻转
    baidu_angle = _baidu_rotation_angle(image)
    if baidu_angle != 0:
        logger.info(f"百度 OCR 翻转: {baidu_angle}°")
        image = image.rotate(baidu_angle, expand=True)

    return image


def rotate_pdf(pdf_path: str):
    """旋转整个 PDF 文件（首页判断角度，全页应用）。"""
    images = convert_from_path(pdf_path, dpi=200)
    if not images:
        raise RuntimeError(f"无法从 PDF 提取页面: {pdf_path}")

    first = images[0]

    # OpenCV 纠斜
    deskew_angle = _opencv_deskew_angle(first)
    # 百度 OCR 翻转
    baidu_angle = _baidu_rotation_angle(first)

    total_angle = deskew_angle + baidu_angle
    if abs(total_angle) < 0.5:
        return

    logger.info(f"PDF 旋转: deskew={deskew_angle:.1f}° + baidu={baidu_angle}° = {total_angle:.1f}°")
    rotated = [img.rotate(total_angle, expand=True, fillcolor=(255, 255, 255)) for img in images]
    first_rotated = rotated[0].convert("RGB")
    rest = [img.convert("RGB") for img in rotated[1:]]
    first_rotated.save(pdf_path, "PDF", save_all=True, append_images=rest)
