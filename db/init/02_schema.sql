-- ============================================================
-- Schema cho Product Advisor Agent
--
-- Ghi chu ve tieng Viet: Postgres KHONG co text search config
-- cho tieng Viet. Dung 'simple' (khong stemming, khong stopword)
-- va chuan hoa dau bang unaccent o tang ung dung neu can.
-- Day la mot quyet dinh kien truc -> ghi vao README.
-- ============================================================

-- ---------- San pham ----------
CREATE TABLE IF NOT EXISTS products (
    id          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    sku         TEXT        NOT NULL UNIQUE,
    name        TEXT        NOT NULL,
    brand       TEXT        NOT NULL,
    category    TEXT        NOT NULL,
    price       NUMERIC(14,2),
    specs       JSONB       NOT NULL DEFAULT '{}'::jsonb,
    description TEXT        NOT NULL DEFAULT '',
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    search_tsv  TSVECTOR GENERATED ALWAYS AS (
        to_tsvector('simple',
            coalesce(name,'') || ' ' || coalesce(brand,'') || ' ' ||
            coalesce(category,'') || ' ' || coalesce(description,''))
    ) STORED
);

CREATE INDEX IF NOT EXISTS products_search_idx   ON products USING GIN (search_tsv);
CREATE INDEX IF NOT EXISTS products_name_trgm_idx ON products USING GIN (name gin_trgm_ops);
CREATE INDEX IF NOT EXISTS products_category_idx ON products (category);
CREATE INDEX IF NOT EXISTS products_price_idx    ON products (price);
CREATE INDEX IF NOT EXISTS products_specs_idx    ON products USING GIN (specs jsonb_path_ops);

-- ---------- Tai lieu (manual PDF, bai huong dan) ----------
CREATE TABLE IF NOT EXISTS documents (
    id          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    title       TEXT        NOT NULL,
    source_type TEXT        NOT NULL,              -- pdf | html | manual
    source_uri  TEXT        NOT NULL,
    version     TEXT        NOT NULL DEFAULT 'v1', -- versioning: JD nhac den
    sku         TEXT        REFERENCES products(sku) ON DELETE SET NULL,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (source_uri, version)
);

-- ---------- Chunk da embed ----------
CREATE TABLE IF NOT EXISTS chunks (
    id          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    document_id BIGINT      NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    ord         INT         NOT NULL,
    content     TEXT        NOT NULL,
    token_count INT,
    metadata    JSONB       NOT NULL DEFAULT '{}'::jsonb,
    embedding   VECTOR(1024),
    search_tsv  TSVECTOR GENERATED ALWAYS AS (to_tsvector('simple', coalesce(content,''))) STORED,
    UNIQUE (document_id, ord)
);

CREATE INDEX IF NOT EXISTS chunks_search_idx ON chunks USING GIN (search_tsv);
CREATE INDEX IF NOT EXISTS chunks_doc_idx    ON chunks (document_id);

-- HNSW cho cosine. Tao SAU khi nap du lieu se nhanh hon, nhung
-- de o day cho don gian o giai doan dung khung.
CREATE INDEX IF NOT EXISTS chunks_embedding_idx
    ON chunks USING hnsw (embedding vector_cosine_ops)
    WITH (m = 16, ef_construction = 64);
