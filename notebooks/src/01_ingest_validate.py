# %% [markdown]
# # 01. 적재 데이터 검증과 Gold 테이블 만들기
#
# 파이프라인 `pl_am_ingest`의 Copy job 작업(`cj_am_ingest`)이 PostgreSQL 원천 테이블 10개를 Lakehouse `lh_am`에 복사하면, 이어서 이 Notebook이 실행됩니다.
# 복사된 데이터를 검증하고, 통과하면 Ontology와 Data agent가 읽을 `gold` 테이블과 투자 한도 점검 결과 `ops.limit_check`를 만듭니다.
#
# | 검증 | 확인하는 것 | 실패하면 |
# |---|---|---|
# | V01 원천 적재 | 원천 테이블 10개가 있고 필요한 열과 행이 있는가 | Copy 작업의 실행 결과와 대상 테이블 이름을 확인합니다 |
# | V02 키 중복 | 테이블마다 키(종목 ID, 펀드 코드 등)가 한 번씩만 나오는가 | 원천에 중복 행이 있는지, Copy를 Append로 두 번 실행했는지 확인합니다 |
# | V03 코드 연결 | 시스템마다 다른 종목·펀드·발행사 코드가 모두 기준정보와 연결되고, 신용등급이 등급 체계 안에 있는가 | 연결되지 않은 코드를 원천 담당자에게 알립니다 |
# | V04 기준일 데이터 | 기준일 종가와, 기준일 또는 그 이전의 보유 수량·현금 스냅샷이 있는가 | 휴장일인지, 시세 적재가 끝나지 않았는지 확인합니다 |
#
# 검증 결과는 실행할 때마다 `ops.validation_log`에 쌓입니다. 하나라도 실패하면 Gold를 덮어쓰지 않고 오류로 끝나므로 파이프라인 실행도 실패로 표시되고, 이전에 만든 Gold는 그대로 남습니다.
#
# 이 Notebook은 Lakehouse `lh_am`을 연결해 실행합니다(02장 1단계). 파이프라인은 `base_date`를 매개 변수로 넘깁니다.
# 직접 실행할 때는 도구 모음의 Run all을 누릅니다. 약 2–3분 걸립니다. 실행이 끝나면 각 셀의 예상 결과와 비교합니다.

# %% [parameters]
base_date = "2026-11-13"
refresh_graph = True
wait_for_graph = True

# %% [markdown]
# ## 1. 원천 테이블 확인 (V01·V02)
#
# Copy 작업이 만든 테이블을 `dbo`, `bronze`, `am` 스키마에서 차례로 찾습니다. 이름이 `ref_fund`이든 `am_ref_fund`이든 찾습니다.
# 데이터가 수백 행 이하로 작으므로 Spark로 읽은 뒤 Python에서 검증합니다. 원천의 numeric은 실수로, 날짜는 `yyyy-MM-dd` 문자열로 맞춥니다.
#
# 예상 결과: 원천 테이블 10개의 위치와 행 수(`ref_issuer` 10행 … `mkt_price` 120행 … `oms_rebalance_option` 5행)가 나오고,
# `V01 원천 적재: 통과`, `V02 키 중복: 통과`가 출력됩니다.

# %%
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

base_date = str(base_date).strip()[:10]
BASE = date.fromisoformat(base_date)
RUN_TIME = datetime.now(timezone.utc).replace(tzinfo=None)
for schema in ("gold", "ops"):
    spark.sql(f"CREATE SCHEMA IF NOT EXISTS {schema}")

REQUIRED = {
    "ref_issuer": ["issuer_id", "issuer_name", "issuer_type", "industry"],
    "ref_security": ["sec_id", "isin", "short_code", "sec_name", "sec_type", "sec_class", "issuer_id", "maturity_date"],
    "ref_fund": ["oms_fund_code", "std_fund_code", "fund_name", "fund_type", "manager_team", "inception_date"],
    "fa_fund_cash": ["std_fund_code", "as_of_date", "cash_other_krw"],
    "oms_holding": ["oms_fund_code", "sec_code", "quantity", "as_of_date"],
    "mkt_price": ["isin", "trade_date", "close_price"],
    "cmp_limit_rule": ["rule_id", "rule_name", "scope", "min_rating", "limit_pct", "warn_ratio_pct", "cure_days",
                       "legal_basis", "rule_text"],
    "crd_issuer_rating": ["issuer_id", "rating", "effective_date", "agency"],
    "crd_credit_support": ["support_id", "isin", "guarantor_id", "support_type", "project_name", "agreement_date"],
    "oms_rebalance_option": ["option_id", "oms_fund_code", "sec_code", "option_name", "method", "sell_qty",
                             "days_to_complete", "est_cost_krw", "prepared_date"],
}
KEYS = {
    "ref_issuer": [["issuer_id"]],
    "ref_security": [["sec_id"], ["isin"], ["short_code"]],
    "ref_fund": [["oms_fund_code"], ["std_fund_code"]],
    "fa_fund_cash": [["std_fund_code", "as_of_date"]],
    "oms_holding": [["oms_fund_code", "sec_code", "as_of_date"]],
    "mkt_price": [["isin", "trade_date"]],
    "cmp_limit_rule": [["rule_id"], ["scope", "min_rating"]],
    "crd_issuer_rating": [["issuer_id", "effective_date"]],
    "crd_credit_support": [["support_id"], ["isin"]],
    "oms_rebalance_option": [["option_id"]],
}
results = []


def record(check_id, check_name, problems):
    detail = "이상 없음" if not problems else "; ".join(problems[:3]) + (f" 외 {len(problems) - 3}건" if len(problems) > 3 else "")
    results.append((RUN_TIME, base_date, check_id, check_name, not problems, detail))
    print(f"{check_id} {check_name}: {'통과' if not problems else '실패 — ' + detail}")


def finish_validation():
    log = spark.createDataFrame(results, "run_time timestamp, base_date string, check_id string, check_name string, "
                                         "passed boolean, detail string")
    log.write.mode("append").saveAsTable("ops.validation_log")
    display(log)
    failed = [f"{check_id} {name}: {detail}" for _, _, check_id, name, passed, detail in results if not passed]
    if failed:
        raise ValueError("[검증 실패] " + " / ".join(failed) + " — ops.validation_log를 확인하세요.")


def find_source(name):
    for schema in ("dbo", "bronze", "am"):
        for table in (name, f"am_{name}"):
            try:
                if spark.catalog.tableExists(f"{schema}.{table}"):
                    return f"{schema}.{table}"
            except Exception:
                continue
    return None


def plain(column, value):
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, date):  # datetime도 date의 하위 형식입니다.
        return value.isoformat()[:10]
    if column.endswith("_date") and isinstance(value, str):
        return value[:10]
    return value


src, problems = {}, []
for name, columns in REQUIRED.items():
    table = find_source(name)
    if table is None:
        problems.append(f"{name} 테이블 없음")
        print(f"{name:<22} (없음)")
        continue
    df = spark.table(table)
    missing = [c for c in columns if c not in [col.lower() for col in df.columns]]
    src[name] = [{k.lower(): plain(k.lower(), v) for k, v in r.asDict().items()} for r in df.collect()]
    if missing:
        problems.append(f"{table} 열 없음: {', '.join(missing)}")
    elif not src[name]:
        problems.append(f"{table} 행 없음")
    print(f"{name:<22} {table:<34} {len(src[name]):>5,}행")
record("V01", "원천 적재", problems)
if problems:
    finish_validation()

problems = []
for name, keys in KEYS.items():
    for key in keys:
        counts = {}
        for r in src[name]:
            k = tuple(r[c] for c in key)
            counts[k] = counts.get(k, 0) + 1
        duplicated = [k for k, n in counts.items() if n > 1]
        if duplicated:
            problems.append(f"{name}.{'+'.join(key)} 중복 {len(duplicated)}개(예: {'/'.join(map(str, duplicated[0]))})")
record("V02", "키 중복", problems)

# %% [markdown]
# ## 2. 코드 연결 확인 (V03)
#
# 같은 종목·펀드·발행사를 시스템마다 다른 코드로 부릅니다. 연결이 하나라도 끊기면 한도 비중이 틀리게 계산되므로 Gold를 만들기 전에 확인합니다.
#
# | 원천 | 종목 코드 | 펀드 코드 | 발행사 코드 |
# |---|---|---|---|
# | 기준정보 `ref_security`, `ref_fund`, `ref_issuer` | 종목 ID(`SEC-8011`), ISIN, 단축코드 | 운용 코드(`BDST01`)와 표준코드 | 발행사 ID(`ISS-801`) |
# | 운용시스템 `oms_holding`, `oms_rebalance_option` | 주식은 `A`+단축코드(`A900310`), 채무증권은 ISIN(`QZ6700811017`) | 운용 코드 | — |
# | 사무관리 `fa_fund_cash` | — | 표준코드(`QZ5301000558`) | — |
# | 시세 `mkt_price` | ISIN | — | — |
# | 신용평가 `crd_issuer_rating` | — | — | 발행사 ID(`ISS-301`) |
# | 신용보강 `crd_credit_support` | ISIN | — | 보강 제공자의 발행사 ID(`guarantor_id`) |
#
# PF-ABCP의 발행사는 SPC(`Alpine제일차`)라 이름만 봐서는 건설사와 관계가 보이지 않습니다. 상환을 책임지는 건설사는 신용보강 약정 `crd_credit_support`에만 있으므로,
# 이 연결이 끊기면 실질 차주 합산 비중이 틀립니다. 신용등급은 국내 장기 등급 체계(AAA … D) 안의 기호여야 합니다.
#
# 예상 결과: `V03 코드 연결: 통과`

# %%
RATING_SCALE = ["AAA", "AA+", "AA", "AA-", "A+", "A", "A-", "BBB+", "BBB", "BBB-",
                "BB+", "BB", "BB-", "B+", "B", "B-", "CCC", "CC", "C", "D"]
securities = {r["sec_id"]: r for r in src["ref_security"]}
issuers = {r["issuer_id"]: r for r in src["ref_issuer"]}
funds = {r["oms_fund_code"]: r for r in src["ref_fund"]}
fund_by_std = {r["std_fund_code"]: r["oms_fund_code"] for r in src["ref_fund"]}
sec_by_isin = {r["isin"]: r["sec_id"] for r in src["ref_security"]}
sec_by_oms = {(r["isin"] if r["sec_class"] == "채무증권" else "A" + r["short_code"]): r["sec_id"] for r in src["ref_security"]}
support = {r["isin"]: r for r in src["crd_credit_support"]}

problems = []
for s in securities.values():
    if s["issuer_id"] not in issuers:
        problems.append(f"ref_security {s['sec_id']}의 발행사 {s['issuer_id']} 없음")
for r in src["crd_credit_support"]:
    if r["isin"] not in sec_by_isin:
        problems.append(f"crd_credit_support ISIN {r['isin']} → ref_security에 없음")
    if r["guarantor_id"] not in issuers:
        problems.append(f"crd_credit_support 보강 제공자 {r['guarantor_id']} → ref_issuer에 없음")
for r in src["crd_issuer_rating"]:
    if r["issuer_id"] not in issuers:
        problems.append(f"crd_issuer_rating 발행사 {r['issuer_id']} → ref_issuer에 없음")
    if r["rating"] not in RATING_SCALE:
        problems.append(f"crd_issuer_rating {r['issuer_id']} 등급 {r['rating']} → 등급 체계에 없음")
for r in src["cmp_limit_rule"]:
    if r["min_rating"] and r["min_rating"] not in RATING_SCALE:
        problems.append(f"cmp_limit_rule {r['rule_id']} 최소 등급 {r['min_rating']} → 등급 체계에 없음")
for table in ("oms_holding", "oms_rebalance_option"):
    for r in src[table]:
        if r["oms_fund_code"] not in funds:
            problems.append(f"{table} 펀드 코드 {r['oms_fund_code']} → ref_fund에 없음")
        if r["sec_code"] not in sec_by_oms:
            problems.append(f"{table} 종목 코드 {r['sec_code']} → ref_security에 없음")
for r in src["fa_fund_cash"]:
    if r["std_fund_code"] not in fund_by_std:
        problems.append(f"fa_fund_cash 표준코드 {r['std_fund_code']} → ref_fund에 없음")
for code in sorted({r["isin"] for r in src["mkt_price"]} - sec_by_isin.keys()):
    problems.append(f"mkt_price ISIN {code} → ref_security에 없음")
record("V03", "코드 연결", problems)

# %% [markdown]
# ## 3. 기준일 데이터 확인 (V04)과 검증 기록
#
# 기준일(`base_date`) 평가에는 기준일 종가와, 기준일 또는 그 이전의 가장 최근 보유 수량·현금 스냅샷이 필요합니다.
# 휴장일이나 시세가 아직 들어오지 않은 날을 기준일로 주면 여기서 실패합니다. 02장에서 일부러 실패시켜 진단해 봅니다.
#
# 예상 결과: `V04 기준일 데이터: 통과`가 출력되고, 이번 실행의 검증 결과 4행(모두 `passed` = true)이 표로 나옵니다. 같은 행이 `ops.validation_log`에 추가됩니다.
# 기준일을 `2026-11-14`(토요일)로 주면 `[검증 실패] V04 기준일 데이터: 기준일 2026-11-14 종가가 없는 보유 종목 12개(SEC-1011 등) …` 오류로 멈춥니다.

# %%
snapshot_date = {}
for r in src["oms_holding"]:
    if r["as_of_date"] <= base_date:
        snapshot_date[r["oms_fund_code"]] = max(snapshot_date.get(r["oms_fund_code"], ""), r["as_of_date"])
holdings = [r for r in src["oms_holding"] if r["as_of_date"] == snapshot_date.get(r["oms_fund_code"])]
cash_rows = {}
for r in src["fa_fund_cash"]:
    fund = fund_by_std.get(r["std_fund_code"])
    if fund and r["as_of_date"] <= base_date and r["as_of_date"] >= cash_rows.get(fund, {}).get("as_of_date", ""):
        cash_rows[fund] = r
close = {sec_by_isin[r["isin"]]: float(r["close_price"]) for r in src["mkt_price"]
         if r["trade_date"] == base_date and r["isin"] in sec_by_isin}

problems = []
for fund in funds:
    if fund not in snapshot_date:
        problems.append(f"{fund}: 기준일 {base_date} 이전 보유 수량 없음")
    if fund not in cash_rows:
        problems.append(f"{fund}: 기준일 {base_date} 이전 현금 잔액 없음")
held = sorted({sec_by_oms[r["sec_code"]] for r in holdings if r["sec_code"] in sec_by_oms})
no_price = [sec_id for sec_id in held if sec_id not in close]
if no_price:
    problems.append(f"기준일 {base_date} 종가가 없는 보유 종목 {len(no_price)}개({no_price[0]} 등)")
record("V04", "기준일 데이터", problems)
finish_validation()

# %% [markdown]
# ## 4. Gold 테이블 만들기
#
# 검증을 통과한 데이터로 Ontology가 바인딩할 `gold` 테이블을 만듭니다. 시스템마다 다른 코드는 종목 ID(`sec_id`)와 운용 펀드 코드(`fund_code`)로 통일하고, 원래 코드도 열로 남깁니다.
# 평가액은 수량 × 기준일 종가(채무증권은 액면 1만 원당 가격)이고, 펀드 자산총액은 보유 평가액 합계 + 현금·기타 자산입니다.
#
# 신용보강 약정은 종목에 붙여 `gold.security`의 `guarantor_id`(보강 제공자), `support_type`, `project_name`으로 남깁니다.
# 발행사에는 기준일 현재 장기 신용등급(`long_rating`)과 직전 등급, 그 회사가 실질 차주일 때 적용할 한도 규칙(`obligor_rule_id`, `obligor_limit_pct`)을 붙입니다.
# 실질 차주가 될 수 없는 발행사(SPC, 주식만 있는 회사)는 한도 규칙이 비어 있습니다.
#
# 05장에서 승인한 리밸런싱(`ops.trade_log`)이 있으면 기준일 종가로 모두 체결된 것으로 보고 수량과 현금을 바꿉니다.
# 공용 PostgreSQL 원천은 읽기 전용이므로, 실습에서는 이 방법으로 운용시스템의 체결 반영을 대신합니다.
#
# | 테이블 | 행 | 키 |
# |---|---|---|
# | `gold.issuer` 발행사 | 10 | `issuer_id` |
# | `gold.security` 종목 | 12 | `sec_id` |
# | `gold.fund` 펀드 | 3 | `fund_code` |
# | `gold.holding` 보유 종목 | 21 | `holding_id`(펀드 코드와 종목 ID) |
# | `gold.limit_rule` 한도 규칙 | 4 | `rule_id` |
# | `gold.rebalance_option` 리밸런싱안 | 5 | `option_id` |
# | `gold.price` 일별 종가 | 120 | `sec_id`, `trade_date` |
#
# 예상 결과: 위 표와 같은 행 수가 출력됩니다. 05장에서 승인을 반영한 뒤에는 `반영한 체결: TRD-LIM-BDST01-20261113 …` 한 줄이 먼저 나옵니다.

# %%
D = date.fromisoformat
oms_code = {sec_id: code for code, sec_id in sec_by_oms.items()}
qty = {}
for r in holdings:
    key = (r["oms_fund_code"], sec_by_oms[r["sec_code"]])
    qty[key] = qty.get(key, 0) + int(r["quantity"])
cash = {fund: float(cash_rows[fund]["cash_other_krw"]) for fund in funds}

if spark.catalog.tableExists("ops.trade_log"):
    for t in sorted((r.asDict() for r in spark.table("ops.trade_log").collect()), key=lambda t: t["trade_id"]):
        if str(t["trade_date"])[:10] > base_date:
            continue
        qty[(t["fund_code"], t["sec_id"])] -= t["sell_qty"]
        cash[t["fund_code"]] += t["sell_qty"] * close[t["sec_id"]] - t["est_cost_krw"]
        print(f"반영한 체결: {t['trade_id']} {t['fund_code']} {securities[t['sec_id']]['sec_name']} "
              f"{t['sell_qty']:,} 매도, 비용 {t['est_cost_krw']:,}원")


def valuation(prices):
    """펀드별 보유 평가액({(펀드, 종목): 원})과 자산총액({펀드: 원})"""
    mv = {key: q * prices[key[1]] for key, q in qty.items() if q}
    total = {fund: cash[fund] + sum(v for (f, _), v in mv.items() if f == fund) for fund in funds}
    return mv, total


def obligor_of(s):
    """채무증권의 실질 차주: 신용보강 약정이 있으면 보강 제공자, 없으면 발행사"""
    return support[s["isin"]]["guarantor_id"] if s["isin"] in support else s["issuer_id"]


def ratings_of(issuer_id, day):
    """day 또는 그 이전에 발표된 등급(최근 것부터)"""
    return sorted((r for r in src["crd_issuer_rating"] if r["issuer_id"] == issuer_id and r["effective_date"] <= day),
                  key=lambda r: r["effective_date"], reverse=True)


obligor_rules = sorted((r for r in src["cmp_limit_rule"] if r["scope"] == "실질 차주"), key=lambda r: -float(r["limit_pct"]))


def obligor_rule(rating):
    """등급에 맞는 실질 차주 한도 규칙. 등급이 없으면 최소 등급이 비어 있는 규칙(BBB+ 이하·무등급)"""
    return next(r for r in obligor_rules
                if not r["min_rating"] or (rating and RATING_SCALE.index(rating) <= RATING_SCALE.index(r["min_rating"])))


def save(table, rows, schema):
    columns = [c.split()[0] for c in schema.split(",")]
    (spark.createDataFrame([tuple(r[c] for c in columns) for r in rows], schema)
     .write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(table))
    print(f"{table:<24} {len(rows):>5,}행")


def num(value):
    return None if value is None else float(value)


mv, total = valuation(close)
obligor_ids = {obligor_of(s) for s in securities.values() if s["sec_class"] == "채무증권"}
issuer_rows = []
for issuer_id, i in issuers.items():
    history = ratings_of(issuer_id, base_date)
    rule = obligor_rule(history[0]["rating"] if history else None) if issuer_id in obligor_ids else None
    issuer_rows.append({**i, "long_rating": history[0]["rating"] if history else None,
                        "rating_date": D(history[0]["effective_date"]) if history else None,
                        "prev_long_rating": history[1]["rating"] if len(history) > 1 else None,
                        "obligor_rule_id": rule["rule_id"] if rule else None,
                        "obligor_limit_pct": float(rule["limit_pct"]) if rule else None})
save("gold.issuer", issuer_rows,
     "issuer_id string, issuer_name string, issuer_type string, industry string, long_rating string, rating_date date, "
     "prev_long_rating string, obligor_rule_id string, obligor_limit_pct double")
save("gold.security", [{**s, "oms_code": oms_code[s["sec_id"]], "maturity_date": D(s["maturity_date"]) if s["maturity_date"] else None,
                        "guarantor_id": support.get(s["isin"], {}).get("guarantor_id"),
                        "support_type": support.get(s["isin"], {}).get("support_type"),
                        "project_name": support.get(s["isin"], {}).get("project_name"),
                        "close_price": close.get(s["sec_id"]), "base_date": BASE} for s in securities.values()],
     "sec_id string, isin string, short_code string, oms_code string, sec_name string, sec_type string, sec_class string, "
     "issuer_id string, maturity_date date, guarantor_id string, support_type string, project_name string, "
     "close_price double, base_date date")
save("gold.fund", [{**f, "fund_code": code, "inception_date": D(f["inception_date"]), "cash_other_krw": cash[code],
                    "total_asset_krw": round(total[code], 2), "base_date": BASE} for code, f in funds.items()],
     "fund_code string, std_fund_code string, fund_name string, fund_type string, manager_team string, inception_date date, "
     "cash_other_krw double, total_asset_krw double, base_date date")
save("gold.holding", [{"holding_id": f"{fund}|{sec_id}", "fund_code": fund, "sec_id": sec_id, "oms_sec_code": oms_code[sec_id],
                       "quantity": q, "close_price": close[sec_id], "market_value_krw": round(mv[(fund, sec_id)], 2),
                       "weight_pct": round(mv[(fund, sec_id)] / total[fund] * 100, 4), "base_date": BASE}
                      for (fund, sec_id), q in sorted(qty.items()) if q],
     "holding_id string, fund_code string, sec_id string, oms_sec_code string, quantity long, close_price double, "
     "market_value_krw double, weight_pct double, base_date date")
save("gold.limit_rule", [{**r, "min_rating": r["min_rating"] or None, "limit_pct": num(r["limit_pct"]),
                          "warn_ratio_pct": num(r["warn_ratio_pct"]), "cure_days": int(r["cure_days"])}
                         for r in src["cmp_limit_rule"]],
     "rule_id string, rule_name string, scope string, min_rating string, limit_pct double, warn_ratio_pct double, "
     "cure_days int, legal_basis string, rule_text string")
save("gold.rebalance_option", [{**o, "fund_code": o["oms_fund_code"], "sec_id": sec_by_oms[o["sec_code"]], "oms_sec_code": o["sec_code"],
                                "sell_qty": int(o["sell_qty"]), "days_to_complete": int(o["days_to_complete"]),
                                "est_cost_krw": int(o["est_cost_krw"]), "prepared_date": D(o["prepared_date"])}
                               for o in src["oms_rebalance_option"]],
     "option_id string, fund_code string, sec_id string, oms_sec_code string, option_name string, method string, sell_qty long, "
     "days_to_complete int, est_cost_krw long, prepared_date date")
save("gold.price", [{"sec_id": sec_by_isin[p["isin"]], "isin": p["isin"], "trade_date": D(p["trade_date"]),
                     "close_price": num(p["close_price"])} for p in src["mkt_price"]],
     "sec_id string, isin string, trade_date date, close_price double")

# %% [markdown]
# ## 5. 투자 한도 점검
#
# `gold.limit_rule`의 규칙으로 펀드마다 종목별 비중과 실질 차주별 합산 비중을 점검해 `ops.limit_check`에 씁니다. 규칙은 교육용 가정이며 실제 규정 해석을 대신하지 않습니다.
#
# - 동일종목(`LR-SEC`): 종목 평가액 ÷ 펀드 자산총액 ≤ 10%.
# - 실질 차주 합산(`LR-OBL-AA`, `LR-OBL-A`, `LR-OBL-BBB`, Contoso 내부 기준·가상): 채무증권(사채, PF-ABCP, PF-ABSTB)의 평가액을 실질 차주별로 합칩니다.
#   실질 차주는 신용보강 약정(채무인수·자금보충)이 있으면 보강을 제공한 회사, 없으면 발행사입니다. 지분증권(주식)은 합치지 않습니다.
# - 실질 차주 한도는 그날 현재 가장 최근 신용등급으로 정합니다. AA- 이상 10%, A- ~ A+ 5%, BBB+ 이하·무등급 3%입니다.
# - 비중이 한도를 넘으면 `초과`, 한도의 90% 이상이면 `주의`, 그 밖에는 `정상`입니다. `초과`이면 지금 수량에 그날의 종가와 등급을 적용했을 때
#   연속으로 초과한 첫날(`breach_since`)과 해소 기한(첫날 + 10일)을 함께 적습니다.
#
# 예상 결과: `ops.limit_check 35행`과 정상이 아닌 3행이 출력됩니다.
#
# | 펀드 | 대상 | 비중 / 한도 | 상태 |
# |---|---|---|---|
# | BDST01 | 실질 차주 Tailspin건설(BBB+) | 4.29% / 3.00% | 초과(2026-11-10부터, 해소 기한 2026-11-20) |
# | BDST01 | 실질 차주 Wingtip건설(A) | 4.65% / 5.00% | 주의 |
# | MXBL01 | 실질 차주 Tailspin건설(BBB+) | 2.86% / 3.00% | 주의 |
#
# 11월 10일(화) Tailspin건설의 등급이 A-에서 BBB+로 내려가 한도가 5%에서 3%로 줄었습니다. BDST01이 직접 보유한 Tailspin건설 사채는 0.93%뿐이지만,
# 발행사가 SPC인 PF-ABCP·PF-ABSTB 가운데 Tailspin건설이 채무인수·자금보충을 약정한 2종목을 합치면 4.29%입니다.
# 매주 금요일에만 수기로 점검했기 때문에 11월 13일(금)에야 초과를 발견했습니다. 02장에서 이 파이프라인에 일정을 걸어 매 영업일 점검하게 합니다.

# %%
sec_rule = next(r for r in src["cmp_limit_rule"] if r["scope"] == "종목")


def limit_rows(prices, day):
    mv, total = valuation(prices)
    out = []
    for fund in funds:
        targets, obligor_mv = [], {}
        for (f, sec_id), value in sorted(mv.items()):
            if f != fund:
                continue
            s = securities[sec_id]
            targets.append(("종목", sec_id, s["sec_name"], value, sec_rule))
            if s["sec_class"] == "채무증권":
                obligor_mv[obligor_of(s)] = obligor_mv.get(obligor_of(s), 0) + value
        for issuer_id, value in sorted(obligor_mv.items()):
            history = ratings_of(issuer_id, day)
            targets.append(("실질 차주", issuer_id, issuers[issuer_id]["issuer_name"], value,
                            obligor_rule(history[0]["rating"] if history else None)))
        for target_type, target_id, name, value, rule in targets:
            weight = value / total[fund] * 100
            limit = float(rule["limit_pct"])
            warn = limit * float(rule["warn_ratio_pct"]) / 100
            out.append({"fund_code": fund, "target_type": target_type, "target_id": target_id, "target_name": name,
                        "market_value_krw": value, "total_asset_krw": total[fund], "weight_pct": weight, "limit_pct": limit,
                        "status": "초과" if weight > limit else "주의" if weight >= warn else "정상",
                        "rule_id": rule["rule_id"], "cure_days": int(rule["cure_days"])})
    return out


prices_by_day = {}
for p in src["mkt_price"]:
    if p["trade_date"] <= base_date and p["isin"] in sec_by_isin:
        prices_by_day.setdefault(p["trade_date"], {})[sec_by_isin[p["isin"]]] = float(p["close_price"])
held = {sec_id for (_, sec_id), q in qty.items() if q}
since = {}
for day in sorted(prices_by_day):
    if not held.issubset(prices_by_day[day]):
        continue
    for r in limit_rows(prices_by_day[day], day):
        key = (r["fund_code"], r["target_id"])
        if r["status"] == "초과":
            since.setdefault(key, day)
        else:
            since.pop(key, None)

limit_check = []
for r in limit_rows(close, base_date):
    first = (since.get((r["fund_code"], r["target_id"])) or base_date) if r["status"] == "초과" else None
    limit_check.append({**r, "base_date": BASE, "fund_name": funds[r["fund_code"]]["fund_name"],
                        "market_value_krw": round(r["market_value_krw"], 2), "total_asset_krw": round(r["total_asset_krw"], 2),
                        "weight_pct": round(r["weight_pct"], 4), "breach_since": D(first) if first else None,
                        "cure_deadline": D(first) + timedelta(days=r["cure_days"]) if first else None})
save("ops.limit_check", limit_check,
     "base_date date, fund_code string, fund_name string, target_type string, target_id string, target_name string, "
     "market_value_krw double, total_asset_krw double, weight_pct double, limit_pct double, status string, rule_id string, "
     "breach_since date, cure_deadline date")
for r in sorted(limit_check, key=lambda r: (r["status"] != "초과", r["fund_code"], r["target_type"], r["target_id"])):
    if r["status"] != "정상":
        extra = f" ({r['breach_since']}부터, 해소 기한 {r['cure_deadline']})" if r["status"] == "초과" else ""
        print(f"{r['fund_code']} {r['target_type']} {r['target_name']}: {r['weight_pct']:.2f}% / 한도 {r['limit_pct']:.2f}% "
              f"→ {r['status']}{extra}")

# %% [markdown]
# ## 6. Graph 새로 고침
#
# 03장에서 Ontology `ont_am`의 Graph를 만든 뒤에는 Gold가 바뀔 때마다 Graph도 새로 고쳐야 최신 데이터로 탐색할 수 있습니다.
# 이름이 `ont_am_graph`로 시작하는 Graph model이 있으면 새로 고침을 요청합니다. `wait_for_graph = False`이면 요청만 하고 기다리지 않습니다(승인 반영 Notebook에서 사용).
#
# 예상 결과: 01–02장에서는 아직 Graph가 없으므로 `Graph model이 없어 새로 고침을 건너뜁니다.`가 출력됩니다. 03장 이후에는 `ont_am_graph_…: 새로 고침 요청`과 `→ Completed`가 출력됩니다.

# %%
import time
import sempy.fabric as fabric

if refresh_graph:
    client = fabric.FabricRestClient()
    workspace_id = fabric.get_workspace_id()
    graphs = [g for g in client.get(f"/v1/workspaces/{workspace_id}/items?type=GraphModel").json().get("value", [])
              if g["displayName"].startswith("ont_am_graph")]
    if not graphs:
        print("Graph model이 없어 새로 고침을 건너뜁니다.")
    for g in graphs:
        response = client.post(f"/v1/workspaces/{workspace_id}/graphModels/{g['id']}/jobs/refreshGraph/instances")
        location = response.headers.get("Location")
        print(f"{g['displayName']}: 새로 고침 요청 ({response.status_code})")
        started = time.time()
        while wait_for_graph and location and time.time() - started < 900:
            time.sleep(15)
            status = client.get(location).json().get("status")
            if status in ("Completed", "Failed", "Cancelled", "Deduped"):
                print(f"  → {status} ({int(time.time() - started)}초)")
                break
