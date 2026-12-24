-- 用户表
CREATE TABLE IF NOT EXISTS sys_user (
    id          BIGINT AUTO_INCREMENT PRIMARY KEY,
    username    VARCHAR(64)  NOT NULL UNIQUE,
    password    VARCHAR(128) NOT NULL,           -- BCrypt 哈希
    nickname    VARCHAR(64),
    role        VARCHAR(16)  DEFAULT 'USER',
    created_at  TIMESTAMP    DEFAULT CURRENT_TIMESTAMP
);

-- 问答历史表
CREATE TABLE IF NOT EXISTS qa_history (
    id              BIGINT AUTO_INCREMENT PRIMARY KEY,
    user_id         BIGINT       NOT NULL,
    query           VARCHAR(2000) NOT NULL,
    answer          CLOB,
    citations       CLOB,                        -- JSON 数组（引用列表）
    retrieved       CLOB,                        -- JSON 数组（检索到的块）
    confidence      DOUBLE,
    should_reject   BOOLEAN      DEFAULT FALSE,
    hallucination_risk BOOLEAN   DEFAULT FALSE,
    created_at      TIMESTAMP    DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_qa_history_user ON qa_history(user_id);

-- 追加列：规则版 Query Rewrite 后实际用于检索的问法
-- 用 ALTER ... IF NOT EXISTS 保证对已存在的库文件也能重复执行
ALTER TABLE qa_history ADD COLUMN IF NOT EXISTS rewritten_query VARCHAR(500);
