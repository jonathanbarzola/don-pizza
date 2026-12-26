CREATE TABLE dialogue (
    conversation_id TEXT PRIMARY KEY REFERENCES conversation,
    state TEXT NOT NULL,
    updated INTEGER NOT NULL
);
CREATE TABLE whatsapp_contact (
    conversation_id TEXT PRIMARY KEY REFERENCES conversation,
    phone_id TEXT NOT NULL,
    last_inbound INTEGER NOT NULL
);
CREATE TABLE order_notice (
    seq INTEGER PRIMARY KEY REFERENCES message,
    order_id TEXT NOT NULL REFERENCES orders,
    state TEXT NOT NULL DEFAULT 'pending',
    attempts INTEGER NOT NULL DEFAULT 0,
    due INTEGER NOT NULL DEFAULT 0,
    expires INTEGER NOT NULL,
    phone_id TEXT NOT NULL,
    outbound TEXT UNIQUE
);
CREATE INDEX notice_state ON order_notice(state,due);
