PRAGMA user_version = 4;
BEGIN TRANSACTION;
CREATE TABLE catalog_sources(name TEXT PRIMARY KEY, url TEXT NOT NULL, commit_id TEXT NOT NULL, path TEXT NOT NULL, allow_root INTEGER NOT NULL, files TEXT NOT NULL, added TEXT NOT NULL, updated TEXT NOT NULL);
CREATE TABLE history(id INTEGER PRIMARY KEY, at TEXT, action TEXT, detail TEXT, outcome TEXT, log TEXT);
CREATE TABLE managed(component TEXT, method TEXT, package TEXT, ownership TEXT, version TEXT,
  updated TEXT, PRIMARY KEY(method, package));
CREATE TABLE operations(id INTEGER PRIMARY KEY, run INTEGER NOT NULL REFERENCES history(id), component TEXT NOT NULL,
  method TEXT NOT NULL, package TEXT NOT NULL, action TEXT NOT NULL, version_before TEXT NOT NULL,
  version_after TEXT NOT NULL, outcome TEXT NOT NULL);
CREATE TABLE plans(id TEXT PRIMARY KEY, profile TEXT NOT NULL, body TEXT NOT NULL, created TEXT);
CREATE TABLE profiles(name TEXT PRIMARY KEY, document TEXT NOT NULL, updated TEXT NOT NULL);
INSERT INTO "profiles" VALUES('dev','{
  "schema_version": 2,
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
','2026-12-19T20:02:55+00:00');
INSERT INTO "profiles" VALUES('config','{
  "schema_version": 2,
  "kind": "profile",
  "metadata": {
    "name": "config",
    "description": "Settings of every module"
  },
  "target": {
    "distributions": [
      {
        "id": "ubuntu",
        "releases": [
          "26.04"
        ]
      }
    ],
    "architectures": [
      "amd64"
    ]
  },
  "components": [
    {
      "id": "git",
      "parameters": {
        "default_branch": "trunk",
        "aliases": {
          "st": "status --short"
        }
      }
    },
    {
      "id": "zsh",
      "parameters": {
        "login_shell": true
      }
    }
  ]
}
','2026-12-19T20:02:56+00:00');
CREATE TABLE settings(module TEXT NOT NULL, key TEXT NOT NULL, component TEXT NOT NULL, ownership TEXT NOT NULL, value_hash TEXT NOT NULL, previous TEXT, previous_known INTEGER NOT NULL, sensitivity TEXT NOT NULL, updated TEXT NOT NULL, PRIMARY KEY(module, key));
CREATE INDEX operations_run ON operations(run);
COMMIT;
