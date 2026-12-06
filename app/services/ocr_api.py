"""云端 OCR 适配器：调用文档解析接口并按统一格式整理结果。"""

import base64

import cv2
import requests

from app.core.config import OCR_API_KEY, OCR_API_TIMEOUT, OCR_API_URL
from app.services.ocr_base import normalize_payload

# 图片输入固定为 1；本阶段只处理单页作业图片。
IMAGE_FILE_TYPE = 1


def get_image_size(image_path):
    """读取待识别图片的像素尺寸，用于无坐标时的兜底排布。"""
    image = cv2.imread(str(image_path))
    if image is None:
        raise ValueError("无法读取校正图片，请重新完成校正。")
    height, width = image.shape[:2]
    return width, height


def call_api(image_path):
    """向云端 OCR 发送 base64 图片，返回原始 JSON。"""
    if not OCR_API_KEY:
        raise RuntimeError(
            "还没有配置云端 OCR 密钥。请在 .env 中填写 "
            "HOMEWORK_WRITER_OCR_API_KEY，然后重新启动网站。"
        )

    file_data = base64.b64encode(image_path.read_bytes()).decode("ascii")
    payload = {
        "file": file_data,
        "fileType": IMAGE_FILE_TYPE,
        "useDocOrientationClassify": False,
        "useDocUnwarping": False,
        "useTextlineOrientation": False,
        "useChartRecognition": False,
    }
    headers = {
        "Authorization": f"token {OCR_API_KEY}",
        "Content-Type": "application/json",
    }

    try:
        response = requests.post(
            OCR_API_URL,
            json=payload,
            headers=headers,
            timeout=OCR_API_TIMEOUT,
        )
    except requests.Timeout as error:
        raise RuntimeError("云端 OCR 超时，请检查网络后重试。") from error
    except requests.RequestException as error:
        raise RuntimeError(f"无法连接云端 OCR：{error}") from error

    if response.status_code == 401:
        raise RuntimeError("云端 OCR 密钥无效，请检查 .env 中的 API Key。")
    if response.status_code != 200:
        raise RuntimeError(
            f"云端 OCR 返回错误（HTTP {response.status_code}），请稍后重试。"
        )

    try:
        return response.json()
    except ValueError as error:
        raise RuntimeError("云端 OCR 返回的不是 JSON，请检查接口地址。") from error


def recognize(image_path):
    """识别整张校正图片，返回统一的文字行列表。"""
    image_width, image_height = get_image_size(image_path)
    payload = call_api(image_path)
    return normalize_payload(payload, image_width, image_height)