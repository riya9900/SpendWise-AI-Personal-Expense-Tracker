-- IF NOT EXISTS means running this again never deletes your data.

CREATE TABLE IF NOT EXISTS categories (
    id    INTEGER PRIMARY KEY,
    name  TEXT NOT NULL,
    type  TEXT NOT NULL CHECK (type IN ('income', 'expense')),
    UNIQUE (name, type),
    UNIQUE (id, type)   -- needed by the foreign key below
);

CREATE TABLE IF NOT EXISTS transactions (
    id              INTEGER PRIMARY KEY,
    type            TEXT NOT NULL CHECK (type IN ('income', 'expense')),
    -- Money is stored in paise: Rs 250.50 is saved as 25050.
    amount_paise    INTEGER NOT NULL
                    CHECK (typeof(amount_paise) = 'integer' AND amount_paise > 0),
    category_id     INTEGER NOT NULL,
    description     TEXT NOT NULL DEFAULT '',
    -- Accepts only real dates written as YYYY-MM-DD.
    -- '+0 days' makes older SQLite versions reject dates like 30 February too.
    txn_date        TEXT NOT NULL CHECK (date(txn_date, '+0 days') IS txn_date),
    payment_method  TEXT,
    category_source TEXT NOT NULL DEFAULT 'user'
                    CHECK (category_source IN ('user', 'model')),
    created_at      TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at      TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    -- The category must exist AND have the same type as the transaction.
    FOREIGN KEY (category_id, type) REFERENCES categories (id, type)
);

CREATE INDEX IF NOT EXISTS idx_txn_date ON transactions (txn_date);
CREATE INDEX IF NOT EXISTS idx_txn_category ON transactions (category_id);
