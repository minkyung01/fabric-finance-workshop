# %% [markdown]
# # 03. 위험 이벤트 만들고 Eventhouse로 보내기
#
# 02장에서 `01_ingest_validate`가 계산한 투자 한도 점검 결과(`ops.limit_check`)에서 한도를 넘은 펀드를 찾아, Operations agent가 감시할 위험 이벤트를 만듭니다.
#
# 1. 한도를 넘은 펀드의 리밸런싱안을 하나씩 적용해 보고, 모든 한도를 해소하면서 해소 기한 안에 끝나는 안을 고릅니다(`ops.option_eval`).
# 2. 한도를 넘은 펀드마다 위험 이벤트 1건을 만들고 가장 싼 리밸런싱안을 추천안으로 정합니다(`ops.risk_event`).
# 3. 위험 이벤트를 Eventhouse `eh_am`의 `LimitRiskEvent` 테이블에 `open` 상태로 보냅니다.
#
# 추천안은 계산으로 정하고, 최종 결정은 운용 담당자가 Teams에서 합니다. 이 Notebook은 보유 수량이나 주문을 바꾸지 않습니다.
#
# 시작 전: 05장 1단계에서 `LimitRiskEvent` 테이블을 만들고, 5단계에서 Operations agent를 Start한 다음에 실행합니다.
# 도구 모음의 Run all을 누릅니다. 약 1–2분 걸립니다. 실행이 끝나면 각 셀의 예상 결과와 비교합니다.

# %% [parameters]
base_date = "2026-11-13"
eventhouse_name = "eh_am"
send_to_eventhouse = True

# %% [markdown]
# ## 1. 리밸런싱안 평가
#
# 한도를 넘은 펀드의 리밸런싱안(`gold.rebalance_option`)을 하나씩 적용합니다. 매도 수량은 기준일 종가로 팔고, 자산총액은 예상 비용만큼 줄어든다고 봅니다.
# 채무증권을 팔면 그 종목과 실질 차주(신용보강 제공자가 있으면 그 회사, 없으면 발행사)의 비중이 함께 줄어듭니다.
#
# | 열 | 뜻 |
# |---|---|
# | `target_id`, `target_name`, `after_target_weight_pct` | 한도를 넘은 대상과, 매도 후 그 대상의 비중 |
# | `cures_limits` | 매도 후 이 펀드의 모든 종목·실질 차주 비중이 한도 이하인가 |
# | `done_date`, `meets_deadline` | 기준일에 시작하면 매도가 끝나는 날, 그날이 해소 기한 이전인가 |
# | `feasible`, `cost_rank` | 두 조건을 모두 만족하는가, 만족하는 안 중 비용 순위 |
#
# 예상 결과: `ops.option_eval     5행`. `feasible`인 안은 S4(1순위, 3,480,000원)·S5(2순위, 7,604,000원)입니다.
# S1은 2026-11-27에 끝나 해소 기한(2026-11-20)을 넘기고, S2·S3는 매도 후에도 Tailspin건설이 각각 4.29%·3.35%로 초과입니다.

# %%
from datetime import date, datetime, timedelta, timezone

base_date = str(base_date).strip()[:10]
BASE = date.fromisoformat(base_date)
NOW = datetime.now(timezone.utc).replace(tzinfo=None)

checks = [r.asDict() for r in spark.table("ops.limit_check").collect()]
check_dates = sorted({str(c["base_date"]) for c in checks})
if check_dates != [base_date]:
    raise ValueError(f"ops.limit_check 기준일 {check_dates}이 base_date={base_date}와 다릅니다. 01_ingest_validate를 같은 기준일로 먼저 실행하세요.")
warn_ratio = {r.rule_id: r.warn_ratio_pct for r in spark.table("gold.limit_rule").collect()}
rating = {r.issuer_id: r.long_rating for r in spark.table("gold.issuer").collect()}
securities = {r.sec_id: r for r in spark.sql("""
    SELECT sec_id, sec_name, sec_class, close_price, COALESCE(guarantor_id, issuer_id) AS obligor_id
    FROM gold.security""").collect()}


def save(table, rows, schema):
    columns = [c.split()[0] for c in schema.split(",")]
    (spark.createDataFrame([tuple(r[c] for c in columns) for r in rows], schema)
     .write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(table))
    print(f"{table:<16} {len(rows):>5,}행")


def after_trade(fund_checks, sec_id, sell_qty, cost):
    """sell_qty를 기준일 종가로 팔고 비용을 뺀 뒤의 대상별 (비중, 상태)"""
    s = securities[sec_id]
    sold = sell_qty * s.close_price
    hit = {sec_id, s.obligor_id} if s.sec_class == "채무증권" else {sec_id}
    total = fund_checks[0]["total_asset_krw"] - cost
    out = {}
    for c in fund_checks:
        mv = c["market_value_krw"] - (sold if c["target_id"] in hit else 0)
        weight = mv / total * 100
        warn = c["limit_pct"] * warn_ratio[c["rule_id"]] / 100
        out[c["target_id"]] = (weight, "초과" if weight > c["limit_pct"] else "주의" if weight >= warn else "정상")
    return out


def breached_targets(fund):
    """펀드에서 한도를 넘은 대상(종목 먼저, 같은 유형은 ID 순)"""
    return sorted((c for c in checks if c["fund_code"] == fund and c["status"] == "초과"),
                  key=lambda c: (c["target_type"] != "종목", c["target_id"]))


evals = []
for o in spark.table("gold.rebalance_option").collect():
    fund_checks = [c for c in checks if c["fund_code"] == o.fund_code]
    breached = breached_targets(o.fund_code)
    if not breached:
        continue
    target = breached[0]
    deadline = min(c["cure_deadline"] for c in breached)
    after = after_trade(fund_checks, o.sec_id, o.sell_qty, o.est_cost_krw)
    done = BASE + timedelta(days=o.days_to_complete)
    cures = all(status != "초과" for _, status in after.values())
    evals.append({"base_date": BASE, "fund_code": o.fund_code, "option_id": o.option_id, "option_name": o.option_name,
                  "method": o.method, "sec_id": o.sec_id, "sell_qty": o.sell_qty,
                  "sell_amount_krw": float(o.sell_qty * securities[o.sec_id].close_price), "est_cost_krw": o.est_cost_krw,
                  "days_to_complete": o.days_to_complete, "done_date": done, "cure_deadline": deadline,
                  "target_id": target["target_id"], "target_name": target["target_name"],
                  "after_target_weight_pct": round(after[target["target_id"]][0], 4),
                  "cures_limits": cures, "meets_deadline": done <= deadline, "feasible": cures and done <= deadline,
                  "cost_rank": None})
for fund in {e["fund_code"] for e in evals}:
    feasible = sorted((e for e in evals if e["fund_code"] == fund and e["feasible"]),
                      key=lambda e: (e["est_cost_krw"], e["option_id"]))
    for rank, e in enumerate(feasible, 1):
        e["cost_rank"] = rank

save("ops.option_eval", evals,
     "base_date date, fund_code string, option_id string, option_name string, method string, sec_id string, sell_qty long, "
     "sell_amount_krw double, est_cost_krw long, days_to_complete int, done_date date, cure_deadline date, target_id string, "
     "target_name string, after_target_weight_pct double, cures_limits boolean, meets_deadline boolean, feasible boolean, "
     "cost_rank int")
display(spark.sql("""
SELECT fund_code, option_id, option_name, est_cost_krw, done_date, cure_deadline, target_name,
       ROUND(after_target_weight_pct, 2) AS after_target_weight_pct, cures_limits, meets_deadline, feasible, cost_rank
FROM ops.option_eval
ORDER BY fund_code, est_cost_krw
"""))

# %% [markdown]
# ## 2. 위험 이벤트와 추천 리밸런싱안
#
# 한도를 넘은 펀드마다 이벤트를 1건씩 만듭니다. 추천안은 위 표에서 `cost_rank = 1`인 안이고, 이벤트 ID는 `LIM-<펀드 코드>-<기준일>` 형식입니다.
#
# 승인을 반영하고 있는(`approved`) 이벤트는 상태를 그대로 두고 다시 보내지 않습니다. 이전 실행에서 만든 이벤트 중 이번에 다시 만들지 않은 이벤트(예: `resolved`)는 그대로 남깁니다.
#
# 예상 결과: 1행이 나옵니다. `LIM-BDST01-20261113`, Contoso 단기채권 펀드, 실질 차주 Tailspin건설 4.29%(한도 3%, 등급 BBB+) 초과(2026-11-10부터),
# 해소 기한 2026-11-20, 추천안 `OPT-S4`, 비용 `3,480,000`원, 매도 후 2.84%, 상태 `open`입니다.

# %%
best = {e["fund_code"]: e for e in evals if e["cost_rank"] == 1}
events = []
for fund in sorted({c["fund_code"] for c in checks if c["status"] == "초과"}):
    breached = breached_targets(fund)
    target = breached[0]
    since = min(c["breach_since"] for c in breached if c["breach_since"])
    deadline = min(c["cure_deadline"] for c in breached)
    b = best.get(fund) or {}
    events.append({
        "event_id": f"LIM-{fund}-{BASE:%Y%m%d}", "base_date": BASE, "fund_code": fund, "fund_name": target["fund_name"],
        "risk_reason": ", ".join(f"{c['target_name']} {c['weight_pct']:.2f}%(한도 {c['limit_pct']:.2f}%)" if c["target_type"] == "종목"
                                 else f"{c['target_name']} 실질 차주 합산 {c['weight_pct']:.2f}%"
                                      f"(한도 {c['limit_pct']:.2f}%, 등급 {rating.get(c['target_id']) or '무등급'})"
                                 for c in breached)
                       + f" 초과 — {since}부터, 해소 기한 {deadline}",
        "rule_id": target["rule_id"], "target_type": target["target_type"], "target_id": target["target_id"],
        "target_name": target["target_name"], "weight_pct": round(target["weight_pct"], 2), "limit_pct": target["limit_pct"],
        "breach_since": since, "cure_deadline": deadline,
        "recommended_option_id": b.get("option_id"), "recommended_option_name": b.get("option_name"),
        "option_cost_krw": b.get("est_cost_krw"),
        "expected_weight_pct": round(b["after_target_weight_pct"], 2) if b else None,
        "status": "open", "created_at": NOW})

if spark.catalog.tableExists("ops.risk_event"):
    previous = {r.event_id: r.asDict() for r in spark.table("ops.risk_event").collect()}
    for e in events:
        if previous.get(e["event_id"], {}).get("status") == "approved":
            e["status"] = "approved"
    events += [p for event_id, p in previous.items() if event_id not in {e["event_id"] for e in events}]
save("ops.risk_event", events,
     "event_id string, base_date date, fund_code string, fund_name string, risk_reason string, rule_id string, "
     "target_type string, target_id string, target_name string, weight_pct double, limit_pct double, breach_since date, "
     "cure_deadline date, recommended_option_id string, recommended_option_name string, option_cost_krw long, "
     "expected_weight_pct double, status string, created_at timestamp")
risk_events = spark.table("ops.risk_event").collect()
display(spark.sql("""
SELECT event_id, fund_code, fund_name, risk_reason, target_name, weight_pct, limit_pct, cure_deadline,
       recommended_option_id, option_cost_krw, expected_weight_pct, status
FROM ops.risk_event
ORDER BY event_id
"""))

# %% [markdown]
# ## 3. Eventhouse로 보내기
#
# 같은 작업 영역에서 이름으로 Eventhouse `eh_am`을 찾아, `open` 상태인 이벤트를 `LimitRiskEvent`에 한 행씩 추가합니다.
# Operations agent는 `event_status`가 `open`인 이벤트를 찾으면 Teams로 리밸런싱안을 제안합니다.
#
# 예상 결과: `LIM-BDST01-20261113: LimitRiskEvent에 open 추가` 한 줄과, Eventhouse에서 다시 읽은 1행짜리 표가 나옵니다.
# `LimitRiskEvent 테이블이 없습니다` 오류가 나면 05장 1단계에서 테이블을 먼저 만듭니다.

# %%
import pandas as pd
import requests
import sempy.fabric as fabric

workspace_id = fabric.get_workspace_id()
eventhouses = fabric.FabricRestClient().get(f"v1/workspaces/{workspace_id}/eventhouses").json()["value"]
matches = [e for e in eventhouses if e["displayName"] == eventhouse_name]
if len(matches) != 1:
    raise ValueError(f"현재 작업 영역에 {eventhouse_name} Eventhouse가 정확히 1개 있어야 합니다. 05장 1단계를 확인하세요.")
kusto_uri = matches[0]["properties"]["queryServiceUri"]
headers = {"Authorization": "Bearer " + notebookutils.credentials.getToken("kusto")}


def kql_text(value):
    return "'" + str(value).replace("\\", "\\\\").replace("'", "\\'") + "'" if value is not None else "''"


def kql_real(value):
    return f"real({value})" if value is not None else "real(null)"


def kusto(endpoint, command):
    response = requests.post(f"{kusto_uri}/v1/rest/{endpoint}", headers=headers,
                             json={"db": eventhouse_name, "csl": command}, timeout=60)
    response.raise_for_status()
    result = response.json()
    if result.get("Exceptions"):
        raise RuntimeError(f"Kusto 요청 실패: {result['Exceptions']}")
    table = result["Tables"][0]
    return pd.DataFrame(table["Rows"], columns=[c["ColumnName"] for c in table["Columns"]])


def send(ev, status):
    kusto("mgmt", f""".set-or-append LimitRiskEvent <|
print event_id = {kql_text(ev.event_id)}, status_time = now(), event_status = {kql_text(status)},
      fund_code = {kql_text(ev.fund_code)}, fund_name = {kql_text(ev.fund_name)}, risk_reason = {kql_text(ev.risk_reason)},
      target_id = {kql_text(ev.target_id)}, target_name = {kql_text(ev.target_name)},
      exposure_pct = {kql_real(ev.weight_pct)}, limit_pct = {kql_real(ev.limit_pct)},
      cure_deadline = datetime({ev.cure_deadline}), recommended_option_id = {kql_text(ev.recommended_option_id)},
      recommended_option_name = {kql_text(ev.recommended_option_name)}, option_cost_krw = tolong({ev.option_cost_krw or 0}),
      expected_exposure_pct = {kql_real(ev.expected_weight_pct)}""")
    print(f"{ev.event_id}: LimitRiskEvent에 {status} 추가")


if send_to_eventhouse:
    if kusto("mgmt", ".show tables | where TableName == 'LimitRiskEvent'").empty:
        raise ValueError("LimitRiskEvent 테이블이 없습니다. 05장 1단계에서 테이블을 먼저 만드세요.")
    to_send = [ev for ev in risk_events if ev.status == "open"]
    if not to_send:
        print("open 상태인 위험 이벤트가 없어 보내지 않았습니다.")
    for ev in to_send:
        send(ev, "open")
    display(kusto("query", "LimitRiskEvent | project status_time, event_id, event_status, fund_code, target_name, exposure_pct, "
                           "limit_pct, recommended_option_id, option_cost_krw | order by status_time asc"))
