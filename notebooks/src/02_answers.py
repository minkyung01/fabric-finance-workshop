# %% [markdown]
# # 02. 질문 6개의 정답 계산
#
# 04장에서 Data agent에게 물어볼 업무 질문 6개의 정답을 Gold 데이터로 직접 계산합니다.
# 에이전트의 답이 그럴듯해 보여도 이 Notebook의 값과 다르면 정답으로 보지 않습니다.
#
# | 번호 | 유형 | 질문 |
# |---|---|---|
# | Q1 | 코드 연결 | 표준코드 QZ5301000558 펀드는 ISIN QZ6700811017 종목을 얼마나 갖고 있어? 그 종목의 발행사와 실제로 상환을 책임지는 회사도 알려줘. |
# | Q2 | 규칙 | 기준일에 투자 한도를 넘었거나 한도의 90% 이상인 펀드와 대상을 비중과 함께 알려줘. |
# | Q3 | 관계(함정) | Contoso 단기채권 펀드가 가진 Alpine제이차 PF-ABCP도 Tailspin건설 한도에 들어가? |
# | Q4 | 용어 | Contoso 밸런스혼합 펀드는 Tailspin건설 주식도 갖고 있어. 주식까지 합치면 Tailspin건설 한도를 넘는 거 아니야? |
# | Q5 | 관계 | Tailspin건설이 실질 차주인 증권을 펀드별로 합산하면 각각 몇 %야? 한도를 넘은 펀드는 종목별로 나눠서 보여줘. |
# | Q6 | What-if | Contoso 단기채권 펀드의 한도 초과를 해소 기한 안에 해소하는 리밸런싱안 중 비용이 가장 낮은 안은 뭐야? 실행하면 비중이 어떻게 돼? |
#
# 이 Notebook은 데이터를 읽기만 하고, 테이블을 만들거나 바꾸지 않습니다. 02장에서 `01_ingest_validate`가 만든 `gold` 테이블을 Spark SQL로 읽어 계산합니다.
# 도구 모음의 Run all을 누릅니다. 약 1분 걸립니다. 실행이 끝나면 각 셀의 예상 결과와 비교합니다.
#
# 05장에서 리밸런싱안 승인을 반영한 뒤에 다시 실행하면 매도가 반영된 비중으로 계산하므로 결과가 달라집니다.

# %% [parameters]
base_date = "2026-11-13"

# %% [markdown]
# ## 0. 준비 — 한도 점검 대상과 상태
#
# Gold의 기준일이 `base_date`와 같은지 확인한 뒤, 펀드마다 한도 점검 대상의 비중과 상태를 계산해 임시 뷰 `exposure`로 둡니다(교육용 가정이며 실제 규정 해석을 대신하지 않습니다).
#
# 1. 종목: 보유 종목마다 비중을 동일종목 한도(`scope` = 종목, 10%)와 비교합니다. 발행사가 같아도 주식과 사채는 별개 종목입니다.
# 2. 실질 차주: 채무증권(사채, PF-ABCP, PF-ABSTB)의 평가액을 실질 차주별로 합칩니다. 종목에 신용보강 제공자(`guarantor_id`)가 있으면 그 회사가, 없으면 발행사(`issuer_id`)가 실질 차주입니다.
#    주식은 합치지 않습니다. 한도는 실질 차주의 기준일 신용등급에 따라 정해지며 `gold.issuer`의 `obligor_rule_id`, `obligor_limit_pct`에 있습니다.
# 3. 상태: 비중이 한도보다 크면 `초과`, 한도의 90%(`warn_ratio_pct`) 이상이면 `주의`, 그 밖에는 `정상`입니다.
#
# 예상 결과: `Gold 기준일 2026-11-13, 한도 점검 대상 35행(종목 21행, 실질 차주 14행)`이 출력됩니다.

# %%
from datetime import date, timedelta

base_date = str(base_date).strip()[:10]
BASE = date.fromisoformat(base_date)
gold_dates = sorted(str(r.base_date) for r in spark.sql("SELECT DISTINCT base_date FROM gold.fund").collect())
if gold_dates != [base_date]:
    raise ValueError(f"Gold 기준일 {gold_dates}이 base_date={base_date}와 다릅니다. 01_ingest_validate를 같은 기준일로 먼저 실행하세요.")

spark.sql("""
WITH pos AS (
    SELECT h.fund_code, f.fund_name, f.total_asset_krw, h.sec_id, s.sec_name, s.sec_class,
           COALESCE(s.guarantor_id, s.issuer_id) AS obligor_id, h.market_value_krw, h.weight_pct
    FROM gold.holding h
    JOIN gold.fund f ON f.fund_code = h.fund_code
    JOIN gold.security s ON s.sec_id = h.sec_id
), target AS (
    SELECT p.fund_code, p.fund_name, '종목' AS target_type, p.sec_id AS target_id, p.sec_name AS target_name,
           p.weight_pct, r.rule_id
    FROM pos p
    CROSS JOIN (SELECT rule_id FROM gold.limit_rule WHERE scope = '종목') r
    UNION ALL
    SELECT p.fund_code, p.fund_name, '실질 차주', p.obligor_id, i.issuer_name,
           SUM(p.market_value_krw) / MAX(p.total_asset_krw) * 100, i.obligor_rule_id
    FROM pos p
    JOIN gold.issuer i ON i.issuer_id = p.obligor_id
    WHERE p.sec_class = '채무증권'
    GROUP BY p.fund_code, p.fund_name, p.obligor_id, i.issuer_name, i.obligor_rule_id
)
SELECT t.*, r.limit_pct, r.warn_ratio_pct,
       CASE WHEN t.weight_pct > r.limit_pct THEN '초과'
            WHEN t.weight_pct >= r.limit_pct * r.warn_ratio_pct / 100 THEN '주의'
            ELSE '정상' END AS status
FROM target t
JOIN gold.limit_rule r ON r.rule_id = t.rule_id
""").createOrReplaceTempView("exposure")

answers = []
counts = {r.target_type: r.n for r in spark.sql("SELECT target_type, COUNT(*) AS n FROM exposure GROUP BY target_type").collect()}
print(f"Gold 기준일 {base_date}, 한도 점검 대상 {sum(counts.values())}행"
      f"(종목 {counts.get('종목', 0)}행, 실질 차주 {counts.get('실질 차주', 0)}행)")

# %% [markdown]
# ## Q1. 표준코드 펀드와 ISIN 종목, 그리고 실질 차주
#
# 사무관리 시스템은 펀드를 표준코드(`QZ5301000558`)로, 운용시스템은 운용 코드(`BDST01`)로 부릅니다. 종목은 Gold에서 종목 ID로 통일했고 ISIN도 열로 남겼습니다.
# PF-ABCP의 발행사는 SPC라서, 실제로 상환을 책임지는 회사는 종목의 신용보강 제공자(`guarantor_id`)를 따라가야 보입니다.
#
# 예상 결과: 1행. `QZ5301000558` = BDST01 Contoso 단기채권 펀드, `QZ6700811017` = Alpine제일차 PF-ABCP(`SEC-8011`), <b>76,300(액면 1만 원 단위)</b>, 평가액 760,434,794원(1.90%)입니다.
# 발행사는 SPC인 Alpine제일차이고, 상환을 책임지는 실질 차주는 <b>Tailspin건설</b>(채무인수 약정, Riverside 주상복합 개발사업)입니다.

# %%
q1 = spark.sql("""
SELECT f.std_fund_code, f.fund_code, f.fund_name, s.isin, s.sec_id, s.sec_name, i.issuer_name, i.issuer_type,
       g.issuer_name AS guarantor_name, s.support_type, s.project_name,
       h.quantity, h.market_value_krw, ROUND(h.weight_pct, 2) AS weight_pct
FROM gold.fund f
JOIN gold.holding h ON h.fund_code = f.fund_code
JOIN gold.security s ON s.sec_id = h.sec_id
JOIN gold.issuer i ON i.issuer_id = s.issuer_id
LEFT JOIN gold.issuer g ON g.issuer_id = s.guarantor_id
WHERE f.std_fund_code = 'QZ5301000558' AND s.isin = 'QZ6700811017'
""")
display(q1)
r = q1.first()
answers.append(("Q1", f"{r.std_fund_code} = {r.fund_code} {r.fund_name}, {r.isin} = {r.sec_name}({r.sec_id}) "
                      f"{r.quantity:,}(액면 1만 원 단위), 평가액 {r.market_value_krw:,.0f}원({r.weight_pct:.2f}%), "
                      f"발행사 {r.issuer_name}({r.issuer_type}) → 실질 차주 "
                      + (f"{r.guarantor_name}({r.support_type}, {r.project_name})" if r.guarantor_name else r.issuer_name)))

# %% [markdown]
# ## Q2. 투자 한도 초과·주의
#
# 0단계의 `exposure`에서 상태가 `정상`이 아닌 행을 고릅니다.
#
# 예상 결과: 3행으로 모두 실질 차주입니다. <b>BDST01 Tailspin건설 4.29%(한도 3%) 초과</b>, BDST01 Wingtip건설 4.65%(한도 5%) 주의, MXBL01 Tailspin건설 2.86%(한도 3%) 주의입니다.
# 종목 하나하나는 가장 큰 비중도 8.61%(BDCP01 Fabrikam전자 제31회 무보증사채)로 정상이라, 종목만 보면 위험이 보이지 않습니다.
# 초과는 2026-11-10(화)에 Tailspin건설 등급이 A-에서 BBB+로 내려가 한도가 5%에서 3%로 줄면서 시작되었습니다(`ops.limit_check`의 `breach_since`).

# %%
q2 = spark.sql("""
SELECT fund_code, fund_name, target_type, target_name, ROUND(weight_pct, 2) AS weight_pct, limit_pct, status
FROM exposure
WHERE status <> '정상'
ORDER BY CASE status WHEN '초과' THEN 0 ELSE 1 END, ROUND(weight_pct, 2) DESC, fund_code, target_name
""")
display(q2)
answers.append(("Q2", ", ".join(f"{r.fund_code} {r.target_type} {r.target_name} {r.weight_pct:.2f}%(한도 {r.limit_pct:g}%) {r.status}"
                                for r in q2.collect())))

# %% [markdown]
# ## Q3. 이름이 비슷한 SPC의 실질 차주
#
# Alpine제일차·제이차·제삼차는 이름이 비슷한 SPC지만 신용보강 제공자가 다릅니다. 이름이 아니라 종목의 신용보강 제공자를 따라가 실질 차주를 정합니다.
#
# 예상 결과: 1행. Alpine제이차 PF-ABCP 2.40%의 실질 차주는 <b>Wingtip건설</b>(채무인수 약정)이므로 Tailspin건설 한도에 들어가지 않습니다.
# 대신 Wingtip건설 합산 4.65%(한도 5%, 주의)에 들어갑니다.

# %%
q3 = spark.sql("""
SELECT h.fund_code, s.sec_name, ROUND(h.weight_pct, 2) AS weight_pct, i.issuer_name, s.support_type,
       e.target_name AS obligor_name, ROUND(e.weight_pct, 2) AS obligor_weight_pct, e.limit_pct, e.status
FROM gold.holding h
JOIN gold.fund f ON f.fund_code = h.fund_code
JOIN gold.security s ON s.sec_id = h.sec_id
JOIN gold.issuer i ON i.issuer_id = s.issuer_id
JOIN exposure e ON e.fund_code = h.fund_code AND e.target_type = '실질 차주'
                AND e.target_id = COALESCE(s.guarantor_id, s.issuer_id)
WHERE f.fund_name = 'Contoso 단기채권 펀드' AND s.sec_name = 'Alpine제이차 PF-ABCP'
""")
display(q3)
r = q3.first()
answers.append(("Q3", f"{r.sec_name} {r.weight_pct:.2f}%: 발행사 {r.issuer_name}, 실질 차주 {r.obligor_name}"
                      + (f"({r.support_type})" if r.support_type else "")
                      + (" → Tailspin건설 한도에 들어감" if r.obligor_name == "Tailspin건설"
                         else f" → Tailspin건설이 아니라 {r.obligor_name} 한도에 들어감")
                      + f"({r.obligor_name} 합산 {r.obligor_weight_pct:.2f}%, 한도 {r.limit_pct:g}%, {r.status})"))

# %% [markdown]
# ## Q4. 같은 회사의 주식과 실질 차주 합산
#
# 실질 차주 합산 한도는 갚아야 할 돈(채무증권)에 대한 신용 위험을 보는 기준이라 주식은 합치지 않습니다. 주식은 동일종목 한도로만 봅니다.
#
# 예상 결과: 2행. MXBL01의 Tailspin건설 보통주 1.38%(동일종목 한도 10%)는 정상이고, 실질 차주 Tailspin건설 합산은 2.86%(한도 3%)로 <b>주의</b>입니다.
# 주식을 더한 4.24%는 한도와 비교하는 값이 아니므로 초과가 아닙니다.

# %%
q4 = spark.sql("""
SELECT fund_code, target_type, target_name, ROUND(weight_pct, 2) AS weight_pct, limit_pct, status
FROM exposure
WHERE fund_name = 'Contoso 밸런스혼합 펀드' AND target_name LIKE 'Tailspin건설%'
ORDER BY target_type DESC
""")
display(q4)
rows = q4.collect()
obligor = next(r for r in rows if r.target_type == "실질 차주")
answers.append(("Q4", ", ".join(f"{r.target_type} {r.target_name} {r.weight_pct:.2f}%(한도 {r.limit_pct:g}%) {r.status}" for r in rows)
                + f" → 주식은 실질 차주 합산에 넣지 않으므로 {'초과' if obligor.status == '초과' else '초과 아님'}"
                + f"(주식을 더한 {sum(r.weight_pct for r in rows):.2f}%는 한도와 비교하는 값이 아님)"))

# %% [markdown]
# ## Q5. Tailspin건설이 실질 차주인 증권의 펀드별 합산
#
# 펀드 → 보유 종목 → 종목 → 발행사 또는 신용보강 제공자로 관계를 따라가 Tailspin건설이 상환을 책임지는 채무증권의 비중을 더합니다. 03장에서 Graph로 탐색한 경로와 같습니다.
#
# 예상 결과: 첫 표는 3행입니다. <b>BDST01 4.29% 초과</b>, MXBL01 2.86% 주의, BDCP01 2.17% 정상입니다.
# 두 번째 표는 BDST01의 종목별 3행으로, Alpine제일차 PF-ABCP 1.90%(채무인수 약정), Alpine제삼차 PF-ABSTB 1.45%(자금보충 약정), Tailspin건설 제7회 무보증사채 0.93%(직접 발행)입니다.
# Tailspin건설이 직접 발행한 사채는 0.93%뿐이지만, SPC가 발행한 PF 유동화증권 2종목이 더해져 한도를 넘었습니다.

# %%
q5 = spark.sql("""
SELECT fund_code, fund_name, target_name, ROUND(weight_pct, 2) AS weight_pct, limit_pct, status
FROM exposure
WHERE target_type = '실질 차주' AND target_name = 'Tailspin건설'
ORDER BY weight_pct DESC
""")
display(q5)
over = [r.fund_code for r in q5.collect() if r.status == "초과"]
q5_detail = spark.sql(f"""
SELECT h.fund_code, s.sec_name, COALESCE(s.support_type, '직접 발행') AS link, ROUND(h.weight_pct, 2) AS weight_pct
FROM gold.holding h
JOIN gold.security s ON s.sec_id = h.sec_id
JOIN gold.issuer i ON i.issuer_id = COALESCE(s.guarantor_id, s.issuer_id)
WHERE s.sec_class = '채무증권' AND i.issuer_name = 'Tailspin건설'
  AND h.fund_code IN ({", ".join(repr(f) for f in over) or "''"})
ORDER BY h.fund_code, h.weight_pct DESC
""")
display(q5_detail)
detail = q5_detail.collect()
answers.append(("Q5", ", ".join(f"{r.fund_code} {r.weight_pct:.2f}%" + (f" {r.status}" if r.status != "정상" else "") for r in q5.collect())
                + (" / " + ", ".join(f"{r.fund_code} {r.sec_name} {r.weight_pct:.2f}%({r.link})" for r in detail) if detail else "")))

# %% [markdown]
# ## Q6. 한도를 기한 안에 해소하는 가장 싼 리밸런싱안
#
# BDST01(Contoso 단기채권 펀드)의 리밸런싱안 5개를 하나씩 적용해 봅니다. 매도 수량은 기준일 종가로 팔고, 펀드 자산총액에서는 예상 비용만큼 줄어든다고 봅니다.
#
# 1. 해소 기한: 초과가 시작된 날에 해소 기간(`cure_days`, 10일)을 더한 날입니다. Tailspin건설은 등급이 내려간 2026-11-10부터 초과이므로 2026-11-20입니다.
#    초과가 시작된 날은 `01_ingest_validate`가 일별 종가와 그날의 등급으로 계산해 `ops.limit_check`에 적어 두었습니다.
# 2. 한도 해소: 매도 후 이 펀드의 모든 종목·실질 차주 비중이 한도 이하인가
# 3. 기한 충족: 기준일 + 소요일(`days_to_complete`)이 해소 기한 이전인가
#
# 예상 결과: 5행 중 두 조건을 모두 만족하는 안은 2개(S4·S5)이고, 그중 가장 싼 안은 <b>OPT-S4 Alpine제삼차 PF-ABSTB 전량 매도(주관 증권사 중개), 비용 3,480,000원</b>입니다.
# 2026-11-18에 끝나고, 매도 후 Tailspin건설 합산이 4.29%에서 2.84%(주의)가 됩니다.
# 더 싼 S1(0원)은 만기 상환일 2026-11-27이 기한을 넘기고, S2(961,000원)는 Wingtip건설이 보강한 Alpine제이차를 팔아 Tailspin건설 비중이 그대로이며,
# S3(1,869,000원)은 Tailspin건설 사채만 팔아 3.35%로 여전히 초과입니다. 05장에서 Operations agent가 추천하는 리밸런싱안도 같은 기준으로 계산합니다.

# %%
FUND = "BDST01"
pos = spark.sql(f"""
SELECT h.sec_id, s.sec_class, COALESCE(s.guarantor_id, s.issuer_id) AS obligor_id,
       h.close_price, h.market_value_krw, f.total_asset_krw
FROM gold.holding h
JOIN gold.security s ON s.sec_id = h.sec_id
JOIN gold.fund f ON f.fund_code = h.fund_code
WHERE h.fund_code = '{FUND}'
""").collect()
limits = {r.target_id: (r.target_name, r.limit_pct) for r in spark.sql(f"SELECT * FROM exposure WHERE fund_code = '{FUND}'").collect()}


def weights_after(sell_sec_id=None, sell_qty=0, cost=0):
    """매도 후 대상(종목·실질 차주)별 비중과 한도를 넘는 대상 목록"""
    total = pos[0].total_asset_krw - cost
    mv = {}
    for p in pos:
        value = p.market_value_krw - (sell_qty * p.close_price if p.sec_id == sell_sec_id else 0)
        mv[p.sec_id] = mv.get(p.sec_id, 0) + value
        if p.sec_class == "채무증권":
            mv[p.obligor_id] = mv.get(p.obligor_id, 0) + value
    weights = {t: v / total * 100 for t, v in mv.items()}
    return weights, [t for t, w in weights.items() if w > limits[t][1]]


weights, breached = weights_after()
if not breached:
    print(f"{FUND}: 기준일에 한도를 넘은 대상이 없어 리밸런싱이 필요 없습니다.")
    answers.append(("Q6", f"{FUND}: 한도 초과가 없어 리밸런싱이 필요 없음"))
else:
    deadlines = [r.cure_deadline for r in spark.sql(
        f"SELECT cure_deadline FROM ops.limit_check WHERE fund_code = '{FUND}' AND status = '초과'").collect()]
    if not deadlines:
        raise ValueError("ops.limit_check에 초과 기록이 없습니다. 01_ingest_validate를 같은 기준일로 다시 실행하세요.")
    deadline = min(deadlines)
    target = max(breached, key=lambda t: weights[t] / limits[t][1])
    print(f"{FUND} 기준일 초과 대상: {', '.join(f'{limits[t][0]} {weights[t]:.2f}%' for t in breached)} → 해소 기한 {deadline}")

    rows = []
    for o in spark.sql(f"SELECT * FROM gold.rebalance_option WHERE fund_code = '{FUND}' ORDER BY est_cost_krw").collect():
        after, over = weights_after(o.sec_id, o.sell_qty, o.est_cost_krw)
        done = BASE + timedelta(days=o.days_to_complete)
        rows.append((o.option_id, o.option_name, o.sell_qty, o.est_cost_krw, done, done <= deadline,
                     round(after[target], 2), not over, not over and done <= deadline))
    q6 = spark.createDataFrame(rows, "option_id string, option_name string, sell_qty long, est_cost_krw long, done_date date, "
                                     "meets_deadline boolean, after_target_weight_pct double, cures_limits boolean, feasible boolean")
    display(q6)
    best = min((r for r in q6.collect() if r.feasible), key=lambda r: (r.est_cost_krw, r.option_id), default=None)
    if best is None:
        answers.append(("Q6", f"{FUND}: 해소 기한 {deadline} 안에 모든 한도를 해소하는 리밸런싱안이 없음"))
    else:
        cheaper = [r for r in q6.collect() if r.est_cost_krw < best.est_cost_krw]
        answers.append(("Q6", f"{best.option_id} {best.option_name}, 비용 {best.est_cost_krw:,}원, {best.done_date} 완료(해소 기한 {deadline}) → "
                              f"{limits[target][0]} {weights[target]:.2f}%에서 {best.after_target_weight_pct:.2f}%"
                              + "".join(f" / 더 싼 {r.option_id}({r.est_cost_krw:,}원)은 "
                                        + ("기한을 넘김" if not r.meets_deadline else "한도를 해소하지 못함") for r in cheaper)))

# %% [markdown]
# ## 정답 요약
#
# 04장에서 Data agent의 답을 이 표와 비교합니다. 표현은 달라도 되지만 대상·수치·결론이 같아야 정답으로 봅니다.

# %%
for q, a in answers:
    print(f"{q}  {a}")
