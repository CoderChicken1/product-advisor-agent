# Product Advisor Agent

Agent tư vấn sản phẩm điện máy / điện thoại cho bán lẻ Việt Nam: LangGraph 1.x,
truy hồi tài liệu kỹ thuật, trả lời kèm trích dẫn nguồn.

Điều phân biệt repo này với một bản demo: **mọi con số cải thiện trong README đều
đo được và chạy lại được** (`make eval`, `make routing`), trên một tập đánh giá
82 câu có đáp án đúng, báo cáo lưu kèm `git_rev`.

```bash
make install            # tạo .venv, cài phụ thuộc
make data               # sinh 400 SKU + 45 tài liệu + eval set
make test               # 91 test, ~0,1s
make chat ARGS=--fake   # chạy thử agent, KHÔNG cần API key
make eval               # bảng truy hồi
make routing            # bảng chọn công cụ
```

---

## 1. Bài toán

Khách hỏi "máy lạnh Daikin báo E5 là gì?". Hai cách sai điển hình:

- **Model tự trả lời theo trí nhớ** → bịa mã lỗi, bịa giá, bịa thời hạn bảo hành.
- **Truy hồi trên toàn kho tài liệu** → `E5` là *quá dòng máy nén* ở máy lạnh
  nhưng là *lỗi cảm biến mực nước* ở máy giặt. Lấy nhầm đoạn thì câu trả lời
  trôi chảy, có trích dẫn, và sai hoàn toàn.

Dữ liệu mô phỏng ở đây **cố ý cài sẵn những đụng độ đó**. Một tập đánh giá mà
mọi retriever đều đạt điểm tuyệt đối thì không đo được gì cả — chi tiết ở §5.

---

## 2. Kiến trúc

```
                    ┌──────────────── FastAPI ────────────────┐
  Khách ──────────► │  /chat                                  │
                    └────────────────────┬────────────────────┘
                                         │
                    ┌────────────────────▼────────────────────┐
                    │  AgentGraph (LangGraph, checkpointer)   │
                    │                                         │
                    │     START ─► chat ◄──────┐              │
                    │               │  │       │              │
                    │               │  └► tools┘              │
                    │               ▼                         │
                    │              END                        │
                    └────────────────────┬────────────────────┘
                                         │
            ┌────────────────────────────┼────────────────────────────┐
            ▼                            ▼                            ▼
    search_products              compare_specs                search_manual
    (lọc ngành hàng,             (2–4 SKU, đối chiếu          (BM25 + thu hẹp
     giá, thông số)               thông số)                    phạm vi, trả chunk_id)
            │                            │                            │
            └────────────────────────────┴────────────────────────────┘
                                         │
                              Catalog 400 SKU · 450 chunk
```

> Endpoint `/chat` trong sơ đồ **chưa làm**: hiện chạy agent qua `make chat`. FastAPI mới có `/` và `/health`.

Graph **chỉ có hai node**, và có một test khoá con số đó lại
(`test_chi_co_hai_node`). Graph phức tạp không làm agent thông minh hơn, chỉ làm
nó khó suy luận hơn.

### Vì sao có hai lớp điều phối

Repo có **vòng lặp agent thuần Python** (`agent/loop.py`) *và* **graph LangGraph**
(`agent/graph.py`). Vòng lặp thuần để eval chạy nhanh và test không cần cài
LangGraph; graph để chạy thật với checkpointer nhiều lượt.

Rủi ro lớn nhất của thiết kế này là hai lớp lệch nhau — **eval đo một đường,
production chạy đường kia**. Hai thứ giữ cho điều đó không xảy ra:

1. Cả hai gọi **cùng một hàm** `execute_call`; graph không tự xử lý lỗi tool theo
   kiểu riêng.
2. `TestParity` chạy cùng kịch bản qua cả hai lớp và so chuỗi gọi tool, trích dẫn,
   lý do dừng, câu trả lời.

Nếu không giữ được cam kết đó nữa thì nên bỏ một lớp, chứ không nên để chúng
trôi xa nhau trong im lặng.

---

## 3. Kết quả đo — truy hồi tài liệu

57 câu hỏi tài liệu, 450 chunk, đáp án là `chunk_id` đúng.
Báo cáo: `evals/reports/20261121-165445_scope-filter.json`

| Retriever | hit@1 | hit@3 | hit@5 | MRR | nDCG@10 |
|---|---|---|---|---|---|
| BM25 unigram (baseline) | 0.702 | 0.860 | 0.965 | 0.795 | 0.845 |
| \+ bigram âm tiết | 0.754 | 0.947 | 1.000 | 0.846 | 0.884 |
| \+ thu hẹp phạm vi | **0.912** | **1.000** | 1.000 | **0.953** | **0.965** |

**Bigram âm tiết: +5,2 điểm hit@1.** Tách tiếng Việt theo khoảng trắng cho ra
*âm tiết*, không phải *từ*: `"máy giặt"` thành `máy` + `giặt`. Với unigram thì
"máy giặt" và "máy lạnh" trùng nhau một nửa. Thêm bigram liền kề (`máy_giặt`)
là cách rẻ nhất để lấy lại ranh giới từ mà không cần bộ tách từ tiếng Việt.

**Thu hẹp phạm vi: +15,8 điểm hit@1** — phần lớn đến từ lớp cải thiện này.
Khi đã biết câu hỏi nói về *máy lạnh* của *Daikin*, lọc tập tài liệu **trước**
khi xếp hạng, và **tính lại IDF trên tập con đó**. Bước tính lại IDF mới là chỗ
quan trọng: trong toàn kho, `E5` là token phổ biến nên IDF thấp; trong riêng tài
liệu Daikin máy lạnh, nó là token phân biệt mạnh.

Khoảng cách hit@1 (0.912) với hit@3 (1.000) chính là phần còn lại để
cross-encoder rerank ăn vào — 5 câu nằm trong top-3 nhưng chưa đứng nhất.

### Nhìn theo độ khó

| | lexical (n=25) | semantic (n=32) |
|---|---|---|
| BM25 unigram | 0.720 | 0.688 |
| \+ bigram | 0.800 | 0.719 |
| \+ thu hẹp phạm vi | 0.920 | 0.906 |

Câu *semantic* (mô tả triệu chứng, không nhắc mã lỗi) khó hơn đúng như dự đoán ở
baseline. Thu hẹp phạm vi gần như xoá sạch khoảng cách đó — vì nó không dựa vào
trùng từ, mà dựa vào việc nhận ra thiết bị đang được hỏi.

---

## 4. Kết quả đo — chọn công cụ

Chọn sai công cụ thì truy hồi tốt đến mấy cũng vô ích: agent trả lời đúng quy
trình nhưng sai việc. 82 câu, bao gồm 5 câu **ngoài phạm vi** mà đáp án đúng là
*không gọi tool nào*.

Báo cáo: `evals/reports/20261122-065214_routing.json`

| Router | tổng | search_products | compare_specs | search_manual | từ chối |
|---|---|---|---|---|---|
| Bộ luật (không LLM) | **0.902** | 1.000 | 1.000 | 0.860 | 1.000 |

Bộ luật này **không phải thứ để đưa vào production**. Nó là **mốc so sánh**.
Khi đo agent dùng LLM, con số trần trụi không nói lên gì: model đạt 0.85 là tốt
hay tệ? Nếu một bộ luật viết trong nửa tiếng cũng đạt 0.90 thì 0.85 của model,
kèm giá tiền và độ trễ, là một thương vụ tệ.

Luật được viết theo **ý định** của câu hỏi, không bám vào từ ngữ cụ thể của tập
đánh giá. Chỉnh luật cho khớp từng câu trong eval set là tự lừa: điểm lên vì
thuộc bài, và con số mất sạch ý nghĩa.

### Tám câu bộ luật thua — và vì sao chúng đáng giá

Cả 8 lỗi đều cùng một kiểu: `search_manual` → chọn nhầm `search_products`.

> *"Laptop HP bật lên nghe tiếng quạt chạy nhưng màn hình tối đen."*
> *"Pin điện thoại Samsung tụt rất nhanh dù không dùng gì nhiều."*
> *"Tủ lạnh Toshiba hay bị đá bám, nghi phần xả đá có vấn đề."*

Không câu nào có mã lỗi, không câu nào chứa từ "lỗi" hay "hỏng". Đây là **mô tả
triệu chứng thuần** — người Việt mô tả hỏng hóc bằng cách phủ định một chức năng
("không lên", "tụt nhanh", "tối đen"), và tổ hợp đó là vô hạn. Thêm luật cho đủ
8 câu này sẽ khớp eval set mà không khái quát được.

Đây chính là ranh giới nơi LLM đáng tiền, và là phép thử đã dựng sẵn: thêm
router dùng model vào `ROUTERS` trong `evals/run_routing.py` rồi so **cùng một
bảng**. Chưa chạy — đang chờ API key.

---

## 5. Tập đánh giá: lần làm đầu đã hỏng

Bản eval set đầu tiên (6 tài liệu, 57 chunk) cho BM25 đạt **hit@5 = 1.000 ở mọi
cấu hình**. Nhìn thì đẹp. Thực ra nó vô dụng: không còn chỗ nào để cải thiện,
nên không chứng minh được bất kỳ thay đổi nào là tốt hơn.

Nguyên nhân: 6 tài liệu, mỗi ngành hàng một cái, nên mã lỗi không bao giờ đụng
nhau — chỉ cần bắt đúng `E5` là xong.

Đã sinh lại thành **45 tài liệu theo từng hãng** với đụng độ cố ý:

| Mã | Máy lạnh | Máy giặt | Tủ lạnh |
|---|---|---|---|
| `E5` | quá dòng máy nén | lỗi cảm biến mực nước | lỗi quạt dàn nóng |
| `E1` | ✓ | — | ✓ |

Thời hạn bảo hành và giờ tổng đài cũng khác nhau theo hãng, nên "tra tài liệu nào"
là câu hỏi có hậu quả thật.

Phát hiện điều này **trước khi** đầu tư nhiều ngày vào rerank và hybrid search là
giá trị lớn nhất của việc dựng eval set trước khi tối ưu.

Hai câu hỏi mơ hồ (chỉ nói "Toshiba" — vừa có tài liệu tủ lạnh vừa có máy giặt)
đã bị loại, và có **bước quét mơ hồ tự động** trong `build_evalset.py` để chúng
không quay lại.

---

## 6. Dữ liệu mô phỏng

Không dùng dữ liệu thật của bất kỳ nhà bán lẻ nào. Sinh xác định (`SEED = 20261121`),
chạy lại cho kết quả giống hệt.

**Giá suy ra từ thông số, không từ phân khúc.** Bản đầu gán phân khúc ngẫu nhiên
rồi sinh giá theo phân khúc, cho ra *"Máy lạnh Midea 1.0 HP — 12,9 triệu"*. Dữ
liệu vô lý làm hỏng chính thứ đang đo: một tool trả giá sai thì không biết agent
dở hay dữ liệu dở.

```python
def price_of(cat, specs, tier, brand):
    if cat == "may-lanh":
        base = _interp({1.0: 7.3, 1.5: 10.5, 2.0: 15.5, 2.5: 19.5},
                       specs["cong_suat_hp"]) * M
        if specs["inverter"]:
            base *= 1.18
    return base * BRAND_FACTOR.get(brand, 1.0)
```

Tên model cũng phải khớp thông số: `("MSAGII-18", 2.0)` — không thể có
*"MSAGII-18 1.0 HP"* khi `18` trong tên nghĩa là 18.000 BTU.

| | |
|---|---|
| SKU | 400, 6 ngành hàng |
| Tài liệu | 45 (theo hãng) → 450 chunk |
| Câu đánh giá | 82 (57 tài liệu · 16 sản phẩm · 4 so sánh · 5 ngoài phạm vi) |

**Chunk theo từng dòng bảng mã lỗi**, không phải cả bảng. Cả bảng thành một chunk
thì truy hồi trả về 40 mã lỗi, model phải tự lọc — và nó sẽ lọc sai. Mỗi chunk
mang tiền tố ngữ cảnh (`"Hướng dẫn máy lạnh Daikin — Bảng mã lỗi"`) để đoạn trích
đứng một mình vẫn đọc được.

---

## 7. Chịu lỗi khi gọi LLM

Ba tầng, xếp từ trong ra ngoài (`llm/anthropic_model.py`):

| Tầng | Cơ chế | Vì sao |
|---|---|---|
| 1 | Retry, backoff cấp số nhân, **chỉ với lỗi tạm thời** | 429 / timeout / 5xx thì thử lại có cơ hội. Lỗi 400 do schema sai thì retry bao nhiêu lần cũng hỏng — sang model kế tiếp ngay |
| 2 | Circular fallback sang model dự phòng | Hết lượt retry của model chính |
| 3 | **Ngân sách thời gian tổng**, bao cả hai tầng trên | Không có nó: 3 model × 3 retry × 30s = **tới 4,5 phút cho một câu hỏi**, trong khi khách đã bỏ đi từ lâu |

Hai chi tiết dễ bỏ sót:

- **`max_retries=0` cho SDK.** Lớp bọc tự lo retry; để SDK retry nữa là retry hai
  tầng lồng nhau — độ trễ nhân lên và rất khó suy luận.
- **Bắt `Exception` rộng ở tầng 2 là cố ý.** Tầng 1 chỉ khớp các kiểu lỗi của
  Anthropic; provider khác, hoặc một bug trong chính lớp bọc, ném kiểu khác.
  Không bắt thì vòng fallback chết thay vì thử model kế tiếp.

Những đường này gần như không test được bằng API thật — không ai ép được API trả
429 ba lần rồi 200. `tests/test_anthropic_model.py` dùng client giả lập, và đây
cũng là những đường dễ hỏng nhất.

### Chuyển đổi định dạng — chỗ sai là 400

Anthropic không dùng trường `tool_calls` phẳng như OpenAI. Ba điều phải đúng, mỗi
điều một test:

- Dùng **content block**, không phải trường `tool_calls`
- Kết quả tool đi trong vai **`user`**, không có vai `tool`
- Nhiều kết quả của **cùng một lượt phải gộp vào MỘT message**

---

## 8. Thiết kế tool

Tool là giao diện giữa model và dữ liệu. Ba lựa chọn đáng nói:

**Thông báo lỗi viết cho model đọc, không phải cho dev đọc log.** Model sẽ đọc
chuỗi này và phải tự sửa ở lượt sau:

```
category 'tulanh' không hợp lệ; nhận một trong:
dien-thoai, laptop, tivi, tu-lanh, may-giat, may-lanh
```

`test_loi_tool_duoc_dua_nguoc_cho_model_sua` kiểm tra đúng vòng đó: model gọi sai
→ nhận lỗi → gọi lại đúng.

**Mô tả tool nhúng danh mục thông số thật theo từng ngành hàng**, nên model không
phải đoán `cong_suat_hp` hay `cong_suat` hay `hp`.

**Tool báo lại phạm vi thực sự đã tìm.** Nếu `search_manual` tự suy ra phạm vi
Daikin mà vẫn báo `pham_vi: null`, model sẽ tin nhầm rằng không còn tài liệu nào
khác — một kiểu nói dối lặng lẽ với chính mình. Có cờ `tu_suy_ra` để phân biệt
phạm vi do model truyền vào với phạm vi hệ thống tự đoán.

**Cơ chế dừng.** Agent dừng khi: trả lời xong, hết `max_steps`, hoặc **gọi lại y
nguyên một lời gọi đã chạy hai lần**. Lần lặp đầu được nhắc nhẹ để model tự thoát;
lần thứ hai thì dừng hẳn và trả câu trả lời thành thật kèm số tổng đài. Thà nói
"chưa tra được" còn hơn bịa.

---

## 9. Quyết định hạ tầng

| Quyết định | Lý do | Đánh đổi |
|---|---|---|
| PostgreSQL + pgvector thay vì vector DB riêng | Một hệ quản trị cho cả dữ liệu quan hệ lẫn vector; vài nghìn chunk thì thừa sức | Không có các tính năng chuyên sâu của vector DB |
| `to_tsvector('simple')` | Postgres **không có** cấu hình text search tiếng Việt | Không stemming, không stopword — phải tự chuẩn hoá ở tầng ứng dụng |
| HNSW thay vì IVFFlat | Recall cao hơn ở cùng tốc độ, không cần train trước | Build index chậm, tốn RAM hơn |
| `VECTOR(1024)` cố định | Khớp BAAI/bge-m3 (đa ngôn ngữ, tiếng Việt tốt) | Đổi model embedding ⇒ phải migration |
| Model vào qua Protocol riêng, không phải Runnable của LangChain | Test chạy bằng model kịch bản sẵn, không cần API key; đổi nhà cung cấp chỉ sửa một lớp bọc | Không dùng sẵn được tiện ích của LangChain |
| `Command(goto=...)` thay vì `add_conditional_edges` | Node tự quyết định đi đâu và cập nhật state trong cùng một giá trị trả về | — |
| Checkpointer là bắt buộc | Không có thì hội thoại nhiều lượt mất trạng thái. Fail hẳn còn hơn im lặng quên lịch sử | — |
| Khai báo `allowed_msgpack_modules` | LangGraph hiện chỉ cảnh báo khi gặp kiểu lạ trong checkpoint, bản sau sẽ **chặn hẳn** | — |

---

## 10. Hạn chế đã biết

Nói thẳng vì một repo không có mục này thường là chưa ai thử nghiêm túc:

- **Dữ liệu mô phỏng**, không phải catalog thật. Con số đo được nói về chất lượng
  hệ thống truy hồi, không nói về hiệu quả kinh doanh.
- **Chưa đo LLM router** so với mốc 0.902 — chờ API key. Đây là phép đo đáng giá
  nhất còn thiếu.
- **Chưa có vector / hybrid search.** Toàn bộ số liệu hiện tại là BM25 thuần.
  Schema pgvector đã sẵn nhưng chưa sinh embedding.
- **Chưa có rerank.** 5 câu nằm top-3 mà chưa đứng nhất là mục tiêu rõ ràng — và
  phải đo **cả recall lẫn độ trễ** tăng thêm, nếu không thì chỉ là khoe một nửa.
- **Chưa có tracing / guardrail.**
- Tập đánh giá do một người viết, nên mang thiên kiến của người đó về cách khách
  đặt câu hỏi.

---

## 11. Bố cục

```
src/app/
  agent/      graph.py (LangGraph) · loop.py (vòng lặp thuần) · routing.py (mốc so sánh)
              prompts.py (có đánh số phiên bản) · protocols.py · stub.py (model kịch bản)
  tools/      base.py (ToolSpec) · catalog_tools.py · manual_tools.py
  retrieval/  lexical.py (BM25) · chunking.py · manual_search.py (thu hẹp phạm vi)
  llm/        anthropic_model.py (retry · fallback · ngân sách thời gian)
evals/        questions.py · metrics.py · run.py · run_routing.py · dataset/ · reports/
tests/        91 test
scripts/      gen_catalog.py · gen_manuals.py · build_evalset.py · chat.py
```

Prompt để ở file riêng và **đánh số phiên bản**; báo cáo eval ghi lại
`PROMPT_VERSION`, nên đọc báo cáo cũ là biết lúc đó dùng prompt nào. Prompt nhúng
giữa hàm thì không ai biết lần sửa nào làm điểm tụt.

Chạy `make test` (dùng `.venv`) thay vì `python3 -m unittest` trực tiếp — nếu
thiếu `langgraph` / `anthropic`, các test đó sẽ **bị bỏ qua trong im lặng**.

---

## 12. Tham khảo

Kiến trúc tham khảo từ
[wassim249/fastapi-langgraph-agent-production-ready-template](https://github.com/wassim249/fastapi-langgraph-agent-production-ready-template)
— mượn pattern retry + circular fallback và cách tổ chức `core/langgraph`.

Repo này khác ở ba điểm, đều là những chỗ template bỏ trống:

| | Template | Repo này |
|---|---|---|
| Tầng truy hồi | không có | BM25 + thu hẹp phạm vi, có đo |
| Đánh giá | LLM chấm trace ngẫu nhiên từ Langfuse (không có đáp án đúng ⇒ không thể so baseline → sau) | 82 câu có ground truth, báo cáo kèm `git_rev` |
| Test | không có thư mục `tests/` | 91 test, gồm test đối chiếu hai lớp điều phối |
