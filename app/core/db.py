"""SQLite 连接、第一轮数据表初始化和保存读写。"""

import json
import sqlite3

from app.core.config import DATABASE_PATH, ensure_data_directories


def get_connection():
    """创建启用外键约束的 SQLite 连接。"""
    connection = sqlite3.connect(DATABASE_PATH)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def init_db():
    """创建第一轮作业表和题目表，不加入未来功能字段。"""
    ensure_data_directories()
    with get_connection() as connection:
        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS assignment (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                original_image TEXT NOT NULL DEFAULT '',
                corrected_image TEXT NOT NULL DEFAULT '',
                paper_width_mm REAL,
                paper_height_mm REAL,
                image_width_px INTEGER,
                image_height_px INTEGER,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS item (
                id INTEGER NOT NULL,
                assignment_id INTEGER NOT NULL,
                question_text TEXT NOT NULL DEFAULT '',
                question_box TEXT NOT NULL DEFAULT '{}',
                answer_boxes TEXT NOT NULL DEFAULT '[]',
                has_picture INTEGER NOT NULL DEFAULT 0
                    CHECK (has_picture IN (0, 1)),
                crop_path TEXT NOT NULL DEFAULT '',
                PRIMARY KEY (id, assignment_id),
                FOREIGN KEY (assignment_id) REFERENCES assignment(id)
                    ON DELETE CASCADE
            );
            """
        )


def save_assignment(assignment_data, items):
    """在一个事务中保存作业信息和全部题目，失败时整体回滚。"""
    with get_connection() as connection:
        cursor = connection.execute(
            """
            INSERT INTO assignment (
                original_image, corrected_image, paper_width_mm, paper_height_mm,
                image_width_px, image_height_px
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                assignment_data["original_image"],
                assignment_data["corrected_image"],
                assignment_data["paper_width_mm"],
                assignment_data["paper_height_mm"],
                assignment_data["image_width_px"],
                assignment_data["image_height_px"],
            ),
        )
        assignment_id = cursor.lastrowid

        for item in items:
            connection.execute(
                """
                INSERT INTO item (
                    id, assignment_id, question_text, question_box,
                    answer_boxes, has_picture, crop_path
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    int(item["id"]),
                    assignment_id,
                    item["question_text"],
                    json.dumps(item["question_box"], ensure_ascii=False),
                    json.dumps(item["answer_boxes"], ensure_ascii=False),
                    1 if item["has_picture"] else 0,
                    item.get("crop_path", ""),
                ),
            )
    return assignment_id


def get_assignment(assignment_id):
    """读取一次作业的保存结果，用于保存后核对。"""
    with get_connection() as connection:
        assignment = connection.execute(
            "SELECT * FROM assignment WHERE id = ?", (assignment_id,)
        ).fetchone()
        if assignment is None:
            return None
        items = connection.execute(
            "SELECT * FROM item WHERE assignment_id = ? ORDER BY id", (assignment_id,)
        ).fetchall()

    return {
        "assignment": dict(assignment),
        "items": [
            {
                **dict(item),
                "question_box": json.loads(item["question_box"]),
                "answer_boxes": json.loads(item["answer_boxes"]),
                "has_picture": bool(item["has_picture"]),
            }
            for item in items
        ],
    }