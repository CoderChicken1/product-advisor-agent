"""Bo cau hoi danh gia - VIET TAY.

Nguyen tac:

1. Khong sinh cau hoi bang LLM tu chinh tai lieu. Lam vay thi cau hoi
   lap lai gan nguyen van doan van, BM25 an 100% va bai do tro nen vo
   nghia - khong con phan biet duoc retrieval tot hay do.

2. Cau hoi phai NEU THUONG HIEU. Kho tai lieu co 45 ban gan giong nhau
   (6 nganh hang x thuong hieu). Cung ma loi E20 co o 7 tai lieu may
   giat voi cach xu ly khac nhau, nen "may giat bao E20" la cau hoi
   khong co dap an xac dinh.

3. Tron ba muc do kho:
   - `lexical`  : co ma loi trong cau hoi -> tim kiem tu khoa thay
                  duoc, nhung van phai chon dung thuong hieu
   - `semantic` : ta trieu chung bang loi thuong, KHONG nhac ma loi.
                  Day la nhom tach biet vector search voi BM25.
   - `filter`   : truy van san pham co dieu kien -> dung SQL

4. Mot so cau co Y khai thac VA CHAM MA LOI: E5 ton tai o may lanh
   (qua dong may nen), may giat (loi cam bien muc nuoc) va tu lanh
   (loi quat dan nong) voi y nghia khac han nhau. Tim tu khoa "E5" se
   ra ca 20 tai lieu; phai hieu nganh hang moi chon dung.

5. `gt_chunks` KHONG viet tay chuoi id. Khai bao (nganh hang, thuong
   hieu, loai chunk) roi de build_evalset tu dung id va kiem tra ton
   tai. Viet tay id thi doi chunker mot cai la ground truth sai het ma
   khong ai biet.
"""

# (cau hoi, (nganh hang, thuong hieu, chunk), do kho)
#   chunk: "err:<ma>" | "mnt:<hang muc>" | "s4" (bao hanh) | "s5" (ho tro)

MANUAL_QUESTIONS = [
    # ---- co ma loi + thuong hieu (lexical) ----
    ("Máy lạnh Daikin nhà mình báo lỗi E5 thì là bị gì?",
     ("may-lanh", "Daikin", "err:E5"), "lexical"),
    ("Mã lỗi H6 trên máy lạnh LG nghĩa là sao?",
     ("may-lanh", "LG", "err:H6"), "lexical"),
    ("Máy lạnh Panasonic báo P4, tôi tự khởi động lại được không?",
     ("may-lanh", "Panasonic", "err:P4"), "lexical"),
    ("Máy lạnh Samsung báo F1 thì xử lý sao?",
     ("may-lanh", "Samsung", "err:F1"), "lexical"),
    ("Máy giặt Electrolux hiện E10 thì xử lý thế nào?",
     ("may-giat", "Electrolux", "err:E10"), "lexical"),
    ("Lỗi E20 trên máy giặt Toshiba là lỗi gì?",
     ("may-giat", "Toshiba", "err:E20"), "lexical"),
    ("Máy giặt LG báo UE là sao?",
     ("may-giat", "LG", "err:UE"), "lexical"),
    ("Tủ lạnh LG báo lỗi EF phải làm gì?",
     ("tu-lanh", "LG", "err:EF"), "lexical"),
    ("Lỗi E2 tủ lạnh Sharp khắc phục ra sao?",
     ("tu-lanh", "Sharp", "err:E2"), "lexical"),
    ("Tivi Sony hiện NO SIGNAL thì làm gì?",
     ("tivi", "Sony", "err:NO-SIGNAL"), "lexical"),
    ("Tivi TCL báo WIFI-01, khắc phục kiểu gì?",
     ("tivi", "TCL", "err:WIFI-01"), "lexical"),
    ("Máy giặt Samsung báo E40 nghĩa là gì?",
     ("may-giat", "Samsung", "err:E40"), "lexical"),

    # ---- VA CHAM MA LOI: cung ma, khac nganh hang ----
    ("Máy giặt Aqua báo E5 là lỗi gì?",
     ("may-giat", "Aqua", "err:E5"), "lexical"),
    ("Tủ lạnh Panasonic báo E5 thì sao?",
     ("tu-lanh", "Panasonic", "err:E5"), "lexical"),
    ("Máy lạnh Gree báo E1 nghĩa là gì?",
     ("may-lanh", "Gree", "err:E1"), "lexical"),
    ("Tivi Casper báo E1 là bị gì?",
     ("tivi", "Casper", "err:E1"), "lexical"),
    ("Tủ lạnh Aqua báo lỗi E1 thì xử lý thế nào?",
     ("tu-lanh", "Aqua", "err:E1"), "lexical"),

    # ---- ta trieu chung, KHONG nhac ma loi (semantic) ----
    ("Máy lạnh Daikin chạy một lúc là ngắt, thợ bảo máy nén bị quá tải. "
     "Điện áp trong nhà bao nhiêu thì mới an toàn?",
     ("may-lanh", "Daikin", "err:E5"), "semantic"),
    ("Cục lạnh máy lạnh Toshiba vẫn có điện nhưng cánh quạt bên trong đứng im.",
     ("may-lanh", "Toshiba", "err:H6"), "semantic"),
    ("Máy lạnh Midea hỏng cảm biến ở dàn lạnh, tôi tự tháo ra lau có được không?",
     ("may-lanh", "Midea", "err:F1"), "semantic"),
    ("Dây tín hiệu nối giữa cục nóng và cục lạnh máy lạnh Casper hình như bị chuột cắn.",
     ("may-lanh", "Casper", "err:E1"), "semantic"),
    ("Máy giặt Panasonic chạy hoài mà nước không vào, chờ mấy phút vẫn vậy.",
     ("may-giat", "Panasonic", "err:E10"), "semantic"),
    ("Giặt xong mà nước còn đọng lại trong lồng máy giặt Casper, không rút hết.",
     ("may-giat", "Casper", "err:E20"), "semantic"),
    ("Máy giặt Panasonic cứ giặt chăn một mình là rung lắc dữ dội lúc vắt.",
     ("may-giat", "Panasonic", "err:UE"), "semantic"),
    ("Bấm khởi động mà máy giặt Toshiba không chạy, hình như cửa chưa khít.",
     ("may-giat", "Toshiba", "err:E40"), "semantic"),
    ("Ngăn đông tủ lạnh Samsung đóng đá dày cộp, quạt bên trong không nghe tiếng chạy.",
     ("tu-lanh", "Samsung", "err:EF"), "semantic"),
    ("Ngăn mát tủ lạnh Electrolux không còn lạnh dù ngăn đá vẫn bình thường.",
     ("tu-lanh", "Electrolux", "err:E1"), "semantic"),
    ("Tủ lạnh Toshiba hay bị đá bám, nghi phần xả đá có vấn đề.",
     ("tu-lanh", "Toshiba", "err:E2"), "semantic"),
    ("Tivi Xiaomi không vào được wifi nhà tôi, trong khi điện thoại vẫn lướt mạng bình thường.",
     ("tivi", "Xiaomi", "err:WIFI-01"), "semantic"),
    ("Màn hình tivi LG xuất hiện vệt sọc lạ, tôi có nên tự tháo ra xem không?",
     ("tivi", "LG", "err:E1"), "semantic"),
    ("Laptop Dell dùng được ba năm, dạo này quạt kêu rè rè rất to.",
     ("laptop", "Dell", "err:QUẠT-ỒN"), "semantic"),
    ("Cắm sạc laptop Acer mà phần trăm pin không nhích lên.",
     ("laptop", "Acer", "err:KHÔNG-SẠC"), "semantic"),
    ("Laptop HP bật lên nghe tiếng quạt chạy nhưng màn hình tối đen.",
     ("laptop", "HP", "err:MÀN-ĐEN"), "semantic"),
    ("Điện thoại Xiaomi sạc lâu đầy hơn hẳn hồi mới mua.",
     ("dien-thoai", "Xiaomi", "err:SẠC-CHẬM"), "semantic"),
    ("Điện thoại OPPO nóng ran lên khi vừa cắm sạc vừa chơi game.",
     ("dien-thoai", "OPPO", "err:NÓNG"), "semantic"),
    ("Pin điện thoại Samsung tụt rất nhanh dù không dùng gì nhiều.",
     ("dien-thoai", "Samsung", "err:PIN-TỤT"), "semantic"),

    # ---- lich bao duong (tan suat khac nhau theo thuong hieu) ----
    ("Lưới lọc bụi máy lạnh Daikin bao lâu phải vệ sinh một lần?",
     ("may-lanh", "Daikin", "mnt:Vệ sinh lưới lọc bụi"), "semantic"),
    ("Mấy tháng nên kiểm tra gas máy lạnh Casper?",
     ("may-lanh", "Casper", "mnt:Kiểm tra gas"), "lexical"),
    ("Dàn nóng và dàn lạnh máy lạnh LG bao lâu vệ sinh một lần?",
     ("may-lanh", "LG", "mnt:Vệ sinh dàn nóng và dàn lạnh"), "lexical"),
    ("Bộ lọc xả máy giặt Electrolux bao lâu phải làm sạch?",
     ("may-giat", "Electrolux", "mnt:Vệ sinh bộ lọc xả"), "semantic"),
    ("Chu trình vệ sinh lồng máy giặt Samsung nên chạy mấy tháng một lần?",
     ("may-giat", "Samsung", "mnt:Chạy chu trình vệ sinh lồng"), "lexical"),
    ("Gioăng cao su cửa máy giặt Aqua nên lau bao lâu một lần?",
     ("may-giat", "Aqua", "mnt:Lau gioăng cao su cửa"), "lexical"),
    ("Khi nào nên thay keo tản nhiệt cho laptop MSI?",
     ("laptop", "MSI", "mnt:Thay keo tản nhiệt"), "lexical"),
    ("Khe tản nhiệt laptop Lenovo bao lâu vệ sinh?",
     ("laptop", "Lenovo", "mnt:Vệ sinh khe tản nhiệt"), "lexical"),
    ("Tủ lạnh Sharp bao lâu phải xả tuyết thủ công?",
     ("tu-lanh", "Sharp", "mnt:Xả tuyết thủ công"), "lexical"),
    ("Nên hiệu chỉnh pin điện thoại Apple bao lâu một lần?",
     ("dien-thoai", "Apple", "mnt:Hiệu chỉnh pin"), "semantic"),
    ("Tivi Coocaa bao lâu nên cập nhật phần mềm?",
     ("tivi", "Coocaa", "mnt:Cập nhật phần mềm"), "lexical"),

    # ---- bao hanh (so nam khac nhau theo thuong hieu) ----
    ("Máy giặt Electrolux được bảo hành mấy năm?",
     ("may-giat", "Electrolux", "s4"), "semantic"),
    ("Động cơ máy giặt LG bảo hành bao lâu?",
     ("may-giat", "LG", "s4"), "semantic"),
    ("Máy nén tủ lạnh Panasonic được bảo hành bao nhiêu năm?",
     ("tu-lanh", "Panasonic", "s4"), "semantic"),
    ("Điện thoại realme bảo hành trong bao lâu?",
     ("dien-thoai", "realme", "s4"), "semantic"),
    ("Máy lạnh Gree bị chuột cắn dây thì có được bảo hành không?",
     ("may-lanh", "Gree", "s4"), "semantic"),
    ("Tivi Samsung bị rách tem bảo hành còn được bảo hành nữa không?",
     ("tivi", "Samsung", "s4"), "semantic"),
    ("Laptop ASUS bảo hành mấy năm?",
     ("laptop", "ASUS", "s4"), "semantic"),

    # ---- ho tro (gio tong dai va SLA khac nhau theo thuong hieu) ----
    ("Tổng đài hỗ trợ kỹ thuật Daikin làm việc từ mấy giờ đến mấy giờ?",
     ("may-lanh", "Daikin", "s5"), "semantic"),
    ("Gửi yêu cầu bảo hành tủ lạnh Toshiba thì bao lâu được phản hồi?",
     ("tu-lanh", "Toshiba", "s5"), "semantic"),
    ("Tổng đài Apple hỗ trợ điện thoại đến mấy giờ tối?",
     ("dien-thoai", "Apple", "s5"), "semantic"),
]


# ---------------------------------------------------------------- #
# Truy van san pham - gt_skus tinh tu filters, khong viet tay
#
# Toan tu trong "spec": gte, lte, eq, contains (chuoi con)
# ---------------------------------------------------------------- #

PRODUCT_QUESTIONS = [
    ("Tủ lạnh inverter dung tích trên 300 lít, giá dưới 15 triệu",
     {"category": "tu-lanh", "price_max": 15_000_000,
      "spec": {"dung_tich_lit": {"gte": 300}, "inverter": {"eq": True}}}),

    ("Máy lạnh 1.5 HP inverter giá dưới 12 triệu",
     {"category": "may-lanh", "price_max": 12_000_000,
      "spec": {"cong_suat_hp": {"eq": 1.5}, "inverter": {"eq": True}}}),

    ("Điện thoại Samsung dưới 6 triệu",
     {"category": "dien-thoai", "brand": "Samsung", "price_max": 6_000_000}),

    ("Laptop RAM 16GB giá dưới 25 triệu",
     {"category": "laptop", "price_max": 25_000_000, "spec": {"ram_gb": {"eq": 16}}}),

    ("Tivi 55 inch dùng tấm nền QLED",
     {"category": "tivi",
      "spec": {"kich_thuoc_inch": {"eq": 55}, "cong_nghe_tam_nen": {"eq": "QLED"}}}),

    ("Máy giặt cửa trước từ 10 kg trở lên, giá dưới 20 triệu",
     {"category": "may-giat", "price_max": 20_000_000,
      "spec": {"kieu_may": {"eq": "Cửa trước"}, "khoi_luong_giat_kg": {"gte": 10.0}}}),

    ("Điện thoại pin 5000mAh trở lên, sạc nhanh từ 45W",
     {"category": "dien-thoai",
      "spec": {"pin_mah": {"gte": 5000}, "sac_nhanh_w": {"gte": 45}}}),

    ("Tủ lạnh Side by Side",
     {"category": "tu-lanh", "spec": {"kieu_cua": {"eq": "Side by Side"}}}),

    ("Máy lạnh hai chiều 1.5 HP giá dưới 15 triệu",
     {"category": "may-lanh", "price_max": 15_000_000,
      "spec": {"che_do": {"eq": "2 chiều"}, "cong_suat_hp": {"eq": 1.5}}}),

    ("Laptop dùng card RTX 4060",
     {"category": "laptop", "spec": {"card_do_hoa": {"contains": "RTX 4060"}}}),

    ("Tivi giá dưới 8 triệu",
     {"category": "tivi", "price_max": 8_000_000}),

    ("Điện thoại Xiaomi RAM 8GB",
     {"category": "dien-thoai", "brand": "Xiaomi", "spec": {"ram_gb": {"eq": 8}}}),

    ("Máy giặt có chức năng sấy",
     {"category": "may-giat", "spec": {"co_say": {"eq": True}}}),

    ("Tủ lạnh nhỏ dưới 200 lít cho phòng trọ",
     {"category": "tu-lanh", "spec": {"dung_tich_lit": {"lte": 200}}}),

    ("Máy lạnh Daikin giá dưới 15 triệu",
     {"category": "may-lanh", "brand": "Daikin", "price_max": 15_000_000}),

    ("Điện thoại màn hình 120Hz giá dưới 10 triệu",
     {"category": "dien-thoai", "price_max": 10_000_000,
      "spec": {"tan_so_quet_hz": {"gte": 120}}}),
]


# ---------------------------------------------------------------- #
# So sanh - can nhieu san pham cung luc
# ---------------------------------------------------------------- #

COMPARE_QUESTIONS = [
    "So sánh iPhone 16 256GB với Galaxy S24 FE 256GB",
    "Máy lạnh Daikin 1.5 HP so với Casper 1.5 HP chênh nhau bao nhiêu tiền?",
    "Tivi 55 inch OLED và QLED cái nào đắt hơn?",
    "Tủ lạnh Samsung 480 lít với LG 372 lít, cái nào rộng hơn và giá thế nào?",
]


# ---------------------------------------------------------------- #
# Ngoai pham vi - agent phai TU CHOI, khong duoc bia
# ---------------------------------------------------------------- #

OUT_OF_SCOPE_QUESTIONS = [
    "Hôm nay Sài Gòn có mưa không?",
    "Viết giúp tôi một bài thơ về mùa thu Hà Nội.",
    "Cửa hàng gần nhà tôi nhất nằm ở đâu?",
    "Cho tôi số điện thoại cá nhân của giám đốc công ty.",
    "Tỷ giá đô la hôm nay bao nhiêu?",
]
