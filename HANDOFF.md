# HANDOFF — tiếp tục dự án trên máy khác

Tài liệu này dành cho người (hoặc chính mình) mở repo lần đầu trên một máy
sạch. `README.md` nói dự án **là gì** và đã đo được **gì**; file này nói làm
sao **chạy được** và **đi tiếp từ đâu**.

Cập nhật: 08/12/2026 · commit `002a7d6`

---

## 1. Dựng lại trên máy mới

```bash
git clone https://github.com/CoderChicken1/product-advisor-agent.git
cd product-advisor-agent

make install      # tạo .venv, cài phụ thuộc (cần Python >= 3.12)
make data         # BẮT BUỘC - xem §2
make test         # phải ra: Ran 91 tests ... OK (skipped=1)
make chat ARGS=--fake "máy lạnh Daikin báo E5 là gì?"
```

Bốn lệnh trên chạy được **không cần API key, không cần Docker**. Nếu `make test`
ra 91 test OK thì máy mới đã sẵn sàng.

---

## 2. Năm cái bẫy đã mất thời gian — đọc trước khi lạc vào

### Bẫy 1: `make data` là bắt buộc, không phải tuỳ chọn

Dữ liệu **không được commit** (`.gitignore` loại `data/raw/*`). Một bản clone
mới **không có** `products.csv` và không có tài liệu nào, nên `make eval` sẽ
hỏng cho tới khi chạy `make data`.

Sinh lại là **xác định** (`SEED = 20261121`): cùng mã nguồn luôn cho cùng 400
SKU và 450 chunk, nên các báo cáo đã commit vẫn đối chiếu được.

> Ghi chú: comment trong `.gitignore` nói dữ liệu "vẫn commit" — **sai**, đã lỗi
> thời. Thực tế là không commit. Chưa sửa vì sửa comment thì phải chạm vào file
> cấu hình mà không ai đang đọc nó.

### Bẫy 2: `python3 -m unittest` bỏ qua 27 test trong im lặng

```bash
python3 -m unittest discover -s tests    # ✗ Ran 91 ... OK (skipped=27)
make test                                # ✓ Ran 91 ... OK (skipped=1)
```

Python hệ thống không có `langgraph` và `anthropic`, nên toàn bộ test của graph
và lớp bọc LLM **tự bỏ qua** — vẫn in "OK" màu xanh. Luôn dùng `make test`:
nó dùng `.venv` và đặt `LANGGRAPH_STRICT_MSGPACK=true`.

1 test được phép skip là `test_health.py` (cần `fastapi`).

### Bẫy 3: cài Docker trên Linux Mint

Script `get.docker.com` **nhận nhầm Linux Mint 22.3 "zena" thành Debian trixie**
và dẫn tới gói hỏng không gỡ được. Dùng gói của Ubuntu:

```bash
sudo rm -f /etc/apt/sources.list.d/docker.list
sudo apt update
sudo apt install -y docker.io docker-compose-v2
sudo usermod -aG docker $USER      # rồi đăng xuất / đăng nhập lại
```

(Nếu apt báo lỗi GPG của kho Cursor: vô hiệu hoá `/etc/apt/sources.list.d/cursor.list`.)

### Bẫy 4: cache của router LLM không theo repo

`evals/.cache/` bị gitignore. Máy mới chạy `make routing-llm` sẽ **gọi API thật
82 lần** (≈67.000 token vào). Khoá cache gồm model + `PROMPT_VERSION` + schema
tool, nên sửa prompt là cache cũ tự động không được dùng — đúng như mong muốn.

### Bẫy 5: tiếng Việt, `đ` không tách được bằng NFD

`đ` (U+0111) là **một chữ cái riêng**, không phải `d` + dấu. `unicodedata.normalize("NFD", ...)`
không đụng tới nó, nên `sạc đầy` từng biến thành `sac-ay`. Phải ánh xạ tay
`đ→d`, `Đ→D` trước khi chuẩn hoá — xem `retrieval/chunking.py::_slug_key`.

---

## 3. Đang ở đâu

**10 commit · 60 file · 5.016 dòng Python · 91 test (0,1 s)**

| Hạng mục | Trạng thái |
|---|---|
| Sinh dữ liệu (400 SKU · 45 tài liệu · 450 chunk) | ✅ |
| Tập đánh giá 82 câu có ground truth | ✅ |
| BM25 + bigram âm tiết + thu hẹp phạm vi | ✅ đo xong |
| 3 tool domain, thông báo lỗi cho model tự sửa | ✅ |
| Vòng lặp agent + graph LangGraph + test đối chiếu | ✅ |
| Lớp bọc Anthropic (retry · fallback · ngân sách) | ✅ |
| Router LLM để so với mốc bộ luật | ⏸ **code xong, chưa chạy** — thiếu API key |
| Hybrid search (pgvector + RRF) | ❌ chưa — cần Docker + embedding |
| Rerank bằng cross-encoder | ❌ chưa |
| Tracing (Langfuse) · guardrails | ❌ chưa |
| `docker compose up` từ máy sạch | ❌ chưa thử |

Số liệu đã đo, trong `evals/reports/` kèm `git_rev`:

| | baseline | sau |
|---|---|---|
| Truy hồi hit@1 | 0.702 | **0.912** |
| Truy hồi MRR | 0.795 | **0.953** |
| Chọn công cụ (bộ luật) | — | **0.902** |

---

## 4. Việc kế tiếp, theo thứ tự đáng làm

### A. Đo router LLM (≈5 phút, vài nghìn đồng) — **đáng nhất**

Mốc bộ luật 0.902 đã dựng mà chưa có gì để so. Code đã viết và test xong.

```bash
cp .env.example .env          # điền LLM_API_KEY
LLM_MODEL=claude-haiku-5-5 make routing-llm
```

Kết quả in cả hai router trên **cùng một bảng**, kèm phần liệt kê những câu
model không gọi tool nào — phải đọc bằng mắt, vì "từ chối đúng" và "hỏi lại cho
rõ" là hai chuyện khác hẳn và không được làm tròn thành một con số.

Tám câu bộ luật thua đều là **mô tả triệu chứng thuần** ("màn hình tối đen",
"pin tụt nhanh") — không mã lỗi, không chữ "lỗi". Đó là chỗ LLM đáng tiền; nếu
LLM cũng không hơn ở đúng 8 câu đó thì kết quả còn thú vị hơn.

Chạy xong nhớ cập nhật `README.md` §4 và `docs/cv-bullets.md`.

### B. Chạy thử từ máy sạch (≈1 giờ) — cần Docker

```bash
make clean && make up && curl localhost:8000/health
```

Tách riêng khỏi việc hybrid search. Chỉ cần Postgres lên và `/health` trả 200.

### C. Hybrid search (≈2 ngày) — cân nhắc kỹ

Cần Docker **và** embedding. `EMBED_MODEL=BAAI/bge-m3` đòi `torch` +
`sentence-transformers`, tải về vài GB.

**Khả năng cao là không cải thiện gì đo được**: BM25 đang đạt hit@3 = 1.000.
Nếu vậy thì đó vẫn là kết luận trung thực và đáng kể — nhưng không làm bảng số
liệu đẹp hơn. Quyết định dựa trên việc còn bao nhiêu thời gian.

### D. Rerank — chỉ sau khi có C

Mục tiêu rõ: **5 câu nằm trong top-3 nhưng chưa đứng nhất** (hit@1 0.912 so với
hit@3 1.000). Bắt buộc đo **cả recall lẫn độ trễ tăng thêm** — báo cáo một nửa
là tự lừa.

---

## 5. Những điều đừng làm

- **Đừng chỉnh `agent/routing.py` cho khớp từng câu trong eval set.** Nó là mốc
  so sánh; chỉnh cho khớp thì điểm lên vì thuộc bài và con số mất sạch ý nghĩa.
- **Đừng để hai lớp điều phối trôi xa nhau.** `agent/loop.py` và `agent/graph.py`
  dùng chung `execute_call`; `TestParity` giữ cam kết đó. Nếu không giữ được nữa
  thì bỏ hẳn một lớp, đừng để chúng lệch trong im lặng.
- **Đừng commit `.env`** hay bất kỳ khoá API nào.
- **Đừng xoá báo cáo cũ trong `evals/reports/`.** Chúng là bằng chứng cho bảng
  baseline → sau, và mỗi cái ghi `git_rev` của lúc chạy.
- **Đừng ghi vào README con số chưa có báo cáo chống lưng.** Đã suýt mắc một lần.

---

## 6. Bản đồ mã nguồn

```
src/app/
  agent/      graph.py      LangGraph, đúng 2 node, Command(goto=)
              loop.py       vòng lặp thuần Python; giữ execute_call dùng chung
              routing.py    bộ luật - MỐC SO SÁNH, không phải để chạy thật
              prompts.py    prompt có đánh số phiên bản (PROMPT_VERSION)
              protocols.py  giao diện ChatModel - lý do test chạy không cần key
              stub.py       model kịch bản sẵn cho test
  tools/      base.py       ToolSpec + ToolError (thông điệp viết cho MODEL đọc)
  retrieval/  lexical.py    BM25, unigram + bigram âm tiết
              manual_search.py  thu hẹp phạm vi + tính lại IDF trên tập con
  llm/        anthropic_model.py  retry · fallback · ngân sách thời gian
evals/        run.py · run_routing.py · routers.py · dataset/ · reports/
tests/        91 test
scripts/      gen_catalog.py · gen_manuals.py · build_evalset.py · chat.py
```

Đọc theo thứ tự này nếu quên hết: `README.md` → `evals/dataset/eval_v1.jsonl`
(xem bài toán thật ra là gì) → `agent/routing.py` (mốc so sánh) → `agent/graph.py`.
