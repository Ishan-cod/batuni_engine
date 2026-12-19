-- AI-VUE: user ownership + database-backed question bank.
-- Existing interviews remain valid with user_id = NULL.

CREATE TABLE IF NOT EXISTS users (
    id UUID PRIMARY KEY,
    google_sub VARCHAR(255) NOT NULL UNIQUE,
    email VARCHAR(320) NOT NULL,
    name VARCHAR(255),
    picture TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    last_login_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS ix_users_email ON users (email);

ALTER TABLE interviews
    ADD COLUMN IF NOT EXISTS user_id UUID;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM pg_constraint
        WHERE conname = 'fk_interviews_user_id_users'
          AND conrelid = 'interviews'::regclass
    ) THEN
        ALTER TABLE interviews
            ADD CONSTRAINT fk_interviews_user_id_users
            FOREIGN KEY (user_id)
            REFERENCES users(id)
            ON DELETE SET NULL;
    END IF;
END $$;

CREATE INDEX IF NOT EXISTS ix_interviews_user_id
    ON interviews (user_id);

CREATE INDEX IF NOT EXISTS ix_interviews_user_created_at
    ON interviews (user_id, created_at DESC);

CREATE TABLE IF NOT EXISTS questions (
    question_id VARCHAR(100) NOT NULL,
    version INTEGER NOT NULL,
    status VARCHAR(30) NOT NULL,
    question_type VARCHAR(40) NOT NULL,
    problem_type VARCHAR(40),
    difficulty VARCHAR(20) NOT NULL,
    title VARCHAR(300) NOT NULL,
    topics JSONB NOT NULL DEFAULT '[]'::jsonb,
    duration_minutes INTEGER NOT NULL,
    payload JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT pk_questions PRIMARY KEY (question_id, version)
);

CREATE INDEX IF NOT EXISTS ix_questions_selection
    ON questions (status, question_type, problem_type, difficulty);

CREATE INDEX IF NOT EXISTS ix_questions_status
    ON questions (status);

CREATE INDEX IF NOT EXISTS ix_questions_topics_gin
    ON questions USING GIN (topics);
