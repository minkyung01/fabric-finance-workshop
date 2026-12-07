"""Prepare participant workspaces for the Contoso asset management workshop (admin only).

For each participant pNNN this creates (or reuses) workspace ws-pNNN on the given capacity,
imports the 4 notebooks without a Lakehouse binding. Participants create lh_am in chapter 01,
connect the notebooks in chapter 02 and create Eventhouse eh_am in chapter 05
(--with-eventhouse creates it in advance instead). Existing items are reused;
notebooks are only overwritten with --update-notebooks.

--copy-ontology-from <workspace> is a fallback for chapter 03: it copies ont_am from a
rehearsal workspace (for example ws-p011) into each participant workspace that already has
lh_am with the gold tables (after chapter 02). The workspace, Lakehouse and SQL endpoint IDs
in the definition are replaced; the materialized graph is not copied.

Uses the Azure CLI login (az login [--tenant ...]); no secrets are stored.

Examples
    python admin/provision.py --capacity <capacity-id> --participants p011-p022 --users users.csv
    python admin/provision.py --capacity <capacity-id> --participants p011-p013 --dry-run
    python admin/provision.py --capacity <capacity-id> --participants p011 --update-notebooks
    python admin/provision.py --capacity <capacity-id> --participants p012-p013 --copy-ontology-from ws-p011

users.csv (optional): participant,upn   e.g.  p011,p011@contoso.com
"""
import argparse
import base64
import csv
import json
import re
import shutil
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
API = "https://api.fabric.microsoft.com/v1"
NOTEBOOKS = ["01_ingest_validate", "02_answers", "03_risk_event", "nb_apply_decision"]
EVENTHOUSE = "eh_am"
LAKEHOUSE = "lh_am"
ONTOLOGY = "ont_am"
_tokens = {}


def token(resource, tenant):
    if resource not in _tokens or _tokens[resource][1] < time.time() + 300:
        az = shutil.which("az") or "az"
        cmd = [az, "account", "get-access-token", "--resource", resource, "-o", "json"]
        if tenant:
            cmd += ["--tenant", tenant]
        out = json.loads(subprocess.check_output(cmd, shell=False))
        _tokens[resource] = (out["accessToken"], out.get("expires_on") or time.time() + 3000)
    return _tokens[resource][0]


class Fabric:
    def __init__(self, tenant, dry_run):
        self.tenant, self.dry_run = tenant, dry_run

    def call(self, method, url, body=None, raw=None, resource="https://api.fabric.microsoft.com", ctype="application/json"):
        url = url if url.startswith("http") else API + url
        data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
        for _ in range(8):
            req = urllib.request.Request(url, method=method, data=data, headers={
                "Authorization": "Bearer " + token(resource, self.tenant), "Content-Type": ctype})
            try:
                with urllib.request.urlopen(req) as r:
                    return r.status, dict(r.headers), r.read()
            except urllib.error.HTTPError as e:
                if e.code == 429:
                    time.sleep(int(e.headers.get("Retry-After", 10)))
                    continue
                return e.code, dict(e.headers), e.read()
        raise RuntimeError(f"Throttled: {method} {url}")

    def lro(self, method, url, body=None):
        status, headers, payload = self.call(method, url, body)
        if status != 202:
            return status, json.loads(payload) if payload else {}
        location = headers.get("Location")
        while True:
            time.sleep(min(int(headers.get("Retry-After", 3) or 3), 10))
            status, headers, payload = self.call("GET", location)
            state = json.loads(payload or b"{}")
            if state.get("status") in ("Succeeded", "Failed", "Undefined", "Cancelled"):
                if state["status"] != "Succeeded":
                    return 500, state
                status, _, payload = self.call("GET", location.rstrip("/") + "/result")
                return 200, json.loads(payload) if payload else state

    def get_all(self, url):
        items = []
        while url:
            status, _, payload = self.call("GET", url)
            data = json.loads(payload)
            if status >= 300:
                raise RuntimeError(f"{status} {data}")
            items += data.get("value", [])
            url = data.get("continuationUri")
        return items

    def change(self, label, method, url, body=None):
        if self.dry_run:
            print(f"  [dry-run] {label}")
            return 200, {"id": "00000000-0000-0000-0000-000000000000"}
        status, result = self.lro(method, url, body)
        if status >= 300:
            raise RuntimeError(f"{label} failed: {status} {json.dumps(result, ensure_ascii=False)[:600]}")
        print(f"  {label}")
        return status, result


def participants(spec):
    result = []
    for part in spec.split(","):
        part = part.strip()
        if "-" in part:
            first, last = part.split("-")
            width = len(first) - 1
            result += [f"p{n:0{width}d}" for n in range(int(first[1:]), int(last[1:]) + 1)]
        elif part:
            result.append(part)
    return result


def ensure_eventhouse(fab, ws, items):
    eventhouse = items.get(("Eventhouse", EVENTHOUSE))
    if eventhouse:
        print(f"  eventhouse {EVENTHOUSE} exists")
    else:
        _, created = fab.change(f"create eventhouse {EVENTHOUSE}", "POST", f"/workspaces/{ws}/eventhouses",
                                {"displayName": EVENTHOUSE, "description": "Limit risk events for the Operations agent"})
        if fab.dry_run:
            return
        eventhouse = created["id"]
    # The notebooks query the KQL database named after the eventhouse; it is normally created with it.
    databases = fab.get_all(f"/workspaces/{ws}/kqlDatabases")
    if not any(d["displayName"] == EVENTHOUSE for d in databases):
        fab.change(f"create KQL database {EVENTHOUSE}", "POST", f"/workspaces/{ws}/kqlDatabases",
                   {"displayName": EVENTHOUSE,
                    "creationPayload": {"databaseType": "ReadWrite", "parentEventhouseItemId": eventhouse}})


def sql_endpoint(fab, ws, lakehouse):
    status, _, payload = fab.call("GET", f"/workspaces/{ws}/lakehouses/{lakehouse}")
    if status >= 300:
        raise RuntimeError(f"lakehouse {lakehouse}: {status} {payload[:300]!r}")
    return (json.loads(payload).get("properties") or {}).get("sqlEndpointProperties") or {}


def replace_ids(text, mapping):
    for old, new in mapping.items():
        text = re.sub(re.escape(old), lambda _m, new=new: new, text, flags=re.IGNORECASE)
    return text


def copy_ontology(fab, ws, name, items, source_name, workspaces):
    if ("Ontology", ONTOLOGY) in items:
        print(f"  {ONTOLOGY} exists; not copied")
        return
    lakehouse = items.get(("Lakehouse", LAKEHOUSE))
    if not lakehouse:
        raise RuntimeError(f"{name} has no {LAKEHOUSE}. Run --copy-ontology-from after chapter 02 (gold tables).")
    source = workspaces.get(source_name)
    if not source:
        raise RuntimeError(f"source workspace {source_name} not found")
    source_items = {(i["type"], i["displayName"]): i["id"] for i in fab.get_all(f"/workspaces/{source}/items")}
    source_ontology = source_items.get(("Ontology", ONTOLOGY))
    source_lakehouse = source_items.get(("Lakehouse", LAKEHOUSE))
    if not source_ontology or not source_lakehouse:
        raise RuntimeError(f"{source_name} needs both {ONTOLOGY} and {LAKEHOUSE}")
    if fab.dry_run:
        print(f"  [dry-run] copy ontology {ONTOLOGY} from {source_name}")
        return
    status, result = fab.lro("POST", f"/workspaces/{source}/items/{source_ontology}/getDefinition")
    if status >= 300:
        raise RuntimeError(f"getDefinition {ONTOLOGY} in {source_name} failed: {status} {json.dumps(result)[:600]}")
    mapping = {source: ws, source_lakehouse: lakehouse}
    source_sql, target_sql = sql_endpoint(fab, source, source_lakehouse), sql_endpoint(fab, ws, lakehouse)
    for key in ("id", "connectionString"):
        if source_sql.get(key) and target_sql.get(key):
            mapping[source_sql[key]] = target_sql[key]
    mapping[source_name] = name
    others = {i for i in source_items.values() if i not in mapping}
    parts = []
    for part in result["definition"]["parts"]:
        if part["path"] == ".platform":
            continue
        text = replace_ids(base64.b64decode(part["payload"]).decode("utf-8"), mapping)
        left = sorted(i for i in others if i.lower() in text.lower())
        if left:
            print(f"  warning: {part['path']} still references {source_name} items {', '.join(left)}")
        parts.append({"path": part["path"], "payload": base64.b64encode(text.encode("utf-8")).decode(),
                      "payloadType": "InlineBase64"})
    definition = {"parts": parts}
    if result["definition"].get("format"):
        definition["format"] = result["definition"]["format"]
    fab.change(f"copy ontology {ONTOLOGY} from {source_name}", "POST", f"/workspaces/{ws}/items",
               {"displayName": ONTOLOGY, "type": "Ontology", "definition": definition})


def provision(fab, pid, args, users):
    name = f"{args.prefix}{pid}"
    print(f"{pid}: {name}")
    workspaces = {w["displayName"]: w["id"] for w in fab.get_all("/workspaces")}
    ws = workspaces.get(name)
    if not ws:
        _, created = fab.change("create workspace", "POST", "/workspaces",
                                {"displayName": name, "capacityId": args.capacity,
                                 "description": "Contoso asset management hands-on workshop"})
        ws = created["id"]
    else:
        print("  workspace exists")
    if fab.dry_run and ws.startswith("0000"):
        for nb_name in NOTEBOOKS:
            print(f"  [dry-run] import notebook {nb_name} (unbound)")
        if args.with_eventhouse:
            print(f"  [dry-run] create eventhouse {EVENTHOUSE} (with KQL database {EVENTHOUSE})")
        if args.copy_ontology_from:
            print(f"  [dry-run] copy ontology {ONTOLOGY} from {args.copy_ontology_from}"
                  f" (requires {LAKEHOUSE} with gold tables after chapter 02)")
        return

    if pid in users:
        upn = users[pid]
        az = shutil.which("az") or "az"
        oid = subprocess.check_output([az, "ad", "user", "show", "--id", upn, "--query", "id", "-o", "tsv"]).decode().strip()
        roles = fab.get_all(f"/workspaces/{ws}/roleAssignments")
        if not any(r["principal"]["id"] == oid for r in roles):
            fab.change(f"assign {args.role} to {upn}", "POST", f"/workspaces/{ws}/roleAssignments",
                       {"principal": {"id": oid, "type": "User"}, "role": args.role})

    items = {(i["type"], i["displayName"]): i["id"] for i in fab.get_all(f"/workspaces/{ws}/items")}

    for nb_name in NOTEBOOKS:
        exists = ("Notebook", nb_name) in items
        if exists and not args.update_notebooks:
            continue
        notebook = json.loads((ROOT / "notebooks" / f"{nb_name}.ipynb").read_text(encoding="utf-8"))
        payload = base64.b64encode(json.dumps(notebook, ensure_ascii=False).encode("utf-8")).decode()
        definition = {"format": "ipynb", "parts": [
            {"path": "notebook-content.ipynb", "payload": payload, "payloadType": "InlineBase64"}]}
        if exists:
            fab.change(f"update notebook {nb_name}", "POST",
                       f"/workspaces/{ws}/items/{items[('Notebook', nb_name)]}/updateDefinition", {"definition": definition})
        else:
            fab.change(f"import notebook {nb_name}", "POST", f"/workspaces/{ws}/notebooks",
                       {"displayName": nb_name, "definition": definition})

    if args.with_eventhouse:
        ensure_eventhouse(fab, ws, items)
    if args.copy_ontology_from:
        copy_ontology(fab, ws, name, items, args.copy_ontology_from, workspaces)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--capacity", required=True, help="Fabric capacity ID for new workspaces")
    parser.add_argument("--participants", required=True, help="e.g. p011-p022 or p011,p015")
    parser.add_argument("--users", help="CSV with participant,upn to grant workspace access")
    parser.add_argument("--role", default="Contributor", choices=["Admin", "Member", "Contributor"])
    parser.add_argument("--prefix", default="ws-", help="workspace name prefix (default ws-)")
    parser.add_argument("--tenant", help="tenant for az get-access-token")
    parser.add_argument("--update-notebooks", action="store_true", help="overwrite existing notebooks")
    parser.add_argument("--with-eventhouse", action="store_true",
                        help=f"also create Eventhouse {EVENTHOUSE} (participants normally create it in chapter 05)")
    parser.add_argument("--copy-ontology-from", metavar="WORKSPACE",
                        help=f"copy {ONTOLOGY} from this workspace (e.g. ws-p011) after chapter 02")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    users = {}
    if args.users:
        with open(args.users, encoding="utf-8-sig") as f:
            users = {row["participant"].strip(): row["upn"].strip() for row in csv.DictReader(f)}
    fab = Fabric(args.tenant, args.dry_run)
    for pid in participants(args.participants):
        provision(fab, pid, args, users)


if __name__ == "__main__":
    main()
