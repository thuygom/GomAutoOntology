#!/usr/bin/env python3
"""Reproduce the Codex-authored PoC; never calls a model API."""

import argparse
from datetime import datetime, timezone
import hashlib
import http.cookiejar
import json
import os
from pathlib import Path
import secrets
import subprocess
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parents[1]


def compose(*args, input=None, check=True):
    result = subprocess.run(
        ["docker", "compose", *args], cwd=ROOT, input=input,
        text=True, capture_output=True,
    )
    if check and result.returncode:
        raise RuntimeError(result.stderr.strip())
    return result


def env_values(path):
    # These templates use literal, unquoted KEY=value lines (no shell expansion).
    return dict(line.split("=", 1) for line in path.read_text().splitlines()
                if line.strip() and not line.lstrip().startswith("#"))


def init():
    path = ROOT / ".env"
    if path.exists():
        print(".env already exists; preserved.")
        return
    content = (ROOT / ".env.example").read_text()
    while "GENERATE_LOCALLY" in content:
        content = content.replace("GENERATE_LOCALLY", secrets.token_urlsafe(32), 1)
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
        f.write(content)
    print("Created .env (0600). Credentials stay in this ignored file.")


def psql(sql, *, check=True):
    return compose("exec", "-T", "postgres", "psql", "-X", "-qAt",
                   "-v", "ON_ERROR_STOP=1", "-U", "gom_reader", "-d", "gom_demo",
                   input=sql, check=check)


def rows(sql):
    query = sql.strip().removesuffix(";")
    return json.loads(psql(
        "SELECT COALESCE(json_agg(row_to_json(r)), '[]'::json) FROM ("
        + query + ") r;"
    ).stdout)


class Catalog:
    def __init__(self):
        env = env_values(ROOT / ".env")
        self.base = env["APP_URL"].rstrip("/")
        if self.base != "http://localhost:19300":
            raise ValueError("This PoC helper only manages http://localhost:19300")
        self.client = urllib.request.build_opener(
            urllib.request.ProxyHandler({}),
            urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()),
        )
        self.request("/api/auth/sign-in/email", {
            "email": env["AUTO_ONTOLOGY_ADMIN_EMAIL"],
            "password": env["AUTO_ONTOLOGY_ADMIN_PASSWORD"],
        })

    def request(self, path, body=None, *, raw=False):
        data = body if isinstance(body, bytes) else (
            json.dumps(body).encode() if body is not None else None
        )
        request = urllib.request.Request(self.base + path, data=data, headers={
            "Content-Type": "application/x-yaml" if isinstance(body, bytes) else "application/json",
            "Origin": self.base,
        })
        try:
            with self.client.open(request, timeout=60) as response:
                content = response.read()
        except urllib.error.HTTPError as exc:
            # Do not echo response bodies: auth errors can contain credentials.
            raise RuntimeError(f"{request.get_method()} {path}: HTTP {exc.code}") from None
        return content if raw else json.loads(content)


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")


def parse_yaml(content):
    # Reuse PyYAML already installed in NVIDIA's image.
    return json.loads(compose(
        "exec", "-T", "auto-ontology", "python", "-c",
        "import sys,json,yaml; print(json.dumps(yaml.safe_load(sys.stdin)))",
        input=content.decode(),
    ).stdout)


def bindings(doc):
    """Names scoped by parent identify entities; all references remain checked."""
    pairs = []
    for db in doc["data_layer"]["databases"]:
        db_key = "database/" + db["schemas"][0]["database_name"]
        pairs.append((db_key, db["id"]))
        for schema in db["schemas"]:
            schema_key = db_key + "/schema/" + schema["name"]
            pairs.append((schema_key, schema["id"]))
            for table in schema["tables"]:
                table_key = schema_key + "/table/" + table["name"]
                pairs.append((table_key, table["id"]))
                pairs.extend((table_key + "/column/" + c["name"], c["id"]) for c in table["columns"])
    for term in doc["semantic_layer"]["terms"]:
        key = "term/" + term["name"]
        pairs.append((key, term["id"]))
        pairs.extend((key + "/attribute/" + a["name"], a["id"]) for a in term["columns_attributes"])
    for source, attrs in doc["semantic_layer"]["sql_attributes"].items():
        pairs.extend(("sql/" + source + "/" + a["name"], a["id"]) for a in attrs)
    pairs.extend(("analysis/" + a["name"], a["id"]) for a in doc["semantic_layer"]["custom_analyses"])
    if len(dict(pairs)) != len(pairs) or len({v for _, v in pairs}) != len(pairs):
        raise ValueError("Ambiguous names or duplicate entity IDs")
    return dict(pairs)


def canonical(value, id_map, field=None):
    if isinstance(value, dict):
        return {k: canonical(v, id_map, k) for k, v in value.items()}
    if isinstance(value, list):
        return sorted((canonical(v, id_map, field) for v in value),
                      key=lambda v: json.dumps(v, sort_keys=True))
    if isinstance(value, str) and (field == "id" or str(field).endswith("_id")
                                   or field in ("represents", "sql_column_is")):
        return id_map.get(value, value)
    return value


def compare_models(expected, actual):
    left, right = bindings(expected), bindings(actual)
    if left.keys() != right.keys():
        raise AssertionError("Exported entities differ from the authored model")
    mapping = {left[key]: right[key] for key in left}
    if canonical(expected, mapping) != canonical(actual, {}):
        raise AssertionError("Exported properties or relationships differ; inspect .runtime exports")
    return mapping


def export_model(api):
    return api.request("/api/model/export", {"databases": [], "format": "auto_ontology"}, raw=True)


def import_model():
    api = Catalog()
    runtime = ROOT / ".runtime"
    runtime.mkdir(exist_ok=True)
    before = export_model(api)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    (runtime / f"before-{stamp}.yaml").write_bytes(before)
    existing = parse_yaml(before)
    if any(s["database_name"] != "gom_demo"
           for d in existing["data_layer"]["databases"] for s in d["schemas"]):
        raise ValueError("Refusing to import into a catalog with other source databases")
    payload = (ROOT / "ontology/model.json").read_bytes()
    result = api.request("/api/model/import?replace=false&embed=false", payload)
    if result.get("success") is not True:
        raise RuntimeError("Import did not report success")
    after = export_model(api)
    (runtime / "after-import.yaml").write_bytes(after)
    persisted = parse_yaml(after)
    compare_models(json.loads(payload), persisted)
    if existing["data_layer"]["databases"]:
        mapping = compare_models(existing, persisted)
        if any(old != new for old, new in mapping.items()):
            raise AssertionError("Re-import changed existing entity IDs")
    print("Imported with replace=false, embed=false; full model readback matches.")


def verify():
    if (ROOT / ".env.api").exists():
        raise ValueError("Direct-mode verification requires .env.api to be absent; keep API experiments separate")
    model = json.loads((ROOT / "ontology/model.json").read_text())
    api = Catalog()
    exported = export_model(api)
    actual = parse_yaml(exported)
    identity_map = compare_models(model, actual)
    source = rows((ROOT / "scripts/schema.sql").read_text())
    if source != json.loads((ROOT / "results/source-schema.json").read_text()):
        raise AssertionError("Live source schema drifted")
    if rows((ROOT / "scripts/foreign_keys.sql").read_text()) != json.loads((ROOT / "results/source-foreign-keys.json").read_text()):
        raise AssertionError("Live source foreign keys drifted")
    cases = json.loads((ROOT / "fixtures/cases.json").read_text())
    results = []
    for case in cases:
        actual_rows = rows(case["sql"])
        results.append({"id": case["id"], "passed": actual_rows == case["expected"], "actual": actual_rows})
    if not all(r["passed"] for r in results):
        raise AssertionError(f"SQL result mismatch: {results}")
    metric = actual["semantic_layer"]["sql_attributes"]["manual"][0]
    api.request("/api/sql-attributes/validate", {
        "expression": metric["sql"], "term_id": metric["term_id"], "attribute_id": metric["id"],
    })
    try:
        api.request("/api/sql-attributes/validate", {"expression": "SELECT missing_amount FROM public.order_items"})
    except RuntimeError as exc:
        if "HTTP 422" not in str(exc):
            raise
    else:
        raise AssertionError("Invalid column was accepted")
    denied = psql("BEGIN READ WRITE; UPDATE public.customers SET region=region WHERE FALSE; ROLLBACK;", check=False)
    if denied.returncode == 0 or "permission denied" not in denied.stderr:
        raise AssertionError("Reader must have no UPDATE privilege even in a read-write transaction")
    denied_catalog = compose("exec", "-T", "postgres", "psql", "-X", "-U", "gom_reader", "-d", "auto_ontology",
                             input="SELECT 1;", check=False)
    if denied_catalog.returncode == 0 or "permission denied" not in denied_catalog.stderr:
        raise AssertionError("Source reader must not access the catalog database")
    # Same IDs must survive another read; imports may assign IDs only once.
    if canonical(actual, {}) != canonical(parse_yaml(export_model(api)), {}):
        raise AssertionError("Catalog changed between reads")
    anonymous = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        anonymous.open(urllib.request.Request(api.base + "/api/model/export",
                       data=b'{"databases":[],"format":"auto_ontology"}',
                       headers={"Content-Type": "application/json"}), timeout=10)
    except urllib.error.HTTPError as exc:
        if exc.code not in (401, 403):
            raise
    else:
        raise AssertionError("Unauthenticated model export was accepted")
    graph = api.request("/api/exploration/semantic-graph")
    write_json(ROOT / "results/model-readback.json", actual)
    write_json(ROOT / "results/semantic-graph.json", graph)
    receipt = {
        "verified_at_utc": datetime.now(timezone.utc).isoformat(),
        "mode": "codex-extension-authored; PostgreSQL execution; NVIDIA model import/readback",
        "model_api_calls": 0, "embedding_indexed": False, "blind_model_benchmark": False,
        "model_sha256": hashlib.sha256((ROOT / "ontology/model.json").read_bytes()).hexdigest(),
        "export_sha256": hashlib.sha256(exported).hexdigest(),
        "entity_id_mapping": identity_map, "readback_matches": True,
        "sql_cases": results, "metric_validation": "passed",
        "invalid_column_rejected": True, "reader_write_rejected": True,
        "reader_catalog_access_rejected": True,
        "anonymous_export_rejected": True,
    }
    write_json(ROOT / "results/codex-direct.json", receipt)
    print(f"{len(results)}/{len(cases)} SQL cases passed; model readback, metric, invalid-column and reader checks passed.")


def api_check():
    config = env_values(ROOT / ".env.api")
    prefixes = ["DEFAULT_MODELS", "EMBED"]
    if config.get("RERANK_MODEL", "not-configured") != "not-configured":
        prefixes.append("RERANK")
    for prefix in prefixes:
        for field in ("API_KEY", "ENDPOINT", "MODEL"):
            name = f"{prefix}_{field}"
            value = config.get(name, "")
            if not value or value == "not-configured" or value.startswith("REPLACE_"):
                raise ValueError(f"Set {name} in .env.api")
        if not config[f"{prefix}_ENDPOINT"].startswith("https://"):
            raise ValueError(f"{prefix}_ENDPOINT must use HTTPS for these cloud templates")
    print("API configuration fields are present. No network/model call was made.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = {"init": init, "import-model": import_model, "verify": verify, "api-check": api_check}
    parser.add_argument("command", choices=commands)
    args = parser.parse_args()
    commands[args.command]()


if __name__ == "__main__":
    main()
