CREATE TABLE IF NOT EXISTS chat_messages (
    id BIGINT NOT NULL AUTO_INCREMENT,
    user_id BIGINT NOT NULL,
    sender VARCHAR(16) NOT NULL,
    message TEXT NOT NULL,
    intent VARCHAR(64),
    cards_json TEXT,
    sources_json TEXT,
    suggestions_json TEXT,
    ai_powered BIT(1) NOT NULL DEFAULT 0,
    created_at DATETIME(6) NOT NULL,
    PRIMARY KEY (id),
    INDEX idx_chat_messages_user_created (user_id, created_at, id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
