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


def rotate_pdf(pdf_path: str, output_path: str):
    """旋转整个 PDF 文件的所有页面。"""
    images = convert_from_path(pdf_path, dpi=200)
    if not images:
        raise RuntimeError(f"无法从 PDF 提取页面: {pdf_path}")

    # 用首页检测旋转角度
    angle = 0
    first_image = images[0]
    best_score = -1

    for a in [0, 90, 180, 270]:
        rotated = first_image.rotate(a, expand=True)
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
            angle = a

    logger.info(f"PDF 旋转校正: {angle}° (score={best_score})")

    if angle == 0:
        return  # 不需要旋转

    # 旋转全部页面
    rotated_images = [img.rotate(angle, expand=True) for img in images]
    first = rotated_images[0].convert("RGB")
    rest = [img.convert("RGB") for img in rotated_images[1:]]
    first.save(output_path, "PDF", save_all=True, append_images=rest)
