"""从 .env 读取本机配置；AI 配置目前不读取、不使用。"""

import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parents[2]
load_dotenv(BASE_DIR / ".env")

WEB_DIR = BASE_DIR / "web"
HOST = os.getenv("HOMEWORK_WRITER_HOST", "0.0.0.0")
PORT = int(os.getenv("HOMEWORK_WRITER_PORT", "8000"))


def get_configured_path(name, default):
    """把相对配置路径转换为以项目根目录为基准的绝对路径。"""
    path = Path(os.getenv(name, default))
    return path if path.is_absolute() else BASE_DIR / path


DATA_DIR = get_configured_path("HOMEWORK_WRITER_DATA_DIR", "data")
DATABASE_PATH = DATA_DIR / "round1.db"
UPLOAD_DIR = DATA_DIR / "uploads"
PAGES_DIR = DATA_DIR / "pages"
CROPS_DIR = DATA_DIR / "crops"
OCR_RESULT_DIR = DATA_DIR / "ocr"

MAX_UPLOAD_MB = int(os.getenv("HOMEWORK_WRITER_UPLOAD_MAX_MB", "10"))
if MAX_UPLOAD_MB <= 0:
    raise ValueError("HOMEWORK_WRITER_UPLOAD_MAX_MB 必须是大于 0 的整数。")
MAX_UPLOAD_BYTES = MAX_UPLOAD_MB * 1024 * 1024

# OCR 配置：默认使用云端接口，本地适配器保留但未接入。
OCR_MODE = os.getenv("HOMEWORK_WRITER_OCR_MODE", "api").lower()
if OCR_MODE not in {"mock", "local", "api"}:
    raise ValueError("HOMEWORK_WRITER_OCR_MODE 只能是 mock、local 或 api。")
OCR_LOCAL_ENGINE = os.getenv("HOMEWORK_WRITER_OCR_LOCAL_ENGINE", "paddleocr")
OCR_LOCAL_MODEL_PATH = os.getenv("HOMEWORK_WRITER_OCR_LOCAL_MODEL_PATH", "")
OCR_API_URL = os.getenv(
    "HOMEWORK_WRITER_OCR_API_URL",
    "https://tcd3fb3f57m7o8if.aistudio-app.com/layout-parsing",
)
OCR_API_KEY = os.getenv("HOMEWORK_WRITER_OCR_API_KEY", "")
OCR_API_TIMEOUT = int(os.getenv("HOMEWORK_WRITER_OCR_API_TIMEOUT", "60"))
if OCR_API_TIMEOUT <= 0:
    raise ValueError("HOMEWORK_WRITER_OCR_API_TIMEOUT 必须是大于 0 的整数。")

# 发送给云端 OCR 前对图片做体积控制：校正图是 PNG，直接发可能比原照片大好几倍。
# MAX_SIDE 为 0 表示不缩放；JPEG 质量写 0 表示继续发送 PNG。
OCR_MAX_SIDE = int(os.getenv("HOMEWORK_WRITER_OCR_MAX_SIDE", "3500"))
if OCR_MAX_SIDE < 0:
    raise ValueError("HOMEWORK_WRITER_OCR_MAX_SIDE 不能是负数，0 表示不缩放。")
OCR_SEND_JPEG_QUALITY = int(os.getenv("HOMEWORK_WRITER_OCR_SEND_JPEG_QUALITY", "88"))
if not 0 <= OCR_SEND_JPEG_QUALITY <= 95:
    raise ValueError("HOMEWORK_WRITER_OCR_SEND_JPEG_QUALITY 只能是 0 到 95，0 表示发送 PNG。")

# 发送前的图像预处理：压平光照 + 抹掉纸张背面透过来的字。
# 0 关闭；LOW/HIGH 是归一化亮度的色阶范围（纸面=1.0，印刷字约 0.15-0.35，透字约 0.6-0.85）。
OCR_PREPROCESS = os.getenv("HOMEWORK_WRITER_OCR_PREPROCESS", "1").strip().lower() not in {
    "0", "false", "no", "off", "",
}
OCR_PREPROCESS_LOW = float(os.getenv("HOMEWORK_WRITER_OCR_PREPROCESS_LOW", "0.40"))
OCR_PREPROCESS_HIGH = float(os.getenv("HOMEWORK_WRITER_OCR_PREPROCESS_HIGH", "0.68"))
if not 0 <= OCR_PREPROCESS_LOW < OCR_PREPROCESS_HIGH <= 1.2:
    raise ValueError("HOMEWORK_WRITER_OCR_PREPROCESS_LOW 必须小于 HIGH，且都在 0 到 1.2 之间。")

# 低于这个置信度的文字行视为噪声丢弃（括号、下划线等结构符号除外）；0 表示不过滤。
OCR_MIN_CONFIDENCE = float(os.getenv("HOMEWORK_WRITER_OCR_MIN_CONFIDENCE", "0.5"))
if not 0 <= OCR_MIN_CONFIDENCE < 1:
    raise ValueError("HOMEWORK_WRITER_OCR_MIN_CONFIDENCE 必须在 0（含）到 1（不含）之间。")

# 单张题目裁剪图最多占纸张高度的比例，避免生成过大的写字框。
MAX_ANSWER_BOX_RATIO = float(os.getenv("HOMEWORK_WRITER_MAX_ANSWER_BOX_RATIO", "0.45"))

PICTURE_KEYWORDS = [
    keyword.strip()
    for keyword in os.getenv("HOMEWORK_WRITER_PICTURE_KEYWORDS", "如图,下图,图中").split(",")
    if keyword.strip()
]


def ensure_data_directories():
    """确保上传、校正和裁剪图片的运行时目录存在。"""
    for directory in (UPLOAD_DIR, PAGES_DIR, CROPS_DIR, OCR_RESULT_DIR):
        directory.mkdir(parents=True, exist_ok=True)
