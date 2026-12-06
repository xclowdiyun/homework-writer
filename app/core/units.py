"""纸张尺寸和坐标换算工具。"""

from decimal import Decimal, InvalidOperation


def cm_to_mm(value):
    """把最多两位小数的正数 cm 转换为 mm。"""
    try:
        centimeters = Decimal(str(value))
    except InvalidOperation as error:
        raise ValueError("纸张尺寸必须是数字。") from error

    if not centimeters.is_finite() or centimeters <= 0:
        raise ValueError("纸张尺寸必须大于 0。")
    if centimeters.as_tuple().exponent < -2:
        raise ValueError("纸张尺寸最多保留两位小数。")
    return float(centimeters * Decimal("10"))


def pixel_to_mm(pixels, paper_mm, image_pixels):
    """按纸张实际尺寸，把校正图上的像素长度换算为毫米。"""
    if image_pixels <= 0:
        raise ValueError("图片像素尺寸必须大于 0。")
    return pixels * paper_mm / image_pixels
