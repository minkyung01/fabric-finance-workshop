# %% [markdown]
# # 리밸런싱안 승인 반영
#
# 담당자가 Operations agent의 Teams 제안을 승인(Proceed → Confirm)하면 이 Notebook이 실행됩니다. 직접 실행하지 않습니다.
#
# 1. 위험 이벤트와 추천 리밸런싱안이 맞는지 확인합니다.
# 2. 체결 기록 `ops.trade_log`에 1행을 추가하고, Eventhouse에 `approved` 상태를 기록합니다.
# 3. `01_ingest_validate`를 다시 실행합니다. 01이 체결 기록을 읽어 보유 수량과 현금을 바꾸고 투자 한도를 다시 점검합니다.
# 4. 한도 초과가 해소되었으면 Eventhouse와 `ops.risk_event`에 `resolved` 상태를 기록합니다.
#
# 공용 PostgreSQL 원천은 읽기 전용이므로, 리밸런싱안의 매도 수량이 기준일 종가로 모두 체결된 것으로 보고 Lakehouse에서만 다시 계산합니다. 실제 주문은 내지 않습니다.

# %% [parameters]
event_id = "LIM-BDST01-20261113"
option_id = "OPT-S4"

# %% [markdown]
# ## 1. 위험 이벤트와 리밸런싱안 확인
#
# 예상 결과: `LIM-BDST01-20261113 BDST01 Contoso 단기채권 펀드: 추천안 OPT-S4 Alpine제삼차 PF-ABSTB 전량 매도(주관 증권사 중개), 비용 3,480,000원, 상태 open`

# %%
from datetime import datetime, timezone

found = [r for r in spark.table("ops.risk_event").collect() if r.event_id == event_id]
if len(found) != 1:
    raise ValueError(f"{event_id} 위험 이벤트가 정확히 1행이어야 합니다. 조회 행 수: {len(found)}")
ev = found[0]
print(f"{ev.event_id} {ev.fund_code} {ev.fund_name}: 추천안 {ev.recommended_option_id} {ev.recommended_option_name}, "
      f"비용 {ev.option_cost_krw or 0:,}원, 상태 {ev.status}")
if option_id != ev.recommended_option_id:
    raise ValueError(f"option_id={option_id!r}가 이벤트의 추천 리밸런싱안 {ev.recommended_option_id!r}와 다릅니다.")
options = [r for r in spark.table("ops.option_eval").collect()
           if r.fund_code == ev.fund_code and r.option_id == option_id and r.feasible]
if not options:
    raise ValueError(f"{option_id}는 {ev.fund_code}의 한도를 기한 안에 해소하는 리밸런싱안이어야 합니다.")
option = options[0]
if ev.status not in ("open", "approved"):
    raise ValueError(f"{event_id}의 상태 {ev.status!r}에서는 승인을 반영할 수 없습니다.")

# %% [markdown]
# ## 2. 체결 기록과 승인 상태 남기기
#
# 같은 이벤트의 체결 기록이 이미 있으면 다시 추가하지 않습니다. 승인자로는 Operations agent를 만든 사람(작업을 실행한 계정)이 기록됩니다.
#
# 예상 결과: `TRD-LIM-BDST01-20261113: 체결 기록 추가`, `LIM-BDST01-20261113: LimitRiskEvent에 approved 추가`

# %%
import pandas as pd
import requests
import sempy.fabric as fabric

EVENTHOUSE = "eh_am"
trade_id = f"TRD-{event_id}"
try:
    approver = notebookutils.runtime.context.get("userName") or "담당자"
except Exception:
    approver = "담당자"

if not (spark.catalog.tableExists("ops.trade_log")
        and any(r.trade_id == trade_id for r in spark.table("ops.trade_log").collect())):
    (spark.createDataFrame([(trade_id, event_id, option_id, ev.fund_code, option.sec_id, option.sell_qty, option.est_cost_krw,
                             ev.base_date, f"{approver} (Teams 승인)", datetime.now(timezone.utc).replace(tzinfo=None),
                             "Operations agent")],
                           "trade_id string, event_id string, option_id string, fund_code string, sec_id string, sell_qty long, "
                           "est_cost_krw long, trade_date date, approved_by string, approved_at timestamp, source string")
     .write.mode("append").saveAsTable("ops.trade_log"))
    print(f"{trade_id}: 체결 기록 추가")
else:
    print(f"{trade_id}: 체결 기록이 이미 있어 추가하지 않았습니다.")

workspace_id = fabric.get_workspace_id()
eventhouses = fabric.FabricRestClient().get(f"v1/workspaces/{workspace_id}/eventhouses").json()["value"]
matches = [e for e in eventhouses if e["displayName"] == EVENTHOUSE]
if len(matches) != 1:
    raise ValueError(f"현재 작업 영역에 {EVENTHOUSE} Eventhouse가 정확히 1개 있어야 합니다.")
kusto_uri = matches[0]["properties"]["queryServiceUri"]
headers = {"Authorization": "Bearer " + notebookutils.credentials.getToken("kusto")}


def kql_text(value):
    return "'" + str(value).replace("\\", "\\\\").replace("'", "\\'") + "'" if value is not None else "''"


def kql_real(value):
    return f"real({value})" if value is not None else "real(null)"


def kusto(endpoint, command):
    response = requests.post(f"{kusto_uri}/v1/rest/{endpoint}", headers=headers,
                             json={"db": EVENTHOUSE, "csl": command}, timeout=60)
    response.raise_for_status()
    result = response.json()
    if result.get("Exceptions"):
        raise RuntimeError(f"Kusto 요청 실패: {result['Exceptions']}")
    table = result["Tables"][0]
    return pd.DataFrame(table["Rows"], columns=[c["ColumnName"] for c in table["Columns"]])


def send(status, exposure_pct):
    kusto("mgmt", f""".set-or-append LimitRiskEvent <|
print event_id = {kql_text(ev.event_id)}, status_time = now(), event_status = {kql_text(status)},
      fund_code = {kql_text(ev.fund_code)}, fund_name = {kql_text(ev.fund_name)}, risk_reason = {kql_text(ev.risk_reason)},
      target_id = {kql_text(ev.target_id)}, target_name = {kql_text(ev.target_name)},
      exposure_pct = {kql_real(exposure_pct)}, limit_pct = {kql_real(ev.limit_pct)},
      cure_deadline = datetime({ev.cure_deadline}), recommended_option_id = {kql_text(ev.recommended_option_id)},
      recommended_option_name = {kql_text(ev.recommended_option_name)}, option_cost_krw = tolong({ev.option_cost_krw or 0}),
      expected_exposure_pct = {kql_real(ev.expected_weight_pct)}""")
    print(f"{event_id}: LimitRiskEvent에 {status} 추가")


def set_status(status):
    spark.sql(f"UPDATE ops.risk_event SET status = '{status}' WHERE event_id = '{ev.event_id}'")


if ev.status == "open":
    send("approved", ev.weight_pct)
    set_status("approved")

# %% [markdown]
# ## 3. 검증·Gold·한도 점검 다시 계산
#
# 같은 작업 영역의 `01_ingest_validate`를 이벤트의 기준일로 다시 실행합니다. 약 2–3분 걸립니다.
#
# 예상 결과: Notebook이 오류 없이 끝나고 `검증·Gold·한도 점검 다시 계산 완료`가 출력됩니다.

# %%
notebookutils.notebook.run("01_ingest_validate", 1800, {"base_date": str(ev.base_date), "wait_for_graph": False})
print("검증·Gold·한도 점검 다시 계산 완료")

# %% [markdown]
# ## 4. 결과 확인과 이벤트 종료
#
# 체결을 반영한 수량과 현금으로 이 펀드의 비중과 상태를 다시 읽습니다. 전량 매도한 종목은 `gold.holding`에서 빠집니다.
#
# 예상 결과: Contoso 단기채권 펀드의 실질 차주 Tailspin건설이 2.84%(한도 3.00%, 주의)가 되고, Alpine제삼차 PF-ABSTB의 남은 수량은 0입니다.
# 초과가 남지 않으므로 `LimitRiskEvent`에 `resolved`가 추가되고, `ops.risk_event`의 상태도 `resolved`로 바뀝니다.

# %%
after = {r.target_id: r for r in spark.table("ops.limit_check").collect() if r.fund_code == ev.fund_code}
target = after.get(ev.target_id)
if target:
    print(f"{ev.fund_name} {target.target_type} {target.target_name}: {target.weight_pct:.2f}% / 한도 {target.limit_pct:.2f}% → {target.status}")
sold = next(s for s in spark.table("gold.security").collect() if s.sec_id == option.sec_id)
left = next((h.quantity for h in spark.table("gold.holding").collect()
             if h.fund_code == ev.fund_code and h.sec_id == option.sec_id), 0)
print(f"{sold.sec_name}: 남은 수량 {left:,}" + ("(액면 1만 원 단위)" if sold.sec_class == "채무증권" else "주"))
remaining = [r for r in after.values() if r.status == "초과"]
if not remaining:
    send("resolved", round(target.weight_pct, 2) if target else None)
    set_status("resolved")
else:
    print(f"{ev.fund_code}는 아직 한도 초과입니다: " + ", ".join(f"{r.target_name} {r.weight_pct:.2f}%" for r in remaining))

display(kusto("query", f"LimitRiskEvent | where event_id == {kql_text(event_id)} "
                       "| project status_time, event_id, event_status, target_name, exposure_pct, limit_pct, recommended_option_id "
                       "| order by status_time asc"))
