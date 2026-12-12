\connect identity_db

CREATE TABLE IF NOT EXISTS identities (
    id              SERIAL PRIMARY KEY,
    employee_id     VARCHAR(50) UNIQUE NOT NULL,
    first_name      VARCHAR(100) NOT NULL,
    last_name       VARCHAR(100) NOT NULL,
    email           VARCHAR(200) NOT NULL,
    department      VARCHAR(100),
    job_title       VARCHAR(100),
    manager_email   VARCHAR(200),
    status          VARCHAR(20) NOT NULL DEFAULT 'pending', -- pending|active|disabled
    hr_event        VARCHAR(20),                             -- joiner|mover|leaver
    keycloak_user_id VARCHAR(100),
    created_at      TIMESTAMP NOT NULL DEFAULT now(),
    updated_at      TIMESTAMP NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS entitlements (
    id              SERIAL PRIMARY KEY,
    identity_id     INTEGER REFERENCES identities(id) ON DELETE CASCADE,
    target_system   VARCHAR(50) NOT NULL,   -- keycloak|dummy-downstream
    role_or_group   VARCHAR(100) NOT NULL,
    granted_at      TIMESTAMP,
    revoked_at      TIMESTAMP
);

CREATE TABLE IF NOT EXISTS approval_requests (
    id              SERIAL PRIMARY KEY,
    identity_id     INTEGER REFERENCES identities(id) ON DELETE CASCADE,
    requested_action VARCHAR(50) NOT NULL,  -- provision|deprovision|role_change
    target_system   VARCHAR(50) NOT NULL,
    role_or_group   VARCHAR(100),
    status          VARCHAR(20) NOT NULL DEFAULT 'pending', -- pending|approved|rejected
    approver_email  VARCHAR(200),
    decided_at      TIMESTAMP,
    created_at      TIMESTAMP NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS audit_log (
    id              SERIAL PRIMARY KEY,
    identity_id     INTEGER REFERENCES identities(id) ON DELETE SET NULL,
    action          VARCHAR(100) NOT NULL,
    detail          TEXT,
    actor           VARCHAR(100),           -- system|approver email|admin
    created_at      TIMESTAMP NOT NULL DEFAULT now()
);
