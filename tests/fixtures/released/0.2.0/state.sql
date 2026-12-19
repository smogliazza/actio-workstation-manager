PRAGMA user_version = 1;
BEGIN TRANSACTION;
CREATE TABLE history(id INTEGER PRIMARY KEY, at TEXT, action TEXT, detail TEXT, outcome TEXT);
CREATE TABLE managed(component TEXT, method TEXT, package TEXT, ownership TEXT, version TEXT,
  updated TEXT, PRIMARY KEY(method, package));
CREATE TABLE operations(id INTEGER PRIMARY KEY, run INTEGER NOT NULL REFERENCES history(id), component TEXT NOT NULL,
  method TEXT NOT NULL, package TEXT NOT NULL, action TEXT NOT NULL, version_before TEXT NOT NULL,
  version_after TEXT NOT NULL, outcome TEXT NOT NULL);
CREATE TABLE plans(id TEXT PRIMARY KEY, profile TEXT NOT NULL, body TEXT NOT NULL, created TEXT);
CREATE TABLE profiles(name TEXT PRIMARY KEY, document TEXT NOT NULL, updated TEXT NOT NULL);
INSERT INTO "profiles" VALUES('dev','{
  "schema_version": 1,
  "kind": "profile",
  "metadata": {
    "name": "dev"
  },
  "target": {
    "distributions": [
      {
        "id": "ubuntu",
        "releases": [
          "24.04"
        ]
      }
    ],
    "architectures": [
      "amd64"
    ]
  },
  "stacks": [
    {
      "id": "cli-essentials",
      "version": 1
    }
  ],
  "components": [
    {
      "id": "python3-venv"
    }
  ]
}
','2026-12-19T20:02:49+00:00');
CREATE INDEX operations_run ON operations(run);
COMMIT;
