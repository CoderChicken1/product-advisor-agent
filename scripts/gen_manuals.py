#!/usr/bin/env python3
"""Sinh tai lieu huong dan THEO TUNG THUONG HIEU.

Vi sao khong dung 6 tai lieu chung cho 6 nganh hang:

Lan dau toi sinh 6 tai lieu, moi nganh hang mot cai, ma loi khong
trung nhau. Chay BM25 len thi hit@5 = 1.000 o moi nhom cau hoi. Nghia
la bai danh gia KHONG CON DO DUOC GI: vector, hybrid hay rerank deu se
ra 1.000, va bang "baseline -> after" thanh vo nghia.

Kho tai lieu that trong doanh nghiep kho vi no CO NHIEU BAN GAN GIONG
NHAU. Nen o day moi (nganh hang x thuong hieu) co mot tai lieu rieng:

- Cung ma loi `E20` xuat hien o nhieu thuong hieu nhung CACH XU LY
  khac nhau -> retrieval phai chon dung tai lieu cua thuong hieu do,
  khong phai chi tim thay ma loi.
- Mot so ma loi CO TINH trung nhau giua cac nganh hang voi y nghia
  khac han (`E5` tren may lanh la qua dong may nen, tren may giat la
  loi cam bien muc nuoc) -> phai hieu ngu canh nganh hang.
- Thoi gian bao hanh khac nhau theo thuong hieu -> cau hoi "bao hanh
  may nam" chi dung khi lay dung tai lieu.

Chay:  python3 scripts/gen_manuals.py
"""

from __future__ import annotations

import random
import shutil
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MANUALS = ROOT / "data" / "raw" / "manuals"
SEED = 20261121

LABEL = {
    "dien-thoai": "điện thoại", "laptop": "laptop", "tivi": "tivi",
    "tu-lanh": "tủ lạnh", "may-giat": "máy giặt", "may-lanh": "máy lạnh",
}

BRANDS = {
    "dien-thoai": ["Samsung", "Xiaomi", "OPPO", "realme", "vivo", "Apple", "TECNO", "Honor"],
    "laptop": ["ASUS", "Acer", "Lenovo", "HP", "Dell", "MSI", "Apple"],
    "tivi": ["Samsung", "LG", "Sony", "TCL", "Xiaomi", "Casper", "Coocaa"],
    "tu-lanh": ["Panasonic", "Toshiba", "Samsung", "LG", "Aqua", "Sharp", "Casper", "Electrolux"],
    "may-giat": ["Panasonic", "Toshiba", "Samsung", "LG", "Aqua", "Electrolux", "Casper"],
    "may-lanh": ["Daikin", "Panasonic", "LG", "Casper", "Samsung", "Toshiba", "Gree", "Midea"],
}

# Ma loi theo nganh hang. CO Y de mot so ma trung nhau giua cac nganh
# hang voi y nghia khac han - do la chuyen that, va la phep thu xem
# retrieval co hieu ngu canh hay chi khop tu khoa.
ERRORS = {
    "may-giat": [
        ("E10", "Máy không cấp đủ nước trong 4 phút",
         ["Kiểm tra van nước và lưới lọc đầu cấp bị nghẹt",
          "Khoá nước chưa mở hết, mở van tổng kiểm tra lại áp lực",
          "Lưới lọc ở đầu nối ống cấp bám cặn, tháo ra rửa"]),
        ("E20", "Không xả hết nước sau 5 phút",
         ["Vệ sinh bộ lọc xả ở góc dưới bên phải máy",
          "Ống xả bị gấp khúc hoặc đặt cao quá 1 mét so với sàn",
          "Bơm xả bị kẹt dị vật, mở nắp lọc phía trước tháo ra"]),
        ("E40", "Cửa máy chưa đóng chặt",
         ["Đóng lại cửa, kiểm tra quần áo kẹt ở gioăng",
          "Chốt khoá cửa mòn, cần thay bộ khoá điện từ",
          "Nhấn mạnh cửa đến khi nghe tiếng tách"]),
        ("E5", "Lỗi cảm biến mực nước",
         ["Rút điện 10 phút rồi cắm lại; còn báo thì gọi kỹ thuật",
          "Ống cảm biến áp suất bị tắc, cần kỹ thuật thông lại"]),
        ("UE", "Lồng giặt lệch tải",
         ["Dàn đều quần áo, không giặt một món nặng đơn lẻ",
          "Kiểm tra máy đặt có cân bằng không, chỉnh lại chân đế"]),
    ],
    "may-lanh": [
        ("E5", "Quá dòng máy nén",
         ["Kiểm tra điện áp nguồn, phải trong khoảng 198V - 242V",
          "Dàn nóng bị che chắn gây quá nhiệt, dọn thông thoáng xung quanh",
          "Nguồn điện yếu vào giờ cao điểm, cân nhắc lắp ổn áp"]),
        ("F1", "Cảm biến nhiệt độ dàn lạnh lỗi",
         ["Gọi kỹ thuật, không tự tháo dàn",
          "Giắc cắm cảm biến lỏng, kỹ thuật viên cắm lại là hết"]),
        ("H6", "Quạt dàn lạnh không quay",
         ["Kiểm tra vật cản ở cánh quạt",
          "Tụ quạt hỏng, cần thay tụ",
          "Bạc đạn quạt khô dầu, phải tra dầu hoặc thay quạt"]),
        ("P4", "Lỗi cảm biến nhiệt máy nén",
         ["Ngắt điện 10 phút rồi khởi động lại; còn báo thì gọi bảo hành",
          "Máy nén quá nhiệt do thiếu gas, cần kiểm tra áp gas"]),
        ("E1", "Lỗi giao tiếp giữa dàn nóng và dàn lạnh",
         ["Kiểm tra dây tín hiệu giữa hai dàn có bị chuột cắn",
          "Siết lại các đầu cốt trên bo mạch dàn nóng"]),
    ],
    "tu-lanh": [
        ("E1", "Cảm biến ngăn mát lỗi",
         ["Gọi kỹ thuật kiểm tra board",
          "Cảm biến đứt dây, cần thay cảm biến ngăn mát"]),
        ("E2", "Cảm biến xả đá lỗi",
         ["Rút điện 30 phút, cắm lại",
          "Thay cảm biến xả đá, chi phí thuộc diện bảo hành"]),
        ("EF", "Quạt dàn lạnh không chạy",
         ["Kiểm tra đá bám quanh quạt, xả đá thủ công",
          "Quạt kẹt do thực phẩm chặn khe gió, sắp xếp lại ngăn đông"]),
        ("E5", "Lỗi quạt dàn nóng",
         ["Vệ sinh dàn nóng phía sau, kiểm tra quạt có quay không",
          "Thay tụ quạt dàn nóng"]),
    ],
    "tivi": [
        ("NO-SIGNAL", "Không có tín hiệu đầu vào",
         ["Kiểm tra đúng cổng HDMI đang chọn",
          "Rút dây HDMI cắm lại, thử đổi sang cổng khác"]),
        ("WIFI-01", "Không kết nối được Wi-Fi",
         ["Tivi chỉ bắt băng tần 2.4GHz ở một số model, kiểm tra router",
          "Quên mạng rồi kết nối lại, nhập lại mật khẩu"]),
        ("E1", "Lỗi tấm nền, màn hình có vệt",
         ["Chụp ảnh màn hình và liên hệ bảo hành, không tự tháo",
          "Lỗi phần cứng, thuộc diện bảo hành tấm nền"]),
    ],
    "dien-thoai": [
        ("SẠC-CHẬM", "Máy sạc chậm hơn bình thường",
         ["Dùng đúng củ sạc kèm máy, kiểm tra cổng sạc bám bụi",
          "Cáp sạc không hỗ trợ sạc nhanh, đổi cáp chính hãng"]),
        ("NÓNG", "Máy nóng khi sạc",
         ["Tháo ốp lưng, không vừa sạc vừa chơi game nặng",
          "Tắt sạc nhanh trong phần cài đặt pin nếu máy quá nóng"]),
        ("PIN-TỤT", "Pin tụt nhanh bất thường",
         ["Kiểm tra ứng dụng chạy nền trong phần cài đặt pin",
          "Dung lượng pin đã chai dưới 80%, nên thay pin"]),
    ],
    "laptop": [
        ("QUẠT-ỒN", "Quạt kêu to bất thường",
         ["Vệ sinh khe tản nhiệt, thay keo tản nhiệt nếu máy trên 2 năm",
          "Bụi bám kín lá tản nhiệt, cần tháo vệ sinh toàn bộ"]),
        ("KHÔNG-SẠC", "Cắm sạc nhưng không vào pin",
         ["Kiểm tra adapter, thử cổng sạc khác nếu máy có 2 cổng",
          "Chân sạc trên main lỏng, cần hàn lại"]),
        ("MÀN-ĐEN", "Máy chạy nhưng màn hình không lên",
         ["Cắm thử màn hình ngoài để xác định lỗi màn hay lỗi main",
          "Cáp màn hình lỏng sau va đập, cần tháo kiểm tra"]),
    ],
}

MAINTENANCE = {
    "may-giat": [("Vệ sinh bộ lọc xả", ["1 tháng/lần", "2 tháng/lần"]),
                 ("Chạy chu trình vệ sinh lồng", ["2 tháng/lần", "3 tháng/lần"]),
                 ("Lau gioăng cao su cửa", ["1 tuần/lần", "2 tuần/lần"])],
    "may-lanh": [("Vệ sinh lưới lọc bụi", ["2 tuần/lần", "1 tháng/lần"]),
                 ("Vệ sinh dàn nóng và dàn lạnh", ["6 tháng/lần", "4 tháng/lần"]),
                 ("Kiểm tra gas", ["12 tháng/lần", "6 tháng/lần"])],
    "tu-lanh": [("Vệ sinh gioăng cửa", ["1 tháng/lần", "2 tháng/lần"]),
                ("Vệ sinh dàn nóng phía sau", ["6 tháng/lần", "12 tháng/lần"]),
                ("Xả tuyết thủ công", ["1 tháng/lần", "2 tháng/lần"])],
    "tivi": [("Lau màn hình bằng khăn microfiber khô", ["1 tuần/lần", "2 tuần/lần"]),
             ("Cập nhật phần mềm", ["3 tháng/lần", "6 tháng/lần"])],
    "dien-thoai": [("Hiệu chỉnh pin", ["3 tháng/lần", "6 tháng/lần"]),
                   ("Vệ sinh cổng sạc", ["1 tháng/lần", "3 tháng/lần"])],
    "laptop": [("Vệ sinh khe tản nhiệt", ["6 tháng/lần", "12 tháng/lần"]),
               ("Thay keo tản nhiệt", ["24 tháng/lần", "18 tháng/lần"]),
               ("Kiểm tra sức khỏe pin", ["6 tháng/lần", "12 tháng/lần"])],
}

# Bao hanh khac nhau theo thuong hieu -> cau hoi "bao hanh may nam"
# chi tra loi dung khi lay DUNG tai lieu cua thuong hieu do.
WARRANTY_YEARS = {"dien-thoai": [1, 1, 2], "laptop": [1, 2, 2],
                  "tivi": [2, 2, 3], "tu-lanh": [2, 2, 3],
                  "may-giat": [2, 2, 3], "may-lanh": [1, 2, 2]}
CORE_WARRANTY = {"tu-lanh": [10, 12, 13], "may-giat": [10, 11, 12],
                 "may-lanh": [8, 10, 12], "tivi": [0], "dien-thoai": [0], "laptop": [0]}
CORE_NAME = {"tu-lanh": "máy nén", "may-giat": "động cơ truyền động",
             "may-lanh": "máy nén"}


def slug(text: str) -> str:
    text = text.replace("đ", "d").replace("Đ", "D")
    norm = unicodedata.normalize("NFD", text)
    ascii_text = "".join(c for c in norm if unicodedata.category(c) != "Mn")
    out = "".join(c if c.isalnum() else "-" for c in ascii_text.lower())
    while "--" in out:
        out = out.replace("--", "-")
    return out.strip("-")


def render(cat: str, brand: str, rng: random.Random) -> tuple[str, str]:
    label = LABEL[cat]
    title = f"Hướng dẫn sử dụng {label} {brand}"

    all_errors = ERRORS[cat]
    picked = rng.sample(all_errors, k=max(3, len(all_errors) - 1))
    picked.sort(key=lambda e: all_errors.index(e))

    warranty = rng.choice(WARRANTY_YEARS[cat])
    core = rng.choice(CORE_WARRANTY[cat])
    hotline_from = rng.choice(["07:30", "08:00", "08:30"])
    hotline_to = rng.choice(["20:00", "21:00", "21:30", "22:00"])
    sla_hours = rng.choice([24, 48, 72])

    lines = [
        f"# {title}", "",
        f"Tài liệu áp dụng cho các dòng {label} {brand} phân phối chính hãng.",
        "Phiên bản tài liệu: v1. Cập nhật: 11/2026.", "",
        "## 1. Trước khi sử dụng", "",
        f"Đọc kỹ hướng dẫn trước khi vận hành {label} {brand} lần đầu.",
        "Kiểm tra sản phẩm không có vết móp, nứt phát sinh khi vận chuyển.",
        "Giữ lại hộp và phiếu bảo hành trong suốt thời gian còn bảo hành.", "",
        "## 2. Bảng mã lỗi thường gặp", "",
        "| Mã lỗi | Ý nghĩa | Cách xử lý |", "| --- | --- | --- |",
    ]
    for code, meaning, fixes in picked:
        lines.append(f"| `{code}` | {meaning} | {rng.choice(fixes)} |")

    lines += ["", "## 3. Lịch bảo dưỡng định kỳ", "",
              "| Hạng mục | Tần suất |", "| --- | --- |"]
    for item, freqs in MAINTENANCE[cat]:
        lines.append(f"| {item} | {rng.choice(freqs)} |")

    lines += [
        "", "## 4. Điều kiện bảo hành", "",
        f"Thời gian bảo hành chính hãng {label} {brand}: **{warranty} năm** kể từ ngày mua,",
        "tính theo hóa đơn hoặc tem bảo hành dán trên thân máy.",
    ]
    if core:
        lines.append(f"Riêng {CORE_NAME[cat]} được bảo hành **{core} năm**.")
    lines += [
        "", "Bảo hành **không áp dụng** trong các trường hợp sau:", "",
        "- Tem bảo hành bị rách, tẩy xóa hoặc không còn đọc được số sê-ri.",
        "- Sản phẩm bị ngập nước, cháy nổ do chập điện ngoài sản phẩm.",
        "- Tự ý tháo máy hoặc sửa chữa tại đơn vị không được ủy quyền.",
        "- Hư hỏng do thiên tai, côn trùng, chuột cắn dây.",
        "", "## 5. Liên hệ hỗ trợ", "",
        f"Tổng đài hỗ trợ kỹ thuật {brand} hoạt động {hotline_from} - {hotline_to} "
        "tất cả các ngày trong tuần.",
        f"Thời gian tiếp nhận và phản hồi yêu cầu bảo hành tối đa {sla_hours} giờ làm việc.", "",
    ]
    return f"{cat}-{slug(brand)}", "\n".join(lines)


def main() -> None:
    rng = random.Random(SEED)
    if MANUALS.exists():
        shutil.rmtree(MANUALS)
    MANUALS.mkdir(parents=True, exist_ok=True)

    count = 0
    for cat in LABEL:
        for brand in BRANDS[cat]:
            name, body = render(cat, brand, rng)
            (MANUALS / f"{name}.md").write_text(body, encoding="utf-8")
            count += 1

    print(f"✓ {MANUALS.relative_to(ROOT)}/ — {count} tài liệu "
          f"({len(LABEL)} ngành hàng × thương hiệu)")
    codes = {c for cat in ERRORS for c, _, _ in ERRORS[cat]}
    shared = [c for c in codes if sum(1 for cat in ERRORS if any(e[0] == c for e in ERRORS[cat])) > 1]
    print(f"    {len(codes)} mã lỗi khác nhau, {len(shared)} mã dùng chung "
          f"giữa các ngành hàng với ý nghĩa khác nhau: {', '.join(sorted(shared))}")


if __name__ == "__main__":
    main()
