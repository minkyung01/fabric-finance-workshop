"""Offline consistency checks for the workshop kit.

Run: python -m unittest discover -s tests -v

The scenario is recomputed from admin/postgres/build_sql.py and compared with the generated SQL and
notebooks, the expected answers and tables in the docs, and the admin scripts. Nothing here connects
to Azure or Fabric.
"""
from __future__ import annotations

import ast
import base64
import contextlib
import csv
import datetime as dt
import hashlib
import importlib.util
import io
import json
import os
import re
import shutil
import struct
import sys
import tempfile
import textwrap
import types
import unittest
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]


def load(name, rel):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


provision = load("provision", "admin/provision.py")
build_sql = load("build_sql", "admin/postgres/build_sql.py")
create_logins = load("create_logins", "admin/postgres/create_logins.py")  # imports provision.participants
build_notebooks = load("build_notebooks", "tools/build_notebooks.py")

DATA = build_sql.build_dataset()
SEC, FUNDS, HOLDINGS = DATA["securities"], DATA["funds"], DATA["holdings"]
BASE = build_sql.BASE_DATE
ISSUER = build_sql.ISSUER_BY_ID
SEC_LIMIT = next(r[4] for r in build_sql.LIMIT_RULES if r[2] == "종목")
TAILSPIN = next(i for i, v in ISSUER.items() if v["issuer_name"] == "Tailspin건설")
DOCS = sorted((ROOT / "docs").glob("*.md"))
NOTEBOOKS = provision.NOTEBOOKS

# Words that must never appear in the kit (the real customer it was first prepared for and the kit it
# was copied from). Only SHA-256 digests of the lowercase words are stored so the words themselves
# never appear in the repository: (characters, length, digest).
FORBIDDEN = [
    ("[가-힣]", 4, "5afbb05a4ee92ee56be2b7d62154432e1a2d9753b4db5e62b128540c97357d4f"),
    ("[a-z]", 5, "d37e277c109cdb22dc02847bd3d2d17754b23054ef11d97d0c9267835226f735"),
    ("[a-z]", 3, "8a1de20d6c37c303b2303768d62013a6495c04fe546be635b3f1ad377e97cd9f"),
]


# ---------------------------------------------------------------- helpers

def read(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


def doc(prefix):
    return next(p for p in DOCS if p.name.startswith(prefix))


def cells(line):
    parts = re.split(r"(?<!\\)\|", line.strip())[1:-1]
    return [p.replace("\\|", "|").replace("`", "").strip() for p in parts]


def table_rows(text, header):
    """Rows of the Markdown table whose header matches (backticks and indentation are ignored)."""
    want = cells(header)
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if line.strip().startswith("|") and cells(line) == want:
            rows = []
            for row in lines[i + 2:]:
                if not row.strip().startswith("|"):
                    break
                rows.append(cells(row))
            return rows
    raise AssertionError(f"table not found: {header}")


def without_fences(text):
    """Replaces fenced code blocks with blank lines so prose checks skip code."""
    out, fenced = [], False
    for line in text.splitlines():
        if line.strip().startswith("```"):
            fenced = not fenced
            out.append("")
        else:
            out.append("" if fenced else line)
    return "\n".join(out)


def fenced_blocks(text):
    blocks, current = [], None
    for line in text.splitlines():
        if line.strip().startswith("```"):
            if current is None:
                current = []
            else:
                blocks.append(textwrap.dedent("\n".join(current)))
                current = None
        elif current is not None:
            current.append(line)
    return blocks


def notebook(name):
    return json.loads((ROOT / "notebooks" / f"{name}.ipynb").read_text(encoding="utf-8"))


def code_of(name):
    return "\n\n".join("".join(c["source"]) for c in notebook(name)["cells"] if c["cell_type"] == "code")


def markdown_of(name):
    return ["".join(c["source"]) for c in notebook(name)["cells"] if c["cell_type"] == "markdown"]


def parameters(name):
    cells_ = [c for c in notebook(name)["cells"] if "parameters" in c["metadata"].get("tags", [])]
    assert len(cells_) == 1, f"{name}: expected one parameters cell"
    tree = ast.parse("".join(cells_[0]["source"]))
    return {t.id: ast.literal_eval(node.value) for node in tree.body if isinstance(node, ast.Assign)
            for t in node.targets}


def repo_files():
    for folder, dirs, files in os.walk(ROOT):
        dirs[:] = [d for d in dirs if d not in (".git", "__pycache__")]
        for name in files:
            path = Path(folder) / name
            rel = path.relative_to(ROOT).as_posix()
            if rel.startswith("admin/postgres/out/") or path.suffix.lower() == ".png":
                continue
            yield rel, path


def markdown_files():
    return [(rel, path) for rel, path in repo_files() if rel.endswith(".md")]


def forbidden_hits(text):
    text = text.lower()
    hits = []
    for chars, length, digest in FORBIDDEN:
        for run in re.findall(f"{chars}{{{length},}}", text):
            for i in range(len(run) - length + 1):
                if hashlib.sha256(run[i:i + length].encode("utf-8")).hexdigest() == digest:
                    hits.append(run)
    return hits


def ddl_columns():
    return {table: [line.split()[0] for line in body.strip().splitlines()
                    if not line.strip().startswith("PRIMARY KEY")]
            for table, _, body in build_sql.TABLE_DDL}


def gold_saves():
    """{gold table: [columns]} from the save(...) calls in 01_ingest_validate."""
    saves = {}
    for node in ast.walk(ast.parse(code_of("01_ingest_validate"))):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "save":
            table = ast.literal_eval(node.args[0])
            if table.startswith("gold."):
                saves[table] = [c.split()[0] for c in ast.literal_eval(node.args[2]).split(",")]
    return saves


def ops_schemas():
    """{ops table: [(column, Spark type)]} from the save(...) calls in 01_ingest_validate and 03_risk_event."""
    schemas = {}
    for name in ("01_ingest_validate", "03_risk_event"):
        for node in ast.walk(ast.parse(code_of(name))):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "save":
                table = ast.literal_eval(node.args[0])
                if table.startswith("ops."):
                    schemas[table] = [tuple(c.split()) for c in ast.literal_eval(node.args[2]).split(",")]
    return schemas


GOLD_COUNTS = {
    "issuer": len(build_sql.ISSUERS), "security": len(SEC), "fund": len(FUNDS),
    "holding": sum(1 for h in HOLDINGS if h["quantity"]), "limit_rule": len(build_sql.LIMIT_RULES),
    "rebalance_option": len(DATA["options"]), "price": len(SEC) * len(build_sql.TRADE_DATES),
}


def gold_model():
    """Key and join columns of the Gold tables the Ontology binds to."""
    return {
        "gold.fund": [{"fund_code": f} for f in FUNDS],
        "gold.holding": [{"holding_id": f"{h['fund']}|{SEC[h['key']]['sec_id']}", "fund_code": h["fund"],
                          "sec_id": SEC[h["key"]]["sec_id"]} for h in HOLDINGS if h["quantity"]],
        "gold.security": [{"sec_id": s["sec_id"], "issuer_id": s["issuer_id"], "guarantor_id": s["guarantor_id"]}
                          for s in SEC.values()],
        "gold.issuer": [{"issuer_id": i} for i in ISSUER],
        "gold.limit_rule": [{"rule_id": r[0]} for r in build_sql.LIMIT_RULES],
        "gold.rebalance_option": [{"option_id": o["option_id"], "fund_code": o["fund"],
                                   "sec_id": SEC[o["key"]]["sec_id"]} for o in DATA["options"]],
    }


# ---------------------------------------------------------------- scenario mirror

def half_up(x, n=2):
    return Decimal(repr(x)).quantize(Decimal(1).scaleb(-n), ROUND_HALF_UP)


def status_of(weight, limit):
    return "초과" if weight > limit else ("주의" if weight >= limit * 90 / 100 else "정상")


def snap(trades=(), day=BASE):
    return build_sql.snapshot(SEC, FUNDS, HOLDINGS, day, list(trades))


def checks(snapshot, day=BASE):
    return build_sql.limit_checks(SEC, snapshot, day)


def fund_checks(snapshot, fund="BDST01", day=BASE):
    return {r["target_id"]: r for r in checks(snapshot, day) if r["fund"] == fund}


def best_option():
    return next(r for r in build_sql.evaluate_options(DATA) if r.get("cost_rank") == 1)


def option_trade(option_id):
    o = next(o for o in DATA["options"] if o["option_id"] == option_id)
    return (o["fund"], o["key"], o["sell_qty"], o["est_cost_krw"])


def obligor_of(key):
    """Who repays a debt security: the credit-support provider if there is one, else the issuer. None for stocks."""
    s = SEC[key]
    return (s["guarantor_id"] or s["issuer_id"]) if s["sec_class"] == "채무증권" else None


def positions(trades=()):
    """Holdings as the Gold layer stores them (market value to 2 places, weight to 4 places) and fund totals."""
    s = snap(trades)
    totals = {fund: round(f["total"], 2) for fund, f in s.items()}
    rows = []
    for fund, f in s.items():
        for key, qty in f["qty"].items():
            if qty:
                w4 = round(f["mv"][key] / f["total"] * 100, 4)
                rows.append({"fund": fund, "key": key, "sec_id": SEC[key]["sec_id"], "name": SEC[key]["sec_name"],
                             "qty": qty, "mv": round(f["mv"][key], 2), "w4": w4, "w2": half_up(w4),
                             "obligor": obligor_of(key)})
    return totals, rows


def exposure(trades=()):
    """The exposure view of 02_answers: securities on the stored holding weight, obligors on the summed Gold values
    under the rule for the obligor's base-date rating."""
    totals, rows = positions(trades)
    out, summed = [], {}
    for r in rows:
        out.append({"fund": r["fund"], "target_type": "종목", "target_id": r["sec_id"], "target_name": r["name"],
                    "weight": r["w4"], "limit": SEC_LIMIT})
        if r["obligor"]:
            summed[(r["fund"], r["obligor"])] = summed.get((r["fund"], r["obligor"]), 0) + r["mv"]
    for (fund, obligor), mv in summed.items():
        out.append({"fund": fund, "target_type": "실질 차주", "target_id": obligor,
                    "target_name": ISSUER[obligor]["issuer_name"], "weight": mv / totals[fund] * 100,
                    "limit": build_sql.obligor_rule(build_sql.rating_on(obligor, BASE))[4]})
    for e in out:
        e["w2"], e["status"] = half_up(e["weight"]), status_of(e["weight"], e["limit"])
    return totals, rows, out


def answers(trades=()):
    """The six Data agent answers (02_answers) computed independently from the source data."""
    totals, rows, exp = exposure(trades)
    held = {(r["fund"], r["sec_id"]): r for r in rows}
    obligors = {(e["fund"], e["target_id"]): e for e in exp if e["target_type"] == "실질 차주"}
    fund_named = {f["fund_name"]: code for code, f in FUNDS.items()}

    fund = next(f for f in FUNDS.values() if f["std_fund_code"] == "QZ5301000558")
    sec = next(s for s in SEC.values() if s["isin"] == "QZ6700811017")
    r, issuer = held[(fund["oms_fund_code"], sec["sec_id"])], ISSUER[sec["issuer_id"]]
    q1 = (f"QZ5301000558 = {fund['oms_fund_code']} {fund['fund_name']}, QZ6700811017 = {sec['sec_name']}"
          f"({sec['sec_id']}) {r['qty']:,}(액면 1만 원 단위), 평가액 {r['mv']:,.0f}원({r['w2']:.2f}%), "
          f"발행사 {issuer['issuer_name']}({issuer['issuer_type']}) → 실질 차주 "
          + (f"{ISSUER[sec['guarantor_id']]['issuer_name']}({sec['support_type']}, "
             f"{build_sql.SUPPORT_BY_KEY[sec['key']][4]})" if sec["guarantor_id"] else issuer["issuer_name"]))

    flagged = sorted((e for e in exp if e["status"] != "정상"),
                     key=lambda e: (e["status"] != "초과", -e["w2"], e["fund"], e["target_name"]))
    q2 = ", ".join(f"{e['fund']} {e['target_type']} {e['target_name']} {e['w2']:.2f}%(한도 {e['limit']:g}%) "
                   f"{e['status']}" for e in flagged)

    sec = next(s for s in SEC.values() if s["sec_name"] == "Alpine제이차 PF-ABCP")
    code = fund_named["Contoso 단기채권 펀드"]
    o = obligors[(code, obligor_of(sec["key"]))]
    name = o["target_name"]
    q3 = (f"{sec['sec_name']} {held[(code, sec['sec_id'])]['w2']:.2f}%: 발행사 "
          f"{ISSUER[sec['issuer_id']]['issuer_name']}, 실질 차주 {name}"
          + (f"({sec['support_type']})" if sec["support_type"] else "")
          + (" → Tailspin건설 한도에 들어감" if name == "Tailspin건설" else f" → Tailspin건설이 아니라 {name} 한도에 들어감")
          + f"({name} 합산 {o['w2']:.2f}%, 한도 {o['limit']:g}%, {o['status']})")

    pair = sorted((e for e in exp if e["fund"] == fund_named["Contoso 밸런스혼합 펀드"]
                   and e["target_name"].startswith("Tailspin건설")), key=lambda e: e["target_type"], reverse=True)
    o = next(e for e in pair if e["target_type"] == "실질 차주")
    q4 = (", ".join(f"{e['target_type']} {e['target_name']} {e['w2']:.2f}%(한도 {e['limit']:g}%) {e['status']}"
                    for e in pair)
          + f" → 주식은 실질 차주 합산에 넣지 않으므로 {'초과' if o['status'] == '초과' else '초과 아님'}"
          + f"(주식을 더한 {sum(e['w2'] for e in pair):.2f}%는 한도와 비교하는 값이 아님)")

    tsp = sorted((e for e in exp if e["target_type"] == "실질 차주" and e["target_id"] == TAILSPIN),
                 key=lambda e: -e["weight"])
    q5 = ", ".join(f"{e['fund']} {e['w2']:.2f}%" + (f" {e['status']}" if e["status"] != "정상" else "") for e in tsp)
    over = {e["fund"] for e in tsp if e["status"] == "초과"}
    detail = sorted((r for r in rows if r["fund"] in over and r["obligor"] == TAILSPIN),
                    key=lambda r: (r["fund"], -r["w4"]))
    if detail:
        q5 += " / " + ", ".join(f"{r['fund']} {r['name']} {r['w2']:.2f}%({SEC[r['key']]['support_type'] or '직접 발행'})"
                                for r in detail)

    fund = "BDST01"
    pos = [r for r in rows if r["fund"] == fund]
    limits = {e["target_id"]: (e["target_name"], e["limit"]) for e in exp if e["fund"] == fund}

    def weights_after(sell=None, qty=0, cost=0):
        value = {}
        for r in pos:
            v = r["mv"] - (qty * SEC[r["key"]]["prices"][BASE] if r["sec_id"] == sell else 0)
            for target in (r["sec_id"], r["obligor"]):
                if target:
                    value[target] = value.get(target, 0) + v
        weights = {t: v / (totals[fund] - cost) * 100 for t, v in value.items()}
        return weights, [t for t, w in weights.items() if w > limits[t][1]]

    weights, breached = weights_after()
    if not breached:
        q6 = f"{fund}: 한도 초과가 없어 리밸런싱이 필요 없음"
    else:
        deadline = min(build_sql.first_breach(DATA, fund, c["target_id"]) + dt.timedelta(days=c["cure_days"])
                       for c in checks(snap(trades)) if c["fund"] == fund and c["status"] == "초과")
        target = max(breached, key=lambda t: weights[t] / limits[t][1])
        evaluated = []
        for o in sorted((o for o in DATA["options"] if o["fund"] == fund), key=lambda o: o["est_cost_krw"]):
            after, still = weights_after(SEC[o["key"]]["sec_id"], o["sell_qty"], o["est_cost_krw"])
            done = BASE + dt.timedelta(days=o["days_to_complete"])
            evaluated.append((o, done, done <= deadline, not still, round(after[target], 2)))
        feasible = [e for e in evaluated if e[2] and e[3]]
        if not feasible:
            q6 = f"{fund}: 해소 기한 {deadline} 안에 모든 한도를 해소하는 리밸런싱안이 없음"
        else:
            o, done, _, _, after = min(feasible, key=lambda e: (e[0]["est_cost_krw"], e[0]["option_id"]))
            q6 = (f"{o['option_id']} {o['option_name']}, 비용 {o['est_cost_krw']:,}원, {done} 완료(해소 기한 {deadline}) "
                  f"→ {limits[target][0]} {weights[target]:.2f}%에서 {after:.2f}%")
            q6 += "".join(f" / 더 싼 {c['option_id']}({c['est_cost_krw']:,}원)은 "
                          + ("한도를 해소하지 못함" if meets else "기한을 넘김")
                          for c, _, meets, _, _ in evaluated if c["est_cost_krw"] < o["est_cost_krw"])
    return [f"Q{i}  {a}" for i, a in enumerate([q1, q2, q3, q4, q5, q6], 1)]


def answer_block(text):
    return [line.strip() for line in text.splitlines() if re.match(r"^\s*Q\d  ", line)]


def lower(value):
    return str(value).lower()


# ---------------------------------------------------------------- tests

class SourceDataTests(unittest.TestCase):
    def test_sql_files_are_up_to_date(self):
        expected = {build_sql.SCHEMA_FILE: build_sql.schema_sql(), build_sql.DATA_FILE: build_sql.data_sql(DATA),
                    build_sql.CHECK_FILE: build_sql.check_sql(DATA)}
        for path, text in expected.items():
            self.assertEqual(path.read_text(encoding="utf-8"), text,
                             f"{path.name} is stale: run python admin/postgres/build_sql.py")

    def test_reader_role_can_only_read(self):
        schema = build_sql.schema_sql()
        self.assertIn("CREATE ROLE am_reader NOLOGIN;", schema)
        grants = [line.strip() for line in schema.splitlines() if re.match(r"\s*(GRANT|ALTER DEFAULT|REVOKE)", line)]
        self.assertEqual(grants, ["GRANT USAGE ON SCHEMA am TO am_reader;",
                                  "GRANT SELECT ON ALL TABLES IN SCHEMA am TO am_reader;",
                                  "ALTER DEFAULT PRIVILEGES IN SCHEMA am GRANT SELECT ON TABLES TO am_reader;"])

    def test_codes_are_fictional_valid_and_unique(self):
        def luhn_ok(code):
            digits = "".join(str(int(c, 36)) for c in code)
            total = 0
            for i, d in enumerate(reversed(digits)):
                n = int(d) * (2 if i % 2 else 1)
                total += n // 10 + n % 10
            return total % 10 == 0

        codes = [s["isin"] for s in SEC.values()] + [f["std_fund_code"] for f in FUNDS.values()]
        for code in codes:
            self.assertRegex(code, r"^QZ[0-9A-Z]{9}[0-9]$")  # QZ: ISO 3166 user-assigned, never a real issuer
            self.assertTrue(luhn_ok(code), code)
        self.assertEqual(len(set(codes)), len(codes))
        for field in ("sec_id", "short_code", "oms_code"):
            self.assertEqual(len({s[field] for s in SEC.values()}), len(SEC), field)

    def test_insert_row_counts_match_source_counts(self):
        counts = {}
        for block in re.finditer(r"INSERT INTO am\.(\w+) \([^)]*\) VALUES\n(.*?);\n", build_sql.data_sql(DATA), re.S):
            counts[block[1]] = sum(1 for line in block[2].splitlines() if line.startswith("("))
        self.assertEqual(counts, build_sql.source_counts(DATA))
        self.assertEqual(list(build_sql.source_counts(DATA)), build_sql.SOURCE_TABLES)


class NotebookTests(unittest.TestCase):
    def test_notebooks_are_built_from_sources(self):
        sources = sorted((ROOT / "notebooks" / "src").glob("*.py"))
        self.assertEqual(sorted(p.stem for p in sources), sorted(NOTEBOOKS))
        self.assertEqual(sorted(p.stem for p in (ROOT / "notebooks").glob("*.ipynb")), sorted(NOTEBOOKS))
        for path in sources:
            target = ROOT / "notebooks" / f"{path.stem}.ipynb"
            self.assertEqual(target.read_text(encoding="utf-8"), build_notebooks.build(path),
                             f"{target.name} is stale: run python tools/build_notebooks.py")

    def test_cells_compile_and_nothing_is_bound_to_a_workspace(self):
        guid = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", re.I)
        for name in NOTEBOOKS:
            nb = notebook(name)
            for i, cell in enumerate(c for c in nb["cells"] if c["cell_type"] == "code"):
                compile("".join(cell["source"]), f"{name}[{i}]", "exec")
            text = json.dumps(nb, ensure_ascii=False)
            self.assertNotIn("default_lakehouse", text, name)
            self.assertIsNone(guid.search(text), name)

    def test_parameters(self):
        self.assertEqual(parameters("01_ingest_validate"),
                         {"base_date": str(BASE), "refresh_graph": True, "wait_for_graph": True})
        self.assertEqual(parameters("03_risk_event"),
                         {"base_date": str(BASE), "eventhouse_name": provision.EVENTHOUSE, "send_to_eventhouse": True})
        best = best_option()
        self.assertEqual(parameters("nb_apply_decision"),
                         {"event_id": f"LIM-{best['fund']}-{BASE:%Y%m%d}", "option_id": best["option_id"]})

    def test_apply_reruns_ingest_with_its_parameters(self):
        calls = [n for n in ast.walk(ast.parse(code_of("nb_apply_decision")))
                 if isinstance(n, ast.Call) and ast.unparse(n.func) == "notebookutils.notebook.run"]
        self.assertEqual(len(calls), 1)
        target = ast.literal_eval(calls[0].args[0])
        self.assertIn(target, NOTEBOOKS)
        keys = {ast.literal_eval(k) for k in calls[0].args[2].keys}
        self.assertLessEqual(keys, set(parameters(target)))

    def test_ingest_validates_the_source_schema(self):
        tree = ast.parse(code_of("01_ingest_validate"))
        literals = {t.id: ast.literal_eval(n.value) for n in tree.body if isinstance(n, ast.Assign)
                    for t in n.targets if isinstance(t, ast.Name) and t.id in ("REQUIRED", "KEYS")}
        self.assertEqual(literals["REQUIRED"], ddl_columns())
        self.assertEqual(set(literals["KEYS"]), set(build_sql.SOURCE_TABLES))
        for table, keys in literals["KEYS"].items():
            for key in keys:
                self.assertLessEqual(set(key), set(literals["REQUIRED"][table]), table)

    def test_gold_tables(self):
        self.assertEqual(set(gold_saves()), {f"gold.{t}" for t in GOLD_COUNTS})

    def test_eventhouse_columns_agree(self):
        text = read("docs/05-operations-agent.md")
        body = text.split(".create-merge table LimitRiskEvent (", 1)[1].split(")", 1)[0]
        columns = re.findall(r"(\w+)\s*:\s*\w+", body)
        self.assertEqual(len(columns), 15)
        self.assertEqual(columns[:3], ["event_id", "status_time", "event_status"])
        for name in ("03_risk_event", "nb_apply_decision"):
            command = code_of(name).split(".set-or-append LimitRiskEvent <|", 1)[1].split('"""', 1)[0]
            self.assertEqual(re.findall(r"(\w+)\s*=", re.sub(r"\{[^{}]*\}", "", command)), columns, name)
        listed = re.search(r"열: `([^`]+)`", read("admin/data-design.md"))[1]
        self.assertEqual(listed.split(", "), columns)

    def test_question_table_matches_chapter_04(self):
        questions = table_rows(markdown_of("02_answers")[0], "| 번호 | 유형 | 질문 |")
        self.assertEqual([r[0] for r in questions], [f"Q{i}" for i in range(1, 7)])
        chapter = table_rows(read("docs/04-data-agent-m365.md"), "| 번호 | 유형 | 질문 | 확인할 정답 | 눈여겨볼 점 |")
        self.assertEqual([r[:3] for r in chapter], questions)


class AnswerTests(unittest.TestCase):
    def test_chapter_04_answers(self):
        self.assertEqual(answer_block(read("docs/04-data-agent-m365.md")), answers())

    def test_chapter_07_answers_after_approval(self):
        self.assertEqual(answer_block(read("docs/07-finish.md")), answers([option_trade(best_option()["option_id"])]))

    def test_changed_answers_are_listed_in_chapter_07(self):
        before, after = answers(), answers([option_trade(best_option()["option_id"])])
        changed = {b.split()[0] for b, a in zip(before, after) if b != a}
        self.assertEqual(changed, {"Q2", "Q5", "Q6"})
        rows = table_rows(read("docs/07-finish.md"), "| 번호 | 승인 전(04장) | 승인 뒤 확인할 정답 |")
        self.assertEqual({r[0] for r in rows}, changed)

    def test_expected_text_agrees(self):
        best = best_option()
        self.assertEqual((best["option_id"], best["done_date"], best["deadline"]),
                         ("OPT-S4", BASE + dt.timedelta(days=5), BASE + dt.timedelta(days=7)))
        text = build_sql.expected_text(DATA)
        self.assertIn(f"[{best['option_id']} 반영 후 {best['fund']}]", text)


class DataDesignTests(unittest.TestCase):
    text = read("admin/data-design.md")

    def test_source_tables(self):
        rows = table_rows(self.text, "| 시스템 | 테이블 | 행 | 키 | 내용 |")
        self.assertEqual({r[1]: int(r[2]) for r in rows}, build_sql.source_counts(DATA))

    def test_funds(self):
        s = snap()
        rows = table_rows(self.text, "| 운용 코드 | 표준코드 | 펀드 | 유형 | 운용팀 | 설정일 | 보유 종목 | 자산총액(원) | 현금·기타(원) |")
        self.assertEqual(rows, [[c, f["std_fund_code"], f["fund_name"], f["fund_type"], f["manager_team"],
                                 f["inception_date"].isoformat(), str(len(s[c]["mv"])), f"{round(s[c]['total']):,}",
                                 f"{f['cash_other_krw']:,}"] for c, f in FUNDS.items()])

    def test_issuers(self):
        obligors = {obligor_of(k) for k in SEC} - {None}

        def rating(issuer_id):
            history = sorted((r for r in build_sql.RATINGS if r[0] == issuer_id and r[2] <= BASE), key=lambda r: r[2])
            if not history:
                return "–"
            return f"{history[-1][1]}({history[-1][2]})" + (f", 이전 {history[-2][1]}" if len(history) > 1 else "")

        def limit(issuer_id):
            if issuer_id not in obligors:
                return "–"
            rule = build_sql.obligor_rule(build_sql.rating_on(issuer_id, BASE))
            return f"{rule[0]} {rule[4]:g}%"

        rows = table_rows(self.text, "| 발행사 ID | 발행사 | 유형 | 업종 | 장기 신용등급(기준일) | 실질 차주 한도 |")
        self.assertEqual(rows, [[i, v["issuer_name"], v["issuer_type"], v["industry"], rating(i), limit(i)]
                                for i, v in ISSUER.items()])

    def test_securities(self):
        def obligor(s):
            if s["sec_class"] != "채무증권":
                return "–"
            return f"{s['guarantor_id']}({s['support_type']})" if s["guarantor_id"] else s["issuer_id"]

        def price(s):
            p = s["prices"][BASE]
            return f"{p:,.2f}" if s["sec_class"] == "채무증권" else f"{p:,}"

        header = (f"| 종목 ID | 종목 | 종류 | 발행사 | 실질 차주 | 단축코드 | 운용시스템 코드 | ISIN | 만기일 | "
                  f"종가(원, {BASE:%m-%d}) |")
        self.assertEqual(table_rows(self.text, header),
                         [[s["sec_id"], s["sec_name"], s["sec_type"], s["issuer_id"], obligor(s), s["short_code"],
                           s["oms_code"], s["isin"], str(s["maturity_date"] or "–"), price(s)] for s in SEC.values()])

    def test_weights(self):
        by = {(r["fund"], r["target_id"]): r for r in checks(snap())}

        def cell(r):
            if r is None:
                return "–"
            return f"{r['weight']:.2f}" + ("" if r["status"] == "정상" else f" {r['status']}")

        expected = [[s["sec_name"], f"{SEC_LIMIT:.2f}"] + [cell(by.get((f, s["sec_id"]))) for f in FUNDS]
                    for s in SEC.values()]
        obligors = {obligor_of(k) for k in SEC}
        for i in (i for i in ISSUER if i in obligors):
            rating = build_sql.rating_on(i, BASE)
            expected.append([f"실질 차주 {ISSUER[i]['issuer_name']}({rating or '무등급'})",
                             f"{build_sql.obligor_rule(rating)[4]:.2f}"] + [cell(by.get((f, i))) for f in FUNDS])
        self.assertEqual(table_rows(self.text, "| 대상 | 한도 | " + " | ".join(FUNDS) + " |"), expected)

    def test_daily_weights(self):
        expected = []
        for d in build_sql.TRADE_DATES:
            rating = build_sql.rating_on(TAILSPIN, d)
            row = [f"{d}({'월화수목금'[d.weekday()]})", rating, f"{build_sql.obligor_rule(rating)[4]:.2f}"]
            for f in FUNDS:
                c = fund_checks(snap(day=d), f, d)[TAILSPIN]
                row.append(f"{c['weight']:.2f} {c['status']}")
            expected.append(row)
        header = "| 거래일 | Tailspin건설 등급 | 실질 차주 한도(%) | " + " | ".join(f"{f}(%)" for f in FUNDS) + " |"
        self.assertEqual(table_rows(self.text, header), expected)

    def test_lakehouse_tables(self):
        rows = table_rows(self.text, "| 스키마 | 테이블(행) | 키 | 내용 |")
        gold = {m[1]: int(m[2]) for r in rows if r[0] == "gold" for m in [re.match(r"(\w+)\((\d+)\)$", r[1])]}
        self.assertEqual(gold, GOLD_COUNTS)
        ops = {r[1].split("(")[0]: r[1] for r in rows if r[0] == "ops"}
        self.assertEqual(ops["limit_check"], f"limit_check({len(checks(snap()))})")
        self.assertEqual(ops["option_eval"], f"option_eval({len(build_sql.evaluate_options(DATA))})")

    def test_ontology(self):
        saves, model = gold_saves(), gold_model()
        entities = table_rows(self.text, "| 엔터티 타입 | Gold 테이블 | 키 | 인스턴스 |")
        table_of = {}
        for etype, table, key, count in entities:
            table_of[etype] = table
            self.assertIn(key, saves[table], etype)
            self.assertEqual(int(count), GOLD_COUNTS[table.split(".")[1]], etype)
        edges = 0
        for rtype, direction, column, count in table_rows(self.text, "| 관계 타입 | 방향 | 연결 열 | 에지 |"):
            source, target = direction.split(" → ")
            self.assertEqual((rtype.split("_")[0], rtype.split("_")[-1]), (source, target), rtype)
            a, b = table_of[source], table_of[target]
            left, _, right = column.partition(" = ")
            right = right or left
            self.assertIn(left, saves[a], rtype)
            self.assertIn(right, saves[b], rtype)
            pairs = sum(1 for x in model[a] for y in model[b] if x.get(left) is not None and x[left] == y.get(right))
            self.assertEqual(int(count), pairs, rtype)
            edges += pairs
        nodes = sum(int(r[3]) for r in entities)
        sentence = f"노드 {nodes}개·에지 {edges}개"
        self.assertIn(sentence, self.text)
        self.assertIn(sentence, read("docs/03-ontology-graph.md"))

    def test_query_answers(self):
        rows = {r[0]: r[1] for r in table_rows(self.text, "| 쿼리 | 정답 |")}
        _, pos = positions()
        linked = sorted((r for r in pos if r["fund"] == "BDST01" and r["obligor"] == TAILSPIN), key=lambda r: -r["w4"])
        found = [(i, float(w)) for i, w in re.findall(r"(SEC-\d+) ([\d.]+)", rows["BDST01에서 Tailspin건설로 이어지는 채무증권"])]
        self.assertEqual(found, [(r["sec_id"], r["w4"]) for r in linked])
        sums = {}
        for r in pos:
            if r["obligor"] == TAILSPIN:
                sums[r["fund"]] = sums.get(r["fund"], 0) + r["w4"]
        text = rows["펀드별 Tailspin건설 실질 차주 합산"]
        self.assertTrue(text.startswith(f"{len(sums)}행."), text)
        for fund, w in sums.items():
            self.assertIn(f"{fund} 약 {w:.2f}", text)

    def test_limit_status(self):
        expected = []
        for r in checks(snap()):
            if r["status"] == "정상":
                continue
            state = r["status"]
            if state == "초과":
                first = build_sql.first_breach(DATA, r["fund"], r["target_id"])
                state += f"({first}부터, 해소 기한 {first + dt.timedelta(days=r['cure_days'])})"
            expected.append([r["fund"], f"{r['target_type']} {r['target_name']}",
                             f"{r['weight']:.2f}% / 한도 {r['limit']:.2f}%", state])
        self.assertEqual(sorted(table_rows(self.text, "| 펀드 | 대상 | 비중 | 상태 |")), sorted(expected))

    def test_options(self):
        ev = sorted(build_sql.evaluate_options(DATA), key=lambda r: (r["est_cost_krw"], r["option_id"]))
        self.assertEqual({r["target_id"] for r in ev}, {TAILSPIN})
        header = ("| 안 | 리밸런싱안 | 매도 종목 | 수량 | 매도 금액(원) | 예상 비용(원) | 완료일 | 매도 후 Tailspin건설(%) | "
                  "`cures_limits` | `meets_deadline` | `cost_rank` |")
        self.assertEqual(table_rows(self.text, header), [
            [r["option_id"], r["option_name"], SEC[r["key"]]["sec_name"], f"{r['sell_qty']:,}",
             f"{round(r['sell_amount']):,}", f"{r['est_cost_krw']:,}", f"{r['done_date']:%m-%d}({r['days_to_complete']}일)",
             f"{r['after_target_weight']:.2f}", lower(r["cures_limits"]), lower(r["meets_deadline"]),
             str(r.get("cost_rank", "–"))] for r in ev])

    def test_before_and_after_approval(self):
        best = best_option()
        key, fund, target = best["key"], best["fund"], best["target_id"]
        sec_id = SEC[key]["sec_id"]
        before, after = snap(), snap([option_trade(best["option_id"])])
        cb, ca = fund_checks(before, fund), fund_checks(after, fund)
        fb, fa = before[fund], after[fund]
        event_id = f"LIM-{fund}-{BASE:%Y%m%d}"
        rows = {r[0]: r[1:] for r in table_rows(self.text, "| 항목 | 승인 전 | 승인 뒤 |")}
        self.assertEqual(rows, {
            f"{fund} {SEC[key]['sec_name']}": [
                f"{fb['qty'][key]:,}(액면 1만 원 단위), {round(fb['mv'][key]):,}원, {cb[sec_id]['weight']:.2f}%",
                f"{fa['qty'][key]:,}(전량 매도)"],
            f"{fund} 실질 차주 {cb[target]['target_name']}": [f"{cb[target]['weight']:.2f}% {cb[target]['status']}",
                                                            f"{ca[target]['weight']:.2f}% {ca[target]['status']}"],
            f"{fund} 자산총액": [f"{round(fb['total']):,}원", f"{round(fa['total']):,}원(예상 비용만큼 감소)"],
            f"{fund} 현금·기타": [f"{FUNDS[fund]['cash_other_krw']:,}원",
                                f"{round(fa['total'] - sum(fa['mv'].values())):,}원"],
            f"이벤트 {event_id}": ["open", "open → approved → resolved"],
            "ops.trade_log": ["0행", f"TRD-{event_id} 1행"],
        })


class ChapterTests(unittest.TestCase):
    readme = read("README.md")

    def agenda(self):
        def minutes(cell):
            return 0 if cell == "—" else int(re.search(r"\((\d+)분\)$", cell)[1])

        return [(r[0], r[1], minutes(r[2]), minutes(r[3])) for r in table_rows(self.readme, "| 시간 | 장 | 실습 | 이론 |")]

    def test_agenda_adds_up_to_three_hours(self):
        def clock(value):
            h, m = value.split(":")
            return int(h) * 60 + int(m)

        rows = self.agenda()
        self.assertEqual(len(rows), len(DOCS))
        now = 0
        for (time, chapter, practice, theory), path in zip(rows, DOCS):
            start, end = time.split("–")
            self.assertEqual(clock(start), now, time)
            now = clock(end)
            self.assertEqual(practice + theory, clock(end) - clock(start), time)
            title = path.read_text(encoding="utf-8").splitlines()[0][2:]
            self.assertEqual(chapter, f"[{title}](docs/{path.name})")
        self.assertEqual(now, 180)
        practice, theory = sum(r[2] for r in rows), sum(r[3] for r in rows)
        self.assertIn(f"실습 약 {practice}분, 이론과 소개 약 {theory}분", self.readme)

    def test_chapter_minutes_match_agenda(self):
        rows = self.agenda()
        for (_, _, practice, theory), path in zip(rows, DOCS):
            if path.name.startswith("00"):
                continue
            head = "\n".join(path.read_text(encoding="utf-8").splitlines()[:12])
            m = re.search(r"실습 약 (\d+)분, (?:이론|정리와 Q&A) 약 (\d+)분입니다", head)
            found = (int(m[1]), int(m[2])) if m else (0, int(re.search(r"실습은 없고 이론 약 (\d+)분입니다", head)[1]))
            self.assertEqual(found, (practice, theory), path.name)
            self.assertTrue(any(line.startswith("이 장의 미션:") for line in head.splitlines()), path.name)
        totals = [int(m) for m in re.findall(r"^\s*(?:[-*]|\d+\.)\s.*—\s*(\d+)분", read("docs/00-scenario.md"), re.M)]
        self.assertEqual(totals, [p + t for _, _, p, t in rows])

    def test_navigation(self):
        titles = [p.read_text(encoding="utf-8").splitlines()[0] for p in DOCS]
        for i, path in enumerate(DOCS):
            lines = path.read_text(encoding="utf-8").splitlines()
            self.assertTrue(lines[0].startswith(f"# {path.name[:2]}. "), path.name)
            parts = ["[목차](../README.md)"]
            if i:
                parts.append(f"이전: [{titles[i - 1][2:]}]({DOCS[i - 1].name})")
            if i < len(DOCS) - 1:
                parts.append(f"다음: [{titles[i + 1][2:]}]({DOCS[i + 1].name})")
            self.assertEqual(lines[2], " \\| ".join(parts), path.name)

    def test_readme_lists_notebooks_and_checks(self):
        rows = table_rows(self.readme, "| Notebook | 사용하는 장 | 용도 |")
        self.assertEqual([r[0] for r in rows], NOTEBOOKS)
        for command in ("python tools/build_notebooks.py --check", "python admin/postgres/build_sql.py --check",
                        "python -m unittest discover -s tests -v"):
            self.assertIn(command, self.readme)

    def test_chapter_01_source_counts(self):
        got = {}
        for r in table_rows(read("docs/01-postgresql-pipeline.md"), "| 원천 테이블 | 행 | 원천 테이블 | 행 |"):
            for name, count in ((r[0], r[1]), (r[2], r[3])):
                if name:
                    got[name.removeprefix("am.")] = int(count.replace(",", ""))
        self.assertEqual(got, build_sql.source_counts(DATA))

    def test_chapter_02_limit_check(self):
        expected = []
        for r in checks(snap()):
            if r["status"] == "정상":
                continue
            first = build_sql.first_breach(DATA, r["fund"], r["target_id"]) if r["status"] == "초과" else None
            expected.append((r["fund"], r["target_type"], r["target_name"], round(r["weight"], 2), r["limit"],
                             r["status"], str(first) if first else "NULL",
                             str(first + dt.timedelta(days=r["cure_days"])) if first else "NULL"))
        header = "| fund_code | target_type | target_name | weight_pct | limit_pct | status | breach_since | cure_deadline |"
        got = [(r[0], r[1], r[2], float(r[3]), float(r[4]), r[5], r[6], r[7])
               for r in table_rows(read("docs/02-notebook-operations.md"), header)]
        self.assertEqual(sorted(got), sorted(expected))

    def test_chapter_03_tables(self):
        text = read("docs/03-ontology-graph.md")
        design = read("admin/data-design.md")
        entities = table_rows(text, "| 엔터티 타입 | Gold 테이블 | 키 | 내용 |")
        self.assertEqual([r[:3] for r in entities],
                         [r[:3] for r in table_rows(design, "| 엔터티 타입 | Gold 테이블 | 키 | 인스턴스 |")])
        relations = table_rows(text, "| 관계 타입 | 방향 | 연결 열 |")
        expected = table_rows(design, "| 관계 타입 | 방향 | 연결 열 | 에지 |")
        self.assertEqual([tuple(r[:3]) for r in relations],
                         [(r[0], r[1], r[2] if " = " in r[2] else f"{r[2]} = {r[2]}") for r in expected])

        _, pos = positions()
        linked = sorted((r for r in pos if r["fund"] == "BDST01" and r["obligor"] == TAILSPIN), key=lambda r: -r["w4"])
        rows = table_rows(text, "| sec_id | sec_name | weight_pct |")
        self.assertEqual([[r[0], r[1], float(r[2])] for r in rows], [[m["sec_id"], m["name"], m["w4"]] for m in linked])

    def test_chapter_05_tables(self):
        text = read("docs/05-operations-agent.md")
        ev = sorted(build_sql.evaluate_options(DATA), key=lambda r: (r["est_cost_krw"], r["option_id"]))
        header = ("| 리밸런싱안 | 비용(원) | 완료일 | 매도 후 Tailspin건설(%) | cures_limits | meets_deadline | feasible | "
                  "순위 |")
        self.assertEqual(table_rows(text, header), [
            [f"{r['option_id']} {r['option_name']}", f"{r['est_cost_krw']:,}", str(r["done_date"]),
             f"{r['after_target_weight']:.2f}", lower(r["cures_limits"]), lower(r["meets_deadline"]),
             lower(r["cures_limits"] and r["meets_deadline"]), str(r.get("cost_rank", ""))] for r in ev])

        best = best_option()
        fund, key, target = best["fund"], best["key"], best["target_id"]
        after_snap = snap([option_trade(best["option_id"])])
        cb, ca = fund_checks(snap(), fund), fund_checks(after_snap, fund)

        def pct(w):
            return f"{float(half_up(round(w, 4))):g}"

        events = table_rows(text, "| event_status | exposure_pct | 뜻 |")
        self.assertEqual([r[:2] for r in events], [["open", pct(cb[target]["weight"])],
                                                   ["approved", pct(cb[target]["weight"])],
                                                   ["resolved", pct(ca[target]["weight"])]])
        t = ca[target]
        for line in (f"{FUNDS[fund]['fund_name']} {t['target_type']} {t['target_name']}: {t['weight']:.2f}% / 한도 "
                     f"{t['limit']:.2f}% → {t['status']}",
                     f"{SEC[key]['sec_name']}: 남은 수량 {after_snap[fund]['qty'][key]:,}(액면 1만 원 단위)",
                     f"LIM-{fund}-{BASE:%Y%m%d}: LimitRiskEvent에 resolved 추가"):
            self.assertIn(line, text)

    def test_chapter_07_tables(self):
        text = read("docs/07-finish.md")
        chapters = table_rows(text, "| 장 | 만든 것 | 확인할 결과 |")
        self.assertEqual([re.search(r"\d\d", r[0])[0] for r in chapters], [f"{i:02d}" for i in range(1, 7)])
        topics = table_rows(text, "| 주제 | 실습에서 한 것 | 실제 환경에서 정할 것 | 장 |")
        self.assertEqual(len(topics), 7)
        for r in topics:
            self.assertRegex(r[3], r"0[1-6]", r[0])


class LinkTests(unittest.TestCase):
    @staticmethod
    def slugs(text):
        seen, result = {}, set()
        for line in without_fences(text).splitlines():
            m = re.match(r"^#{1,6}\s+(.*)$", line)
            if not m:
                continue
            slug = re.sub(r"[^\w\- ]", "", m[1].strip().lower()).replace(" ", "-")
            n = seen.get(slug, 0)
            seen[slug] = n + 1
            result.add(slug if n == 0 else f"{slug}-{n}")
        return result

    def test_relative_links_resolve(self):
        link = re.compile(r"\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
        for rel, path in markdown_files():
            text = path.read_text(encoding="utf-8")
            for target in link.findall(without_fences(text)):
                if re.match(r"^[a-z]+:", target):
                    continue
                file_part, _, anchor = target.partition("#")
                dest = (path.parent / file_part).resolve() if file_part else path
                self.assertTrue(dest.exists(), f"{rel}: {target}")
                if anchor and dest.suffix == ".md":
                    self.assertIn(anchor, self.slugs(dest.read_text(encoding="utf-8")), f"{rel}: {target}")

    def test_every_chapter_is_linked_from_readme(self):
        readme = read("README.md")
        for path in DOCS:
            self.assertIn(f"(docs/{path.name})", readme)


class HygieneTests(unittest.TestCase):
    def test_no_forbidden_names(self):
        for rel, path in repo_files():
            text = re.sub(r"data:image/[^\"')\s]+", "", path.read_bytes().decode("utf-8", "replace"))
            self.assertEqual(forbidden_hits(rel + "\n" + text), [], rel)

    def test_docs_use_placeholder_participant_ids(self):
        for path in [ROOT / "README.md", *DOCS]:
            found = re.findall(r"(?<![A-Za-z0-9])p\d{3}(?![0-9])", path.read_text(encoding="utf-8"))
            self.assertEqual(found, [], f"{path.name}: use pNNN in participant-facing docs")

    def test_no_bold_markup(self):
        texts = [(rel, path.read_text(encoding="utf-8")) for rel, path in markdown_files()]
        texts += [(f"{name}.ipynb", cell) for name in NOTEBOOKS for cell in markdown_of(name)]
        for rel, text in texts:
            self.assertNotIn("**", without_fences(text), rel)

    def test_removed_scope_stays_out(self):
        # Power BI and Foundry were removed from the kit. Power BI may only be named to say it is not used.
        texts = [(rel, path.read_text(encoding="utf-8")) for rel, path in markdown_files()]
        texts += [(f"{name}.ipynb", "\n".join("".join(c["source"]) for c in notebook(name)["cells"]))
                  for name in NOTEBOOKS]
        for rel, text in texts:
            self.assertIsNone(re.search(r"(?i)foundry", text), rel)
            for line in text.splitlines():
                if re.search(r"(?i)power ?bi", line):
                    self.assertIn("쓰지 않", line, rel)
            self.assertNotIn("한 셀씩", text, rel)
        for prefix in ("02", "04", "05", "07"):
            self.assertIn("Run all", doc(prefix).read_text(encoding="utf-8"), prefix)

    def test_numbered_lists_count_up(self):
        texts = [(rel, path.read_text(encoding="utf-8")) for rel, path in markdown_files()]
        texts += [(f"{name}.ipynb", cell) for name in NOTEBOOKS for cell in markdown_of(name)]
        for rel, text in texts:
            last = {}
            for line in without_fences(text).splitlines():
                if line.lstrip().startswith("#"):
                    last = {}
                    continue
                m = re.match(r"^( *)(\d+)\.\s", line)
                if not m:
                    continue
                indent, n = len(m[1]), int(m[2])
                last = {k: v for k, v in last.items() if k <= indent}
                if n != 1 and indent in last:
                    self.assertGreater(n, last[indent], f"{rel}: {line.strip()[:50]}")
                last[indent] = n


class AssetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.arch = load("build_architecture", "tools/build_architecture.py")
        # stem → (builder, PNG size) for every diagram tools/build_architecture.py writes
        cls.diagrams = {"architecture": (cls.arch.build, (cls.arch.WIDTH, cls.arch.HEIGHT)),
                        "fabric-app-deploy": (cls.arch.build_app_deploy, (cls.arch.APP_WIDTH, cls.arch.APP_HEIGHT))}

    def test_diagram_outputs_are_up_to_date(self):
        original = self.arch.ROOT
        with tempfile.TemporaryDirectory() as tmp:
            shutil.copytree(ROOT / "assets" / "icons", Path(tmp) / "assets" / "icons")
            self.arch.ROOT = Path(tmp)
            try:
                with contextlib.redirect_stdout(io.StringIO()):
                    for build, _ in self.diagrams.values():
                        build()
            finally:
                self.arch.ROOT = original
            for stem in self.diagrams:
                for name in (f"{stem}.scene.json", f"{stem}.excalidraw", f"{stem}.svg"):
                    self.assertEqual((Path(tmp) / "assets" / name).read_text(encoding="utf-8"),
                                     (ROOT / "assets" / name).read_text(encoding="utf-8"),
                                     f"{name} is stale: run python tools/build_architecture.py")

    def test_diagram_pngs(self):
        for stem, (_, size) in self.diagrams.items():
            data = (ROOT / "assets" / f"{stem}.png").read_bytes()
            self.assertEqual(data[:8], b"\x89PNG\r\n\x1a\n", stem)
            self.assertEqual(struct.unpack(">II", data[16:24]), size, stem)

    def test_diagrams_have_no_removed_services(self):
        for stem in self.diagrams:
            for name in (f"{stem}.scene.json", f"{stem}.svg", f"{stem}.excalidraw"):
                text = re.sub(r"data:image/[^\"')\s]+", "", read(f"assets/{name}"))
                self.assertIsNone(re.search(r"(?i)power ?bi|foundry|snowflake|mcp|이론", text), name)

    def test_icon_attribution_covers_every_icon(self):
        named = set(re.findall(r"^\|\s*`([\w-]+\.svg)`\s*\|", read("assets/icon-attribution.md"), re.M))
        self.assertEqual(named, {p.name for p in (ROOT / "assets" / "icons").glob("*.svg")})


class DashboardTests(unittest.TestCase):
    """apps/limit-dashboard, the Fabric app shown in chapter 06, reads the ops tables the notebooks write."""
    connector = ROOT / "apps" / "limit-dashboard" / "rayfin" / "connectors" / "limits"
    # Spark types each Rayfin field decorator can read
    readable = {"text": {"string"}, "decimal": {"double"}, "int": {"int", "long"}, "boolean": {"boolean"},
                "date": {"date", "timestamp"}}

    def test_entities_match_the_ops_tables(self):
        saved, entities = ops_schemas(), {}
        for path in sorted(self.connector.glob("*.ts")):
            text = path.read_text(encoding="utf-8")
            source = re.search(r"Source\(\{ schema: '(\w+)', table: '(\w+)'", text)
            if not source:
                continue
            table = entities[path.stem] = f"{source[1]}.{source[2]}"
            self.assertIn(table, saved, path.name)
            columns = dict(saved[table])
            fields = re.findall(r"@(\w+)\(\{([^}]*)\}\) (\w+)\?:", text)
            self.assertTrue(fields, path.name)
            for kind, options, prop in fields:
                m = re.search(r"column: '(\w+)'", options)
                self.assertIn(columns.get(m[1] if m else prop), self.readable[kind], f"{path.name}: {prop}")
        self.assertEqual(sorted(entities.values()), ["ops.limit_check", "ops.option_eval", "ops.risk_event"])
        listed = re.search(r"entities: \{ ([^}]*) \}", (self.connector / "schema.ts").read_text(encoding="utf-8"))[1]
        self.assertEqual(sorted(listed.split(", ")), sorted(entities))

    def test_expected_results_match_the_scenario(self):
        def summary(snapshot):
            rows = checks(snapshot)
            n = {s: sum(1 for r in rows if r["status"] == s) for s in ("초과", "주의")}
            return f"점검 대상 {len(rows)}건, 초과 {n['초과']}건, 주의 {n['주의']}건"

        def flagged(snapshot):
            # The order App.tsx shows: breaches first, then by weight relative to the limit
            rows = sorted((r for r in checks(snapshot) if r["status"] != "정상"),
                          key=lambda r: (r["status"] != "초과", -r["weight"] / r["limit"]))
            out = []
            for r in rows:
                text = f"{r['fund']} {r['target_name']} {r['weight']:.2f}% / {r['limit']:.2f}% {r['status']}"
                if r["status"] == "초과":
                    first = build_sql.first_breach(DATA, r["fund"], r["target_id"])
                    text += f"(해소 기한 {first + dt.timedelta(days=r['cure_days'])})"
                out.append(text)
            return ", ".join(out)

        best = best_option()
        before, after = snap(), snap([option_trade(best["option_id"])])
        rows = {r[0]: r[1:] for r in table_rows(read("apps/limit-dashboard/README.md"),
                                                 "| 영역 | 승인 전(04장까지) | 승인 뒤(05장 이후) |")}
        self.assertEqual(rows["요약"], [summary(before), summary(after)])
        self.assertEqual(rows["주의·초과 대상"], [flagged(before), flagged(after)])
        self.assertIn(f"{best['option_id']} 추천(비용 1순위, {best['est_cost_krw']:,}원)", rows["리밸런싱안 비교"][0])
        for rel in ("docs/06-code-management.md", "docs/07-finish.md", "admin/README.md"):
            self.assertIn(summary(after), read(rel), rel)


class RecordingFabric:
    dry_run = False

    def __init__(self, gets=None):
        self.gets, self.changes = gets or {}, []

    def get_all(self, url):
        return self.gets[url]

    def change(self, label, method, url, body=None):
        self.changes.append((label, method, url, body))
        return 201, {"id": "ws-id"}


class OntologyFabric(RecordingFabric):
    SOURCE = '{"workspaceId": "SRC-WS", "lakehouse": "src-lh", "sql": "src-sql", "server": "src-conn.example", ' \
             '"note": "copied from ws-p011"}'

    def __init__(self):
        super().__init__({"/workspaces/src-ws/items": [
            {"type": "Ontology", "displayName": "ont_am", "id": "src-ont"},
            {"type": "Lakehouse", "displayName": "lh_am", "id": "src-lh"}]})
        self.lro_calls = []

    def lro(self, method, url, body=None):
        self.lro_calls.append((method, url))
        encode = lambda text: base64.b64encode(text.encode()).decode()  # noqa: E731
        return 200, {"definition": {"format": "x", "parts": [{"path": "definition.json", "payload": encode(self.SOURCE)},
                                                             {"path": ".platform", "payload": encode("{}")}]}}

    def call(self, method, url, body=None, **_):
        sql = {"/workspaces/src-ws/lakehouses/src-lh": {"id": "src-sql", "connectionString": "src-conn"},
               "/workspaces/tgt-ws/lakehouses/tgt-lh": {"id": "tgt-sql", "connectionString": "tgt-conn"}}[url]
        return 200, {}, json.dumps({"properties": {"sqlEndpointProperties": sql}}).encode()


class ProvisionTests(unittest.TestCase):
    def args(self, **extra):
        return types.SimpleNamespace(**{"prefix": "ws-", "capacity": "cap", "update_notebooks": False,
                                        "with_eventhouse": False, "copy_ontology_from": None, "role": "Contributor",
                                        **extra})

    def test_participants(self):
        self.assertEqual(provision.participants("p011-p013"), ["p011", "p012", "p013"])
        self.assertEqual(provision.participants("p011,p015-p016"), ["p011", "p015", "p016"])

    def test_dry_run_matches_admin_readme(self):
        block = next(b for b in fenced_blocks(read("admin/README.md")) if "[dry-run] create workspace" in b)
        argv = ["provision.py", "--capacity", "cap", "--participants", "p011", "--dry-run"]
        with mock.patch.object(sys, "argv", argv), mock.patch.object(provision.Fabric, "get_all", return_value=[]), \
                mock.patch.object(provision, "token", side_effect=AssertionError("dry run must not call Azure")), \
                contextlib.redirect_stdout(io.StringIO()) as out:
            provision.main()
        self.assertEqual(out.getvalue().strip("\n"), block.strip("\n"))

    def test_provision_imports_notebooks_and_optional_eventhouse(self):
        fab = RecordingFabric({"/workspaces": [], "/workspaces/ws-id/items": [],
                               "/workspaces/ws-id/kqlDatabases": [{"displayName": provision.EVENTHOUSE}]})
        with contextlib.redirect_stdout(io.StringIO()):
            provision.provision(fab, "p011", self.args(), {})
        self.assertEqual([c[0] for c in fab.changes],
                         ["create workspace"] + [f"import notebook {n}" for n in NOTEBOOKS])
        with_eh = RecordingFabric({"/workspaces": [], "/workspaces/ws-id/items": [],
                                   "/workspaces/ws-id/kqlDatabases": [{"displayName": provision.EVENTHOUSE}]})
        with contextlib.redirect_stdout(io.StringIO()):
            provision.provision(with_eh, "p011", self.args(with_eventhouse=True), {})
        self.assertEqual(with_eh.changes[-1][0], f"create eventhouse {provision.EVENTHOUSE}")
        self.assertEqual(fab.changes[0][3]["displayName"], "ws-p011")
        for (_, _, url, body), name in zip(fab.changes[1:], NOTEBOOKS):
            self.assertEqual(url, "/workspaces/ws-id/notebooks")
            part = body["definition"]["parts"][0]
            self.assertEqual(json.loads(base64.b64decode(part["payload"])), notebook(name))

    def test_copy_ontology_preconditions(self):
        fab = OntologyFabric()
        with contextlib.redirect_stdout(io.StringIO()) as out:
            provision.copy_ontology(fab, "tgt-ws", "ws-p012", {("Ontology", "ont_am"): "x"}, "ws-p011", {})
        self.assertIn("exists; not copied", out.getvalue())
        cases = [({}, {"ws-p011": "src-ws"}, "Run --copy-ontology-from after chapter 02"),
                 ({("Lakehouse", "lh_am"): "tgt-lh"}, {}, "not found")]
        for items, workspaces, message in cases:
            with self.assertRaisesRegex(RuntimeError, message):
                provision.copy_ontology(fab, "tgt-ws", "ws-p012", items, "ws-p011", workspaces)
        fab.gets["/workspaces/src-ws/items"] = fab.gets["/workspaces/src-ws/items"][1:]
        with self.assertRaisesRegex(RuntimeError, "needs both"):
            provision.copy_ontology(fab, "tgt-ws", "ws-p012", {("Lakehouse", "lh_am"): "tgt-lh"}, "ws-p011",
                                    {"ws-p011": "src-ws"})
        self.assertEqual(fab.changes, [])

    def test_copy_ontology_rebinds_to_the_target_workspace(self):
        fab = OntologyFabric()
        with contextlib.redirect_stdout(io.StringIO()):
            provision.copy_ontology(fab, "tgt-ws", "ws-p012", {("Lakehouse", "lh_am"): "tgt-lh"}, "ws-p011",
                                    {"ws-p011": "src-ws"})
        self.assertEqual(fab.lro_calls, [("POST", "/workspaces/src-ws/items/src-ont/getDefinition")])
        [(label, method, url, body)] = fab.changes
        self.assertEqual((label, method, url), ("copy ontology ont_am from ws-p011", "POST", "/workspaces/tgt-ws/items"))
        self.assertEqual((body["displayName"], body["type"], body["definition"]["format"]), ("ont_am", "Ontology", "x"))
        [part] = body["definition"]["parts"]
        self.assertEqual(part["path"], "definition.json")
        self.assertEqual(json.loads(base64.b64decode(part["payload"])),
                         {"workspaceId": "tgt-ws", "lakehouse": "tgt-lh", "sql": "tgt-sql", "server": "tgt-conn.example",
                          "note": "copied from ws-p012"})

    def test_copy_ontology_dry_run(self):
        fab = OntologyFabric()
        fab.dry_run = True
        with contextlib.redirect_stdout(io.StringIO()) as out:
            provision.copy_ontology(fab, "tgt-ws", "ws-p012", {("Lakehouse", "lh_am"): "tgt-lh"}, "ws-p011",
                                    {"ws-p011": "src-ws"})
        self.assertEqual(out.getvalue(), "  [dry-run] copy ontology ont_am from ws-p011\n")
        self.assertEqual((fab.changes, fab.lro_calls), ([], []))


class LoginTests(unittest.TestCase):
    def test_password_and_sql(self):
        for _ in range(20):
            pw = create_logins.password()
            self.assertRegex(pw, r"^[A-Za-z0-9]{20}$")
            self.assertTrue(any(c.islower() for c in pw) and any(c.isupper() for c in pw) and any(c.isdigit() for c in pw))
        self.assertEqual(create_logins.server_host("pg-test"), "pg-test.postgres.database.azure.com")
        self.assertEqual(create_logins.server_host("pg.example.com"), "pg.example.com")
        sql = create_logins.logins_sql({"p011": "Abc123", "p012": "Def456"}, "contoso_am")
        self.assertIn("CREATE ROLE p011 LOGIN PASSWORD 'Abc123';", sql)
        self.assertIn("ALTER ROLE p012 WITH LOGIN PASSWORD 'Def456';", sql)
        self.assertEqual(re.findall(r"GRANT (\S+) TO (\w+);", sql), [("am_reader", "p011"), ("am_reader", "p012")])
        self.assertEqual(create_logins.drop_sql({"p011": "x", "p012": "y"}).splitlines()[1:],
                         ["DROP ROLE IF EXISTS p011;", "DROP ROLE IF EXISTS p012;"])

    def test_main_writes_matching_csv_and_sql(self):
        with tempfile.TemporaryDirectory() as tmp:
            def run(*extra, participants="p011-p012"):
                argv = ["create_logins.py", "--participants", participants, "--server", "pg-test", "--out", tmp, *extra]
                with mock.patch.object(sys, "argv", argv), contextlib.redirect_stdout(io.StringIO()):
                    create_logins.main()

            run()
            with open(Path(tmp) / "participant-logins.csv", encoding="utf-8-sig", newline="") as f:
                rows = list(csv.DictReader(f))
            sql = (Path(tmp) / "logins.sql").read_text(encoding="utf-8")
            self.assertEqual([r["user"] for r in rows], ["p011", "p012"])
            for r in rows:
                self.assertEqual((r["participant"], r["server"], r["port"], r["database"]),
                                 (r["user"], "pg-test.postgres.database.azure.com", "5432", "contoso_am"))
                self.assertIn(f"CREATE ROLE {r['user']} LOGIN PASSWORD '{r['password']}';", sql)
            with self.assertRaises(SystemExit):
                run()
            run("--force")
            with self.assertRaises(SystemExit) as error:
                run("--force", participants="u011")
            self.assertIn("pNNN", str(error.exception.code))


if __name__ == "__main__":
    unittest.main()
