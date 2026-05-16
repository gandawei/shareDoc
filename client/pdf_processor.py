"""PDF 处理：首页提取、旋转校正"""
import logging
import fitz  # PyMuPDF
import numpy as np
import cv2
from PIL import Image

from . import config
from .baidu_ocr import recognize, get_correction_angle

logger = logging.getLogger(__name__)


def _render_page(page: fitz.Page, dpi: int = 200) -> Image.Image:
    """将 fitz 页面渲染为 PIL Image。"""
    pix = page.get_pixmap(dpi=dpi)
    return Image.frombytes("RGB", [pix.width, pix.height], pix.samples)


def _render_all_pages(pdf_path: str, dpi: int = 200) -> list[Image.Image]:
    """渲染 PDF 全部页面为 PIL Image 列表。"""
    doc = fitz.open(pdf_path)
    try:
        return [_render_page(doc[i], dpi) for i in range(len(doc))]
    finally:
        doc.close()


def extract_first_page(pdf_path: str) -> Image.Image:
    """从 PDF 提取首页为 PIL Image。"""
    doc = fitz.open(pdf_path)
    try:
        if len(doc) == 0:
            raise RuntimeError(f"无法从 PDF 提取页面: {pdf_path}")
        return _render_page(doc[0])
    finally:
        doc.close()


def _opencv_deskew_angle(image: Image.Image) -> float:
    """用 OpenCV Canny + 霍夫变换检测文本行倾斜角度。

    只从近水平线段（文字基线）推算歪斜角，排除竖直线段（字符笔画、表格竖线），
    90°/180°/270° 翻转由百度 OCR 负责。

    Returns:
        校正旋转角度（PIL.rotate 参数，正=逆时针），不需要旋转时返回 0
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

    # 只取近水平线段（与水平方向夹角 ≤ 30° 或 ≥ 150°，即 |angle| ≤ 30° 或 ≈ ±180°）
    # 排除竖直线段（字符笔画、表格竖线等），它们只会干扰中位数计算
    horizontal = []
    for a in angles:
        a_mod = a % 180  # 归一化到 [0, 180)
        if a_mod <= 30 or a_mod >= 150:
            horizontal.append(a)

    if not horizontal:
        return 0

    main_angle = np.median(horizontal)
    if abs(main_angle) <= 0.5:
        return 0

    logger.info(f"OpenCV 检测到 {len(horizontal)} 条水平线, 倾斜={main_angle:.1f}°")
    return -main_angle


def _baidu_rotation_angle(image: Image.Image) -> int:
    """通过百度 OCR 检测 90°/180°/270° 翻转角度。"""
    result = recognize(image, config.BAIDU_OCR_API_KEY, config.BAIDU_OCR_SECRET_KEY)
    angle = get_correction_angle(result["direction"])
    logger.info(f"百度 OCR 方向: direction={result['direction']} → {angle}°")
    return angle


def auto_rotate(image: Image.Image) -> Image.Image:
    """自动旋转单张图片：OpenCV 纠斜 + 百度 OCR 翻转。"""
    deskew_angle = _opencv_deskew_angle(image)
    if abs(deskew_angle) > 1:
        logger.info(f"OpenCV 纠斜: {deskew_angle:.1f}°")
        image = image.rotate(deskew_angle, expand=True, fillcolor=(255, 255, 255))

    baidu_angle = _baidu_rotation_angle(image)
    if baidu_angle != 0:
        logger.info(f"百度 OCR 翻转: {baidu_angle}°")
        image = image.rotate(baidu_angle, expand=True)

    return image


def rotate_pdf(pdf_path: str):
    """旋转整个 PDF 文件（首页判断角度，全页应用）。"""
    images = _render_all_pages(pdf_path)
    if not images:
        raise RuntimeError(f"无法从 PDF 提取页面: {pdf_path}")

    first = images[0]
    deskew_angle = _opencv_deskew_angle(first)
    baidu_angle = _baidu_rotation_angle(first)

    total_angle = deskew_angle + baidu_angle
    if abs(total_angle) < 0.5:
        logger.info(f"无需旋转: deskew={deskew_angle:.1f}°, baidu={baidu_angle}°")
        return

    logger.info(f"PDF 旋转: deskew={deskew_angle:.1f}° + baidu={baidu_angle}° = {total_angle:.1f}°")
    rotated = [img.rotate(total_angle, expand=True, fillcolor=(255, 255, 255))
               for img in images]
    first_rotated = rotated[0].convert("RGB")
    rest = [img.convert("RGB") for img in rotated[1:]]
    first_rotated.save(pdf_path, "PDF", save_all=True, append_images=rest)
