import logging
from PIL import Image
from pdf2image import convert_from_path
import pytesseract

logger = logging.getLogger(__name__)


def extract_first_page(pdf_path: str) -> Image.Image:
    """从 PDF 提取首页为 PIL Image。"""
    images = convert_from_path(pdf_path, first_page=1, last_page=1, dpi=200)
    if not images:
        raise RuntimeError(f"无法从 PDF 提取页面: {pdf_path}")
    return images[0]


def auto_rotate(image: Image.Image) -> Image.Image:
    """自动检测文字方向并旋转校正。

    对 0/90/180/270 四个角度分别 OCR，选择识别字数最多的角度。
    """
    best_angle = 0
    best_score = -1

    for angle in [0, 90, 180, 270]:
        rotated = image.rotate(angle, expand=True)
        try:
            data = pytesseract.image_to_data(
                rotated, output_type=pytesseract.Output.DICT, lang="chi_sim+eng"
            )
        except Exception:
            data = pytesseract.image_to_data(
                rotated, output_type=pytesseract.Output.DICT, lang="eng"
            )

        score = 0
        for i, conf in enumerate(data["conf"]):
            if conf != "-1" and int(conf) > 30:
                text = data["text"][i].strip()
                if text:
                    score += len(text)

        if score > best_score:
            best_score = score
            best_angle = angle

    logger.info(f"旋转校正: {best_angle}° (score={best_score})")
    return image.rotate(best_angle, expand=True)
