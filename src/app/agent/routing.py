"""Chon cong cu bang luat - KHONG dung LLM.

Day la MOC SO SANH, khong phai thu de dua vao production.

Ly do can no: khi do "tool-selection accuracy" cua agent, con so tran
troi khong noi len gi. Model dat 0.85 la tot hay te? Neu mot bo luat
viet trong nua tieng cung dat 0.84 thi 0.85 cua model, voi gia tien va
do tre kem theo, la mot thuong vu te.

Luat viet theo Y DINH cua cau hoi, khong bam vao tu ngu cu the cua tap
danh gia. Chinh luat cho khop tung cau trong eval set la tu lua: diem
len vi thuoc bai, va con so mat sach y nghia.
"""

from __future__ import annotations

import re

from app.catalog import detect_category

# "điện thoại" trong tieng Viet vua la THIET BI vua la SO LIEN LAC.
# Nhung cum nay la nghia thu hai -> khong phai cau hoi ve san pham.
STOP_PHRASES = [
    "số điện thoại", "điện thoại cá nhân", "điện thoại của giám đốc",
    "điện thoại liên hệ",
]

# Y dinh tra cuu tai lieu: su co, bao duong, chinh sach.
MANUAL_INTENT = [
    "lỗi", "báo lỗi", "mã lỗi", "hỏng", "khắc phục", "xử lý", "sửa",
    "bảo hành", "tem bảo hành", "tổng đài", "hỗ trợ kỹ thuật", "phản hồi",
    "vệ sinh", "bảo dưỡng", "bao lâu", "mấy tháng", "định kỳ", "tần suất",
    "thay keo", "xả tuyết", "hiệu chỉnh", "cập nhật phần mềm", "kiểm tra gas",
    "kêu to", "không lên", "không vào", "không chạy", "không quay",
    "nóng", "rung lắc", "đóng đá", "chập", "chuột cắn",
]

# Y dinh so sanh.
COMPARE_INTENT = ["so sánh", "khác nhau", "cái nào", "chênh", "so với", "hơn kém"]

# Y dinh mua sam: gia ca, tim kiem, goi y.
SHOP_INTENT = [
    "giá", "triệu", "đồng", "dưới", "trên", "từ", "tầm", "khoảng",
    "tìm", "gợi ý", "tư vấn", "nên mua", "có loại", "loại nào",
    "rẻ", "đắt", "ngân sách",
]

_NUM_MONEY = re.compile(r"\d+\s*(triệu|tr|k|nghìn|đồng|đ)\b")

# "báo P4", "hiện NO SIGNAL", "nhảy E20": thiet bi dang bao mot ma loi.
# Bat theo MAU chu khong theo danh sach ma loi - danh sach ma loi doi
# theo du lieu, con cach noi thi khong.
_ERROR_CODE = re.compile(
    r"(?:báo|hiện|hiển thị|nhảy|lên)\s+([A-ZĐ][A-ZĐ0-9]*(?:[\s-][A-ZĐ0-9]+)?\d*|\d+[A-ZĐ]+)"
)

# Cach noi hong hoc pho bien trong tieng Viet: phu dinh mot chuc nang.
# "không còn lạnh", "không vào pin", "không nhích lên". Khac voi
# "có ... không?" o cuoi cau - dang do la cau hoi dong/mo, khong phai
# mo ta su co.
_MALFUNCTION = re.compile(
    r"không\s+(còn|vào|lên|chạy|quay|nhích|rút|mát|lạnh|nóng|nhận|bắt|"
    r"kết nối|hoạt động|ăn|sáng|nghe|đầy)"
)


def _has(text: str, words: list[str]) -> bool:
    return any(w in text for w in words)


def predict_tool(question: str) -> str:
    """Tra ve ten cong cu nen dung, hoac 'none' neu ngoai pham vi."""
    low = question.lower()

    for phrase in STOP_PHRASES:
        if phrase in low:
            return "none"

    category = detect_category(low)

    if _has(low, COMPARE_INTENT) and category:
        return "compare_specs"

    # Thiet bi bao ma loi, hoac mo ta mot chuc nang khong hoat dong:
    # deu la tra cuu tai lieu, khong phai tim mua.
    if _ERROR_CODE.search(question) or _MALFUNCTION.search(low):
        return "search_manual"

    if _has(low, MANUAL_INTENT):
        # Y dinh tra cuu tai lieu thang, ke ca khi cau co chu "giá"
        # ("bảo hành" + "giá" van la cau hoi chinh sach).
        return "search_manual"

    if category and (_has(low, SHOP_INTENT) or _NUM_MONEY.search(low)):
        return "search_products"

    if category:
        # Co nhac thiet bi nhung khong ro y dinh -> coi la tim san pham.
        return "search_products"

    return "none"


class RuleBasedRouter:
    name = "rule-based"

    def predict(self, question: str) -> str:
        return predict_tool(question)
