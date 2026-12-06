"""云端 OCR 适配器：调用文档解析接口并按统一格式整理结果。"""

import base64

import cv2
import requests

from app.core.config import (
    OCR_API_KEY,
    OCR_API_TIMEOUT,
    OCR_API_URL,
    OCR_MAX_SIDE,
    OCR_SEND_JPEG_QUALITY,
)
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


def prepare_send_image(image_path):
    """按配置缩放并压缩待发送图片，返回 (字节, 发送图宽, 发送图高)。

    校正图是 PNG，体积可能比原照片大好几倍；先限制长边再转 JPEG，
    可以把上传体积降到原来的十分之一左右，300 DPI 的字迹细节基本不受影响。
    返回值里的宽高用于把云端坐标换算回原始尺寸。
    """
    image = cv2.imread(str(image_path))
    if image is None:
        raise ValueError("无法读取校正图片，请重新完成校正。")
    if image.ndim == 3 and image.shape[2] == 4:
        image = cv2.cvtColor(image, cv2.COLOR_BGRA2BGR)

    height, width = image.shape[:2]
    long_side = max(width, height)
    if OCR_MAX_SIDE and long_side > OCR_MAX_SIDE:
        scale = OCR_MAX_SIDE / long_side
        image = cv2.resize(
            image,
            (max(1, round(width * scale)), max(1, round(height * scale))),
            interpolation=cv2.INTER_AREA,
        )

    send_height, send_width = image.shape[:2]

    if OCR_SEND_JPEG_QUALITY:
        success, buffer = cv2.imencode(
            ".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, OCR_SEND_JPEG_QUALITY]
        )
    else:
        success, buffer = cv2.imencode(".png", image, [cv2.IMWRITE_PNG_COMPRESSION, 3])
    if not success:
        raise ValueError("发送前压缩图片失败，请重试。")
    return buffer.tobytes(), send_width, send_height


def call_api(image_path):
    """向云端 OCR 发送 base64 图片，返回 (原始 JSON, 发送图宽, 发送图高)。"""
    if not OCR_API_KEY:
        raise RuntimeError(
            "还没有配置云端 OCR 密钥。请在 .env 中填写 "
            "HOMEWORK_WRITER_OCR_API_KEY，然后重新启动网站。"
        )

    image_bytes, send_width, send_height = prepare_send_image(image_path)
    file_data = base64.b64encode(image_bytes).decode("ascii")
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
        return response.json(), send_width, send_height
    except ValueError as error:
        raise RuntimeError("云端 OCR 返回的不是 JSON，请检查接口地址。") from error


def recognize(image_path):
    """识别整张校正图片，返回统一的文字行列表。"""
    image_width, image_height = get_image_size(image_path)
    payload, send_width, send_height = call_api(image_path)
    return normalize_payload(
        payload,
        image_width,
        image_height,
        source_width=send_width,
        source_height=send_height,
    )