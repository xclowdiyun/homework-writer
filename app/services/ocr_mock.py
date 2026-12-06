"""模拟 OCR 适配器：没有密钥时用固定题目跑通整个流程。"""

import cv2

from app.services.ocr_base import clean_text

# 以 1000 × 1414 的 A4 页面为模板，按实际图片尺寸等比缩放。
TEMPLATE = [
    ("1. 下列哪个选项正确？（  ）", 90, 120, 640, 40, 0.98),
    ("A. 第一个选项", 110, 170, 320, 34, 0.97),
    ("B. 第二个选项", 110, 212, 320, 34, 0.97),
    ("C. 第三个选项", 110, 254, 320, 34, 0.96),
    ("D. 第四个选项", 110, 296, 320, 34, 0.96),
    ("2. 请根据下图回答问题，中国的首都是 ________ 。", 90, 380, 760, 40, 0.95),
    ("3. 请计算下列方程的结果。", 90, 520, 560, 40, 0.94),
]
TEMPLATE_WIDTH = 1000
TEMPLATE_HEIGHT = 1414


def recognize(image_path):
    """按图片尺寸缩放模板坐标，返回模拟 OCR 行。"""
    image = cv2.imread(str(image_path))
    if image is None:
        raise ValueError("无法读取校正图片，请重新完成校正。")
    height, width = image.shape[:2]
    scale_x = width / TEMPLATE_WIDTH
    scale_y = height / TEMPLATE_HEIGHT

    lines = []
    for text, x, y, box_width, box_height, confidence in TEMPLATE:
        lines.append(
            {
                "text": clean_text(text),
                "box": [
                    round(x * scale_x, 2),
                    round(y * scale_y, 2),
                    round((x + box_width) * scale_x, 2),
                    round((y + box_height) * scale_y, 2),
                ],
                "confidence": confidence,
                "source": "mock",
            }
        )
    return lines