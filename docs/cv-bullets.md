# CV bullets — Product Advisor Agent

Nguyên tắc: **mỗi con số trong đây đều có báo cáo đã commit chống lưng** và chạy
lại được bằng `make eval` / `make routing`. Không có số nào ước lượng.

Tránh dùng những từ chưa làm được: *hybrid search*, *rerank*, *production*,
*tracing*. Chưa có thì đừng viết — người phỏng vấn sẽ hỏi.

---

## A. Bản đầy đủ (6 gạch đầu dòng)

**Product Advisor Agent** — Agent tư vấn điện máy / điện thoại · cá nhân · 11/2026
*Python · LangGraph 1.x · Anthropic API · PostgreSQL + pgvector · BM25 · Docker*
`github.com/<user>/product-advisor-agent`

- Nâng độ chính xác truy hồi tài liệu kỹ thuật tiếng Việt **hit@1 0.702 → 0.912,
  MRR 0.795 → 0.953** trên tập đánh giá 82 câu có đáp án, bằng hai bước đo riêng:
  bigram âm tiết (+5,2 điểm) và thu hẹp phạm vi theo ngành hàng/thương hiệu kèm
  **tính lại IDF trên tập con** (+15,8 điểm).

- Tự dựng tập đánh giá có ground truth sau khi phát hiện bản đầu **vô dụng**
  (hit@5 = 1.000 ở mọi cấu hình, không còn chỗ cải thiện); sinh lại corpus 45 tài
  liệu theo từng hãng với **mã lỗi đụng nhau giữa các ngành hàng** (`E5` = quá
  dòng máy nén ở máy lạnh nhưng lỗi cảm biến mực nước ở máy giặt), biến "chọn
  đúng tài liệu" thành bài toán có hậu quả thật.

- Dựng **router bằng luật làm mốc so sánh** — tool-selection accuracy **0.902**
  trên 82 câu, trong đó từ chối câu ngoài phạm vi đạt 1.000 — để biết agent dùng
  LLM có thực sự hơn một bộ luật viết trong nửa tiếng hay không, thay vì báo cáo
  một con số trần trụi không diễn giải được.

- Thiết kế lớp bọc LLM **ba tầng chịu lỗi**: retry chỉ với lỗi tạm thời (429,
  timeout, 5xx), circular fallback giữa các model, và **ngân sách thời gian tổng**
  bao cả hai tầng — nếu thiếu tầng này thì một câu hỏi có thể chiếm tới 4,5 phút
  trước khi báo lỗi.

- Tách **giao diện model riêng** (Protocol) khỏi LangGraph, cho phép **78 unit
  test chạy trong 0,1 giây bằng model kịch bản sẵn, không cần API key** — gồm cả
  các đường gần như không test được bằng API thật (429 ba lần rồi thành công,
  hết ngân sách thời gian).

- Vận hành song song hai lớp điều phối (vòng lặp thuần Python cho eval, LangGraph
  có checkpointer cho hội thoại nhiều lượt) nhưng **dùng chung một hàm thực thi
  tool**, có test đối chiếu ép hai lớp cho cùng chuỗi gọi tool và cùng lý do dừng
  — chặn rủi ro eval đo một đường còn hệ thống chạy đường kia.

---

## B. Bản gọn (3 gạch — CV một trang)

- Nâng **hit@1 0.702 → 0.912 / MRR 0.795 → 0.953** cho truy hồi tài liệu kỹ thuật
  tiếng Việt (82 câu có ground truth) bằng bigram âm tiết + thu hẹp phạm vi có
  tính lại IDF; mọi con số chạy lại được từ repo.

- Dựng tập đánh giá và **router luật làm mốc so sánh (0.902)** trước khi tối ưu —
  phát hiện tập đánh giá đầu không còn chỗ cải thiện và sinh lại corpus có mã lỗi
  đụng nhau giữa các ngành hàng.

- Lớp bọc LLM ba tầng chịu lỗi (retry có chọn lọc · circular fallback · ngân sách
  thời gian tổng) và **78 test chạy không cần API key** nhờ tách giao diện model
  khỏi framework.

---

## C. English (nếu nộp CV tiếng Anh)

**Product Advisor Agent** — Vietnamese retail advisory agent · personal · 11/2026
*Python · LangGraph 1.x · Anthropic API · PostgreSQL/pgvector · BM25 · Docker*

- Raised technical-manual retrieval from **hit@1 0.702 → 0.912, MRR 0.795 → 0.953**
  on an 82-question ground-truth set via syllable bigrams (+5.2 pts) and
  category/brand scope narrowing with **per-subset IDF recomputation** (+15.8 pts).

- Built the evaluation set first and caught that the initial version was
  **useless** (hit@5 = 1.000 across all configurations — no headroom); regenerated
  a 45-document corpus with **error codes that collide across product categories**,
  making document selection consequential.

- Established a **rule-based router as a comparison baseline** (tool-selection
  accuracy **0.902**, 1.000 on out-of-scope refusal) so an LLM agent's score can
  be judged against something, not reported in isolation.

- Designed a **three-tier LLM fault-tolerance wrapper**: retry on transient errors
  only, circular model fallback, and a **total time budget** spanning both —
  without which a single question can consume up to 4.5 minutes before failing.

- Decoupled the model behind a Protocol, letting **78 unit tests run in 0.1s with
  no API key**, including paths untestable against a live API (three rate limits
  then success; time-budget exhaustion).

---

## D. Dòng kỹ năng

**AI/Agent**: LangGraph · Anthropic API (tool use, content blocks) · thiết kế tool &
thông báo lỗi cho model tự sửa · prompt có đánh số phiên bản
**Retrieval**: BM25 (Okapi) · xử lý tiếng Việt (âm tiết, bigram, chuẩn hoá dấu) ·
hit@k / MRR / nDCG · thu hẹp phạm vi + tính lại IDF
**Nền tảng**: Python · FastAPI · PostgreSQL + pgvector (tsvector GIN, HNSW) ·
Docker Compose · unittest

---

## E. Câu hỏi mỗi bullet mời gọi — chuẩn bị trước

| Bullet | Câu sẽ bị hỏi | Trả lời ngắn |
|---|---|---|
| hit@1 0.912 | "Vì sao thu hẹp phạm vi ăn nhiều điểm thế?" | Tính lại IDF trên tập con. Trong toàn kho `E5` phổ biến nên IDF thấp; trong riêng tài liệu Daikin máy lạnh nó phân biệt mạnh. |
| hit@1 0.912 | "Sao không dùng vector search?" | Chưa làm, và nói thẳng là chưa. BM25 đã đạt hit@3 = 1.000 nên chưa chứng minh được vector thêm giá trị — phải đo mới biết. |
| Tập đánh giá hỏng | "Làm sao biết nó vô dụng?" | hit@5 = 1.000 ở **cả ba** cấu hình. Khi mọi thay đổi đều cho cùng kết quả, phép đo không phân biệt được gì. |
| Router 0.902 | "Vậy LLM có hơn không?" | **Chưa đo** — đang chờ key. Phép so đã dựng sẵn, chỉ thêm một router vào `ROUTERS`. 8 câu bộ luật thua đều là mô tả triệu chứng thuần, đó là chỗ LLM đáng tiền. |
| Ba tầng chịu lỗi | "Vì sao không để SDK tự retry?" | Có đặt `max_retries=0`. Để SDK retry nữa là retry hai tầng lồng nhau — độ trễ nhân lên và rất khó suy luận. |
| Hai lớp điều phối | "Sao không bỏ một cái?" | Đó là đánh đổi có ý thức, và rủi ro lệch nhau được chặn bằng `TestParity`. Nếu không giữ được cam kết đó nữa thì nên bỏ một lớp, chứ không để chúng trôi xa trong im lặng. |

---

## F. Ba điều đừng nói trong CV này

1. **Đừng gọi là "production"** — chưa có tracing, guardrail, chưa chạy tải thật.
   Nói "có checkpointer, có chịu lỗi, có test" thì đúng và vẫn mạnh.
2. **Đừng ngụ ý hybrid search đang chạy.** Schema pgvector đã sẵn nhưng số liệu
   hiện tại là BM25 thuần.
3. **Đừng nói dữ liệu thật.** Dữ liệu mô phỏng, sinh xác định. Nói thẳng — và nói
   thêm rằng *vì thế* mới cài được mã lỗi đụng nhau để phép đo có ý nghĩa.
