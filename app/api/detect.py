"""OCR、题目识别、写字区划分和看图题裁剪接口。"""

import json
from datetime import datetime

import cv2
from fastapi import APIRouter, HTTPException

from app.api.upload import get_corrected_image, get_display_path, get_original_image
from app.core.config import CROPS_DIR, OCR_MODE, OCR_RESULT_DIR
from app.services import ocr_api, ocr_mock
from app.services.segment import build_items

router = APIRouter(prefix="/api", tags=["detect"])


def run_ocr(image_path):
    """按配置调用云端或模拟 OCR，并返回统一文字行。"""
    if OCR_MODE == "mock":
        return ocr_mock.recognize(image_path), "mock"
    if OCR_MODE == "api":
        return ocr_api.recognize(image_path), "api"
    raise RuntimeError("本地 OCR 适配器尚未接入，请把 OCR 模式改为 api 或 mock。")


def crop_picture_items(items, image, image_id):
    """把看图题的题目区域裁剪保存，不分析图片内容。"""
    output_directory = CROPS_DIR / image_id
    for item in items:
        if not item["has_picture"]:
            continue
        box = item["question_box"]
        left = max(0, int(round(box["x"])))
        top = max(0, int(round(box["y"])))
        right = min(image.shape[1], int(round(box["x"] + box["width"])))
        bottom = min(image.shape[0], int(round(box["y"] + box["height"])))
        if right - left < 10 or bottom - top < 10:
            continue

        output_directory.mkdir(parents=True, exist_ok=True)
        output_path = output_directory / f"q{item['id']}.png"
        cv2.imwrite(str(output_path), image[top:bottom, left:right])
        item["crop_path"] = get_display_path(output_path)


@router.post("/analyze/{image_id}")
def analyze_image(image_id):
    """对校正图片执行 OCR、题目识别和写字区划分。"""
    corrected_path = get_corrected_image(image_id)
    image = cv2.imread(str(corrected_path))
    if image is None:
        raise HTTPException(status_code=400, detail="校正图片无法读取。")
    image_height, image_width = image.shape[:2]

    try:
        lines, used_mode = run_ocr(corrected_path)
    except (RuntimeError, ValueError) as error:
        raise HTTPException(status_code=502, detail=str(error)) from error

    # 保留原始 OCR 行，方便以后核对识别效果。
    OCR_RESULT_DIR.mkdir(parents=True, exist_ok=True)
    ocr_record = {
        "image_id": image_id,
        "mode": used_mode,
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "lines": lines,
    }
    (OCR_RESULT_DIR / f"{image_id}.json").write_text(
        json.dumps(ocr_record, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    items = build_items(lines, image, image_width, image_height)
    if not items:
        raise HTTPException(
            status_code=422,
            detail="没有识别到题目，请检查图片清晰度，或用人工方式添加题目框。",
        )
    crop_picture_items(items, image, image_id)

    return {
        "image_id": image_id,
        "ocr_mode": used_mode,
        "ocr_line_count": len(lines),
        "image_width_px": image_width,
        "image_height_px": image_height,
        "corrected_url": f"/api/upload/{image_id}/corrected",
        "original_image": get_display_path(get_original_image(image_id)),
        "corrected_image": get_display_path(corrected_path),
        "items": items,
    }