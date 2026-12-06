"""第一轮识别结果保存接口：写入 assignment 和 item 两张表。"""

import json

import cv2
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.api.upload import get_corrected_image, get_display_path, get_original_image
from app.core.db import get_assignment, save_assignment

router = APIRouter(prefix="/api", tags=["save"])

MAX_ITEMS = 200


class ItemBox(BaseModel):
    """题目框或写字框的坐标，单位是校正图像素。"""

    x: float
    y: float
    width: float
    height: float


class AnswerBox(ItemBox):
    """写字区框，必须属于某一道题。"""

    id: str


class ItemPayload(BaseModel):
    """前端最终确认的一道题。"""

    id: int | None = None
    question_text: str = ""
    question_box: ItemBox
    answer_boxes: list[AnswerBox] = []
    has_picture: bool = False
    crop_path: str = ""


class SaveRequest(BaseModel):
    """一次保存请求包含全部题目。"""

    items: list[ItemPayload]


def normalize_box(box, image_width, image_height):
    """把坐标限制在图片范围内，避免写入无效框。"""
    x = max(0.0, min(float(box.x), image_width))
    y = max(0.0, min(float(box.y), image_height))
    width = max(1.0, min(float(box.width), image_width - x))
    height = max(1.0, min(float(box.height), image_height - y))
    return {
        "x": round(x, 2),
        "y": round(y, 2),
        "width": round(width, 2),
        "height": round(height, 2),
    }


@router.post("/save/{image_id}")
def save_items(image_id, request: SaveRequest):
    """保存用户最终调整后的题目框、写字区和看图题裁剪路径。"""
    if not request.items:
        raise HTTPException(status_code=400, detail="没有可保存的题目。")
    if len(request.items) > MAX_ITEMS:
        raise HTTPException(status_code=400, detail="题目数量过多，请分批保存。")

    corrected_path = get_corrected_image(image_id)
    image = cv2.imread(str(corrected_path))
    if image is None:
        raise HTTPException(status_code=400, detail="校正图片无法读取。")
    image_height, image_width = image.shape[:2]

    # 纸张尺寸必须先保存，否则无法做像素到毫米的换算。
    metadata_path = corrected_path.parent / "paper_size.json"
    if not metadata_path.is_file():
        raise HTTPException(status_code=409, detail="请先填写并保存纸张实际尺寸。")
    paper_data = json.loads(metadata_path.read_text(encoding="utf-8"))

    normalized_items = []
    for index, item in enumerate(request.items, start=1):
        answer_boxes = []
        for answer_index, answer in enumerate(item.answer_boxes, start=1):
            answer_boxes.append(
                {
                    "id": f"answer_{answer_index}",
                    **normalize_box(answer, image_width, image_height),
                }
            )
        normalized_items.append(
            {
                "id": index,
                "question_text": item.question_text.strip(),
                "question_box": normalize_box(item.question_box, image_width, image_height),
                "answer_boxes": answer_boxes,
                # 看图题标记以最终保存的关键词判断结果为准。
                "has_picture": bool(item.has_picture),
                "crop_path": item.crop_path if item.has_picture else "",
            }
        )

    assignment_id = save_assignment(
        {
            "original_image": get_display_path(get_original_image(image_id)),
            "corrected_image": get_display_path(corrected_path),
            "paper_width_mm": paper_data["paper_width_mm"],
            "paper_height_mm": paper_data["paper_height_mm"],
            "image_width_px": image_width,
            "image_height_px": image_height,
        },
        normalized_items,
    )

    return {
        "assignment_id": assignment_id,
        "item_count": len(normalized_items),
        "message": "第一轮识别结果已保存到数据库。",
    }


@router.get("/assignment/{assignment_id}")
def read_assignment(assignment_id):
    """读取已保存的作业，用于保存后核对数据。"""
    data = get_assignment(assignment_id)
    if data is None:
        raise HTTPException(status_code=404, detail="找不到这次作业记录。")
    return data