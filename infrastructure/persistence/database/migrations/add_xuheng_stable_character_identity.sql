BEGIN IMMEDIATE;

CREATE TABLE xh_rule_profiles_identity (
    novel_id TEXT NOT NULL REFERENCES novels(id) ON DELETE CASCADE,
    id TEXT NOT NULL,
    name TEXT NOT NULL,
    character_id TEXT,
    PRIMARY KEY (novel_id,id)
);
CREATE UNIQUE INDEX idx_xh_rule_character ON xh_rule_profiles_identity(novel_id,character_id)
    WHERE character_id IS NOT NULL;
CREATE TABLE xh_rule_terms_identity (
    novel_id TEXT NOT NULL, profile_id TEXT NOT NULL,
    category TEXT NOT NULL CHECK(category IN ('aliases','allowed_magic','forbidden_actions')),
    value TEXT NOT NULL,
    PRIMARY KEY (novel_id,profile_id,category,value),
    FOREIGN KEY (novel_id,profile_id) REFERENCES xh_rule_profiles_identity(novel_id,id) ON DELETE CASCADE
);
CREATE TABLE xh_rule_facts_identity (
    novel_id TEXT NOT NULL, profile_id TEXT NOT NULL, position INTEGER NOT NULL, text TEXT NOT NULL,
    PRIMARY KEY (novel_id,profile_id,position),
    FOREIGN KEY (novel_id,profile_id) REFERENCES xh_rule_profiles_identity(novel_id,id) ON DELETE CASCADE
);

INSERT INTO xh_rule_profiles_identity(novel_id,id,name) SELECT novel_id,id,name FROM xh_rule_profiles;
INSERT INTO xh_rule_terms_identity SELECT novel_id,profile_id,category,value FROM xh_rule_terms;
INSERT INTO xh_rule_facts_identity SELECT novel_id,profile_id,position,text FROM xh_rule_facts;
DROP TABLE xh_rule_terms;
DROP TABLE xh_rule_facts;
DROP TABLE xh_rule_profiles;
ALTER TABLE xh_rule_profiles_identity RENAME TO xh_rule_profiles;
ALTER TABLE xh_rule_terms_identity RENAME TO xh_rule_terms;
ALTER TABLE xh_rule_facts_identity RENAME TO xh_rule_facts;

CREATE TABLE xh_character_aliases (
    novel_id TEXT NOT NULL REFERENCES novels(id) ON DELETE CASCADE,
    character_id TEXT NOT NULL, alias TEXT NOT NULL,
    PRIMARY KEY(novel_id,character_id,alias)
);
CREATE TABLE xh_character_redirects (
    novel_id TEXT NOT NULL REFERENCES novels(id) ON DELETE CASCADE,
    old_id TEXT NOT NULL, current_id TEXT NOT NULL,
    PRIMARY KEY(novel_id,old_id),
    CHECK(old_id<>current_id)
);
CREATE TABLE xh_rule_profile_redirects (
    novel_id TEXT NOT NULL REFERENCES novels(id) ON DELETE CASCADE,
    old_id TEXT NOT NULL, current_id TEXT NOT NULL,
    PRIMARY KEY(novel_id,old_id),
    CHECK(old_id<>current_id)
);
CREATE TABLE xh_character_operations (
    novel_id TEXT NOT NULL REFERENCES novels(id) ON DELETE CASCADE,
    request_id TEXT NOT NULL,
    kind TEXT NOT NULL CHECK(kind IN ('rename','merge','undo')),
    source_id TEXT NOT NULL, target_id TEXT,
    request_json TEXT NOT NULL,
    changes_json TEXT NOT NULL,
    footprint_json TEXT NOT NULL,
    undone_by TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY(novel_id,request_id)
);

COMMIT;
