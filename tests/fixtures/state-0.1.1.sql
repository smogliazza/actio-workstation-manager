-- State database written by Workstation Manager 0.1.1 (store.py at commit bfb5b5f), dumped with iterdump().
-- Used by tests/test_store_migrations.py. PRAGMA user_version is 0 in 0.1.x databases.
BEGIN TRANSACTION;
CREATE TABLE history(id INTEGER PRIMARY KEY, at TEXT, action TEXT, detail TEXT, outcome TEXT);
INSERT INTO "history" VALUES(1,'2026-12-18T14:39:30+00:00','apply','b13ef7f116c0','success');
INSERT INTO "history" VALUES(2,'2026-12-18T14:39:30+00:00','remove','fd-find','success');
CREATE TABLE managed(component TEXT, method TEXT, package TEXT, ownership TEXT, version TEXT,
  updated TEXT, PRIMARY KEY(method, package));
INSERT INTO "managed" VALUES('ripgrep','apt','ripgrep','installed_by_us','15.1.0-1ubuntu1','2026-12-18T14:39:30+00:00');
INSERT INTO "managed" VALUES('jq','apt','jq','preexisting','1.8.1-4ubuntu2.2','2026-12-18T14:39:30+00:00');
CREATE TABLE plans(id TEXT PRIMARY KEY, profile TEXT NOT NULL, body TEXT NOT NULL, created TEXT);
INSERT INTO "plans" VALUES('b13ef7f116c0','demo','{"profile": "demo", "operations": []}','2026-12-18T14:39:30+00:00');
CREATE TABLE profiles(name TEXT PRIMARY KEY, document TEXT NOT NULL, updated TEXT NOT NULL);
INSERT INTO "profiles" VALUES('demo','schema_version: 1
kind: profile
metadata:
  name: demo
components:
- id: ripgrep
','2026-12-18T14:39:30+00:00');
COMMIT;
