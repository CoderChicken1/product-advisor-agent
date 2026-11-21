# Product Advisor Agent

Agent tư vấn sản phẩm điện máy / điện thoại: LangGraph + hybrid RAG trên PostgreSQL.

> Repo đang xây. Bảng số liệu đánh giá sẽ được điền ở sp-12.

## Chạy thử

```bash
cp .env.example .env     # điền LLM_API_KEY
make up                  # dựng Postgres(pgvector) + API
curl localhost:8000/health
```

## Kiến trúc

```
User → FastAPI → LangGraph Agent
                   ├─ tool: search_products   → Postgres (hybrid)
                   ├─ tool: compare_specs     → Postgres (JSONB)
                   └─ tool: search_manual     → chunks (vector + BM25 + rerank)
                 → trả lời kèm trích dẫn nguồn
```

## Quyết định kiến trúc

| Quyết định | Lý do |
|---|---|
| PostgreSQL + pgvector thay vì vector DB riêng | Một hệ quản trị cho cả dữ liệu quan hệ lẫn vector; đủ cho quy mô vài nghìn chunk và bớt một thành phần vận hành |
| `to_tsvector('simple')` cho tiếng Việt | Postgres không có cấu hình text search tiếng Việt. `'simple'` không stemming, không stopword — đổi lại phải tự chuẩn hoá dấu ở tầng ứng dụng |
| HNSW thay vì IVFFlat | Recall cao hơn ở cùng tốc độ truy vấn, không cần train trước; đổi lại build index chậm và tốn RAM hơn |
| `VECTOR(1024)` cố định trong schema | Khớp BAAI/bge-m3 (đa ngôn ngữ, hỗ trợ tiếng Việt tốt). Đổi model embedding ⇒ phải migration |
| Port 5433 ở host | Tránh đụng Postgres cài sẵn trên máy dev |

## Tham khảo

Kiến trúc tham khảo từ [wassim249/fastapi-langgraph-agent-production-ready-template](https://github.com/wassim249/fastapi-langgraph-agent-production-ready-template)
(pattern retry + circular fallback, tổ chức `core/langgraph`).
Repo này khác ở: có tầng retrieval (template không có), eval dựa trên dataset
có ground truth thay vì chấm trace ngẫu nhiên, và có unit test.
