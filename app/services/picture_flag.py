"""看图题判断：按配置关键词匹配题目文字。"""

from app.core.config import PICTURE_KEYWORDS


def has_picture(question_text, keywords=None):
    """题目文字包含任一关键词时，判定为看图题。"""
    used_keywords = PICTURE_KEYWORDS if keywords is None else keywords
    text = str(question_text or "")
    return any(keyword and keyword in text for keyword in used_keywords)