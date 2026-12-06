"""图片上传、纸张四角检测、透视校正和纸张尺寸接口。"""

import json
import re
from uuid import uuid4

from fastapi import APIRouter, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel

from app.core.config import BASE_DIR, MAX_UPLOAD_BYTES, MAX_UPLOAD_MB, PAGES_DIR, UPLOAD_DIR
from app.core.units import cm_to_mm
from app.services.warp import detect_paper_points, get_image_size, warp_image

router = APIRouter(prefix="/api", tags=["upload"])

MEDIA_TYPES = {
    ".jpg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
}


class WarpRequest(BaseModel):
    """接收前端确认后的四个角点。"""

    points: list[list[float]]


class PaperSizeRequest(BaseModel):
    """接收用户填写的纸张宽度和长度，单位为 cm。"""

    width_cm: str
    height_cm: str


def detect_image_type(content):
    """根据文件头识别真实格式，不信任用户提供的文件名。"""
    if content.startswith(b"\xff\xd8\xff"):
        return "jpg", "image/jpeg"
    if content.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png", "image/png"
    if len(content) >= 12 and content[:4] == b"RIFF" and content[8:12] == b"WEBP":
        return "webp", "image/webp"
    return None


def get_display_path(path):
    """优先返回项目相对路径，避免向前端暴露不必要的本机路径。"""
    try:
        return path.relative_to(BASE_DIR).as_posix()
    except ValueError:
        return path.name


def get_image_directory(image_id):
    """检查图片 ID，确保只能访问服务器生成的图片目录。"""
    if not re.fullmatch(r"[0-9a-f]{32}", image_id):
        raise HTTPException(status_code=400, detail="图片 ID 格式不正确。")
    image_directory = UPLOAD_DIR / image_id
    if not image_directory.is_dir():
        raise HTTPException(status_code=404, detail="找不到这张图片，请重新上传。")
    return image_directory


def get_original_image(image_id):
    """找到指定图片 ID 对应的原始图片。"""
    image_directory = get_image_directory(image_id)
    for path in image_directory.glob("original.*"):
        if path.suffix.lower() in MEDIA_TYPES:
            return path
    raise HTTPException(status_code=404, detail="原始图片不存在，请重新上传。")


def get_corrected_image(image_id):
    """找到指定图片 ID 对应的校正图片。"""
    get_image_directory(image_id)
    corrected_path = PAGES_DIR / image_id / "corrected.png"
    if not corrected_path.is_file():
        raise HTTPException(status_code=404, detail="校正图片不存在，请先完成四角校正。")
    return corrected_path


@router.post("/upload", status_code=201)
async def upload_image(file: UploadFile = File(...)):
    """校验并保存一张 JPG、JPEG、PNG 或 WEBP 作业图片。"""
    content = await file.read(MAX_UPLOAD_BYTES + 1)
    await file.close()

    if not content:
        raise HTTPException(status_code=400, detail="图片内容为空，请重新选择。")
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=413,
            detail=f"图片不能超过 {MAX_UPLOAD_MB} MB。",
        )

    image_type = detect_image_type(content)
    if image_type is None:
        raise HTTPException(
            status_code=415,
            detail="只支持有效的 JPG、JPEG、PNG、WEBP 图片。",
        )

    extension, content_type = image_type
    image_id = uuid4().hex
    image_directory = UPLOAD_DIR / image_id
    image_directory.mkdir(parents=True, exist_ok=False)

    # 文件名由服务器生成，扩展名来自真实文件头，避免路径注入和伪造类型。
    save_path = image_directory / f"original.{extension}"
    save_path.write_bytes(content)

    return {
        "image_id": image_id,
        "original_image": get_display_path(save_path),
        "source_url": f"/api/upload/{image_id}/source",
        "content_type": content_type,
        "size_bytes": len(content),
        "message": "图片上传成功",
    }


@router.get("/upload/{image_id}/source")
def read_original_image(image_id):
    """把原始图片提供给前端选框，不暴露本机绝对路径。"""
    image_path = get_original_image(image_id)
    return FileResponse(image_path, media_type=MEDIA_TYPES[image_path.suffix.lower()])


@router.get("/upload/{image_id}/corrected")
def read_corrected_image(image_id):
    """返回已经完成透视校正的 PNG 图片。"""
    return FileResponse(get_corrected_image(image_id), media_type="image/png")


@router.get("/upload/{image_id}/corners")
def get_paper_corners(image_id):
    """自动检测纸张四角，供前端生成可拖动选框。"""
    try:
        points, detected, width, height = detect_paper_points(get_original_image(image_id))
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    return {
        "points": points,
        "detected": detected,
        "image_width": width,
        "image_height": height,
    }


@router.post("/upload/{image_id}/warp")
def create_corrected_image(image_id, request: WarpRequest):
    """按前端确认的四角坐标生成并保存校正图片。"""
    output_path = PAGES_DIR / image_id / "corrected.png"
    try:
        width, height = warp_image(get_original_image(image_id), output_path, request.points)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    return {
        "corrected_image": get_display_path(output_path),
        "corrected_url": f"/api/upload/{image_id}/corrected",
        "image_width_px": width,
        "image_height_px": height,
        "message": "透视校正完成",
    }


@router.post("/upload/{image_id}/paper-size")
def save_paper_size(image_id, request: PaperSizeRequest):
    """把纸张 cm 尺寸转换为 mm，并与校正图像素尺寸一起保存。"""
    corrected_path = get_corrected_image(image_id)
    try:
        width_mm = cm_to_mm(request.width_cm)
        height_mm = cm_to_mm(request.height_cm)
        image_width, image_height = get_image_size(corrected_path)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error

    paper_data = {
        "image_id": image_id,
        "paper_width_mm": width_mm,
        "paper_height_mm": height_mm,
        "image_width_px": image_width,
        "image_height_px": image_height,
        "corrected_image": get_display_path(corrected_path),
    }
    metadata_path = corrected_path.parent / "paper_size.json"
    metadata_path.write_text(json.dumps(paper_data, ensure_ascii=False, indent=2), encoding="utf-8")
    return paper_data
