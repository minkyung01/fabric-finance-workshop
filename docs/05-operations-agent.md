# 05. Operations agent

[목차](../README.md) \| 이전: [04. Data agent와 M365 Copilot](04-data-agent-m365.md) \| 다음: [06. Fabric app 대시보드와 코드 관리 (시연·이론)](06-code-management.md)

04장까지는 담당자가 먼저 묻고 에이전트가 답했습니다. 운영에서는 사람이 조회하기 전에 한도 위험을 감지해 담당자에게 알리고, 할 일을 제안해야 합니다. 이번 초과처럼 매매 없이 신용등급 하향만으로 생긴 위험은 주간 점검을 기다리면 늦게 발견됩니다. 이 장에서는 Operations agent가 BDST01(Contoso 단기채권 펀드)의 실질 차주 한도 초과와 추천 리밸런싱안을 Teams로 제안하게 만들고(1–6단계), 담당자로서 승인한 뒤 그 결과가 데이터 전체에 어떻게 반영되는지 따라가 확인합니다(7–9단계). 에이전트의 권한·비용과 원격 MCP 서버는 이론으로 다룹니다.

Eventhouse와 테이블 만들기 → 승인 반영 Notebook 확인 → Operations agent 만들기 → Playbook 만들기 → 시작과 위험 이벤트 전송 → Teams 제안 검토 → 승인 → 반영 확인 → 감시 멈추기 → 이론 순서로 진행합니다. 실습 약 30분, 이론 약 5분입니다.

이 장의 미션: “Teams에서 접수됐다”가 아니라 승인한 이벤트·리밸런싱안 → 실행 상태 → 체결 기록 → 비중 재계산(Alpine제삼차 PF-ABSTB 남은 수량 0, 실질 차주 Tailspin건설 4.29% → 2.84%) → 이벤트 종료를 같은 ID로 확인합니다. AI는 이미 계산된 추천안을 전달하고, 사람이 근거와 매개 변수를 검토한 뒤 승인합니다.

| 항목 | 역할 |
|---|---|
| Eventhouse `eh_am` | 위험 이벤트의 상태가 바뀔 때마다 `LimitRiskEvent` 테이블에 한 행씩 쌓습니다(`open` → `approved` → `resolved`). Eventhouse와 테이블 모두 참가자가 1단계에서 만듭니다. |
| Notebook `03_risk_event` | 한도를 넘은 펀드의 리밸런싱안을 평가해 해소 기한 안에 모든 한도를 해소하는 안 중 가장 싼 추천안을 정하고, 위험 이벤트를 `open`으로 Eventhouse에 보냅니다. |
| Operations agent `oa_am` | `LimitRiskEvent`를 약 5분마다 조회해 `event_status`가 `open`이 된 이벤트를 찾고, Teams로 알리며 리밸런싱안 승인을 제안합니다. |
| Notebook `nb_apply_decision` | 담당자가 Teams에서 승인하면 실행됩니다. 체결 기록을 남기고 `01_ingest_validate`로 보유 수량과 투자 한도 점검을 다시 계산합니다. |

Operations agent가 감시하는 것은 Lakehouse가 아니라 Eventhouse의 `LimitRiskEvent`입니다. 에이전트의 데이터 원본은 Eventhouse 테이블이나 Ontology 하나만 연결할 수 있어서, Lakehouse에서 계산한 위험을 Notebook이 명시적으로 Eventhouse에 보냅니다. 자동 수집 파이프라인을 만드는 단계는 아닙니다.

승인 뒤에는 아래 순서로 반영됩니다.

| 순서 | 일어나는 일 | 확인할 곳 |
|---|---|---|
| 1 | 담당자가 Teams에서 Proceed → Confirm | Teams |
| 2 | `ops.trade_log`에 체결 기록 1행, Eventhouse에 `approved` | Lakehouse, Eventhouse |
| 3 | `01_ingest_validate`가 체결 기록을 읽어 보유 수량·현금을 바꾸고 Gold와 `ops.limit_check`를 다시 계산 | Lakehouse |
| 4 | 한도 초과가 해소되면 Eventhouse와 `ops.risk_event`에 `resolved` | Eventhouse, Lakehouse |
| 5 | Monitor·KQL·SQL analytics endpoint에서 결과 확인, 에이전트 Stop | Fabric |

## 시작 전 확인

- 02장을 마쳐 `lh_am`에 `gold` 테이블과 `ops.limit_check`가 있고, BDST01의 실질 차주 Tailspin건설 초과 1행이 보입니다. 04장의 Q6 정답(OPT-S4)도 확인했습니다.
- 작업 영역 Contributor 이상 권한, Teams 계정과 Fabric Operations Agent 앱 사용 권한이 필요합니다. Operations agent는 평가판(Trial) 용량과 East US 지역에서는 쓸 수 없고, 관리자가 Operations agent·Copilot·Azure OpenAI 테넌트 설정을 켜야 합니다([공식 요구 사항](https://learn.microsoft.com/en-us/fabric/real-time-intelligence/operations-agent#prerequisites)).
- Teams(데스크톱 또는 웹)에 Fabric과 같은 실습 계정으로 로그인해 둡니다.

## 1. Eventhouse와 LimitRiskEvent 테이블 만들기

이 테이블은 상태 이력입니다. 같은 `event_id`의 상태가 바뀔 때 새 행을 추가하고, 시간 열 `status_time`으로 순서를 구분합니다. Operations agent는 데이터의 시간 값으로 새로 들어온 행을 찾으므로 시간 열이 꼭 있어야 합니다.

1.  작업 영역에서 + New item → Eventhouse를 고르고 Name에 `eh_am`을 입력해 Create를 누릅니다. 1–2분 뒤 Eventhouse가 열리고 같은 이름의 KQL Database `eh_am`과 KQL Queryset `eh_am_queryset`이 함께 만들어집니다. 이름은 바꾸지 않습니다. `03_risk_event`와 `nb_apply_decision`이 `eh_am`을 이름으로 찾기 때문입니다.
2.  작업 영역에서 `eh_am_queryset`을 엽니다. 목록에 없으면 + New item → KQL Queryset을 고르고 Name에 `eh_am_queryset`을 입력해 Create를 누른 뒤, 데이터 원본을 고르는 창의 OneLake catalog에서 Location이 본인 작업 영역인 KQL Database `eh_am`을 골라 Connect를 누릅니다.
3.  편집 창의 내용을 지우고 아래 명령 전체를 붙여 넣은 뒤 Run을 누릅니다.

    ``` text
    .create-merge table LimitRiskEvent (
        event_id: string,
        status_time: datetime,
        event_status: string,
        fund_code: string,
        fund_name: string,
        risk_reason: string,
        target_id: string,
        target_name: string,
        exposure_pct: real,
        limit_pct: real,
        cure_deadline: datetime,
        recommended_option_id: string,
        recommended_option_name: string,
        option_cost_krw: long,
        expected_exposure_pct: real)
    ```

    | 열 | 뜻 |
    |---|---|
    | `event_id`, `status_time`, `event_status` | 위험 이벤트 ID(`LIM-<펀드 코드>-<기준일>`), 상태가 바뀐 시각, 상태(`open` 대응 전, `approved` 담당자 승인, `resolved` 한도 초과 해소) |
    | `fund_code`, `fund_name`, `risk_reason` | 한도를 넘은 펀드와 사유(대상별 비중과 한도, 실질 차주이면 신용등급, 초과 시작일, 해소 기한) |
    | `target_id`, `target_name` | 한도를 넘은 대상(종목 또는 실질 차주). 이번에는 실질 차주 Tailspin건설(`ISS-301`)입니다. 실질 차주는 채무증권의 상환을 실제로 책임지는 회사로, 신용보강 제공자가 있으면 그 회사, 없으면 발행사입니다. |
    | `exposure_pct`, `limit_pct`, `cure_deadline` | 대상의 비중(%), 대상의 한도(%), 해소 기한. 실질 차주 한도는 신용등급에 따라 다릅니다. |
    | `recommended_option_id`, `recommended_option_name`, `option_cost_krw` | 추천 리밸런싱안과 예상 비용(원) |
    | `expected_exposure_pct` | 추천안대로 매도했을 때 대상의 비중(%) |

예상 결과: Done이 표시되고 왼쪽 Tables 아래에 `LimitRiskEvent`가 생깁니다. 결과 창의 TableName이 `LimitRiskEvent`인 1행은 생성된 테이블의 스키마 정보이며, 위험 이벤트가 들어왔다는 뜻은 아닙니다. 실제 이벤트는 5단계에서 보냅니다.

## 2. 승인 반영 Notebook 확인

승인할 때(7단계) 실행될 `nb_apply_decision`을 먼저 확인합니다. Operations agent가 넘기는 `event_id`, `option_id`로 위험 이벤트와 추천안을 확인한 뒤 체결 기록 → Eventhouse `approved` → `01_ingest_validate` 재실행 → `resolved`를 차례로 처리합니다. 지금은 열어서 확인만 하고 실행하지 않습니다.

1.  작업 영역에서 `nb_apply_decision`을 엽니다.
2.  [02장 1단계](02-notebook-operations.md#1-notebook을-lakehouse에-연결하고-직접-실행)와 같은 방법으로 본인 `lh_am`을 기본 Lakehouse로 연결합니다.
3.  매개 변수 셀이 parameters 셀이고 `event_id`, `option_id` 두 변수가 있는지 확인합니다.
4.  아래로 내려 제목 4개와 하는 일을 확인합니다.

    | 제목 | 하는 일 |
    |---|---|
    | `1. 위험 이벤트와 리밸런싱안 확인` | `ops.risk_event`에 이벤트가 정확히 1행 있는지, `option_id`가 이벤트의 추천안과 같은지, `ops.option_eval`에서 그 안이 `feasible`인지, 상태가 `open` 또는 `approved`인지 확인합니다. |
    | `2. 체결 기록과 승인 상태 남기기` | `ops.trade_log`에 체결 기록 1행을 추가하고(이미 있으면 추가하지 않음), 이벤트가 `open`이면 Eventhouse에 `approved`를 보냅니다. |
    | `3. 검증·Gold·한도 점검 다시 계산` | 같은 작업 영역의 `01_ingest_validate`를 이벤트의 기준일(`base_date`)과 `wait_for_graph` = `False`로 다시 실행합니다. Graph 새로 고침은 요청만 하고 기다리지 않습니다. |
    | `4. 결과 확인과 이벤트 종료` | 대상의 비중과 판 종목의 남은 수량을 다시 읽고, 펀드에 초과가 남지 않으면 Eventhouse와 `ops.risk_event`에 `resolved`를 기록합니다. |

공용 PostgreSQL 원천은 읽기 전용입니다. 그래서 이 Notebook은 리밸런싱안의 매도 수량이 기준일 종가로 모두 체결된 것으로 보고 Lakehouse 안에서만 다시 계산합니다. 실제 주문은 내지 않습니다.

예상 결과: 기본 Lakehouse가 `lh_am`이고, parameters 셀에 `event_id = "LIM-BDST01-20261113"`, `option_id = "OPT-S4"`가 있습니다. 화면의 값은 초기값이며, 승인 시 에이전트가 실제 이벤트의 값을 넘깁니다. 지금은 Run all이나 셀 실행 버튼을 누르지 않습니다. 이 Notebook은 같은 작업 영역의 `01_ingest_validate`를 이름으로 찾아 실행하므로 두 Notebook의 이름을 바꾸지 않습니다.

## 3. Operations agent 만들기

1.  작업 영역에서 + New item → Operations agent(한국어 UI: 운영 에이전트)를 고릅니다. 목록에 없으면 검색 창에 `Operations agent`를 입력합니다. Name에 `oa_am`을 입력하고 Location이 본인 작업 영역인지 확인한 뒤 Create를 누릅니다. Welcome 창은 X로 닫습니다.

2.  Agent instructions에 아래 영문 지침을 붙여 넣습니다. 현재 Operations agent의 지침·업무 목표는 영어만 지원하므로 감시 조건은 영어로 정의하고 알림 본문은 한국어로 요청합니다([언어 제약](https://learn.microsoft.com/en-us/fabric/real-time-intelligence/operations-agent-limitations)). 감시할 열을 `LimitRiskEvent.event_status`처럼 테이블 이름과 함께 적습니다.

    ``` text
    Monitor investment limit breach events for Contoso Asset Management.

    Source: LimitRiskEvent table in the eh_am KQL database.
    - Business object ID: LimitRiskEvent.event_id
    - Status timestamp: LimitRiskEvent.status_time
    - Status: LimitRiskEvent.event_status ("open", "approved", "resolved")
    - Recommended option ID: LimitRiskEvent.recommended_option_id
    - Evidence fields: LimitRiskEvent.fund_code, LimitRiskEvent.fund_name, LimitRiskEvent.risk_reason,
      LimitRiskEvent.target_id, LimitRiskEvent.target_name, LimitRiskEvent.exposure_pct, LimitRiskEvent.limit_pct,
      LimitRiskEvent.cure_deadline, LimitRiskEvent.recommended_option_name, LimitRiskEvent.option_cost_krw,
      LimitRiskEvent.expected_exposure_pct

    Evaluate the latest status per event_id by status_time.
    When an event's status becomes "open", send a Teams notification and recommend ApplyRebalanceOption.
    Use a transition condition, not a repeatedly satisfied state condition.
    Do not send another notification while the same event remains open, or when it becomes approved or resolved.
    Ignore events whose latest status is "approved" or "resolved".
    Map ApplyRebalanceOption.event_id to LimitRiskEvent.event_id and ApplyRebalanceOption.option_id to LimitRiskEvent.recommended_option_id.
    Use the rebalancing option already calculated by the Notebook; do not invent or replace it.

    LimitRiskEvent.target_name is the breached target: a security or an effective obligor.
    The effective obligor is the company that actually bears repayment of a debt security:
    the credit support provider when the security has a credit support agreement
    (such as debt assumption or funding support), otherwise the issuer.
    The obligor limit depends on the obligor's current long-term credit rating, which the risk reason includes.

    Include the fund, the breached target, the risk reason with the credit rating, current exposure against its limit,
    cure deadline, recommended option and cost, and expected exposure after applying the option.
    Exposure is a percentage of the fund's total assets. Costs are in KRW.
    Write the notification body in Korean. Built-in labels and buttons may remain in English.
    Execute the action only after the recipient reviews the evidence and approves it in Teams.
    Never execute the action without that approval.
    The action records a simulated trade in workshop data and recalculates it; it does not place real orders.
    ```

    지침에는 회사 이름 대신 열 이름을 씁니다. 이번 이벤트의 대상(`target_name`)은 실질 차주 Tailspin건설이고, 사유(`risk_reason`)에 하향된 신용등급 BBB+가 들어 있습니다. 에이전트는 상태가 `open`이 될 때만 알리고, 액션은 담당자가 Teams에서 승인한 뒤에만 실행됩니다.

3.  Knowledge에서 Add data 옆 아래 화살표 → Add from OneLake catalog를 고릅니다. 오른쪽 위 Filter by keyword에 `eh_am`을 입력하고, Location이 본인 작업 영역인 KQL Database `eh_am`을 고른 뒤 Add를 누릅니다.

    예상 결과: Knowledge에 `eh_am`이 KQL Database 형식으로 보입니다. 데이터 원본은 하나만 연결할 수 있습니다.

4.  Actions의 Add action을 누르고 Select action type에서 Fabric item을 고릅니다. Browse를 누르고 Filter by keyword에 `nb_apply_decision`을 입력해 Location이 본인 작업 영역인 항목을 고른 뒤 Add를 누릅니다.

5.  아래와 같이 입력하고 Next를 누릅니다. Action name은 영어로, Action description과 매개 변수 Description은 한국어로 입력합니다. Parameters의 `event_id`, `option_id`는 Notebook의 parameters 셀에서 자동으로 채워지므로 이름은 바꾸지 않고 Description만 입력합니다.

    | 입력란 | 값 |
    |---|---|
    | Action name | `ApplyRebalanceOption` |
    | Action description | `담당자가 Teams에서 승인한 뒤 추천 리밸런싱안을 체결 기록(ops.trade_log)에 남기고 01_ingest_validate를 다시 실행해 실습 데이터의 보유 수량과 투자 한도 점검을 다시 계산합니다. LimitRiskEvent에 approved(승인) 상태를 추가하고, 재계산 후 한도 초과가 해소되면 resolved(해소) 상태를 추가합니다. 실제 주문은 내지 않습니다.` |
    | `event_id`의 Description | `담당자가 승인한 위험 이벤트 ID입니다. LimitRiskEvent.event_id 값을 전달합니다.` |
    | `option_id`의 Description | `담당자가 승인한 추천 리밸런싱안 ID입니다. LimitRiskEvent.recommended_option_id 값을 전달합니다.` |

6.  Review and create에서 Action type이 `Notebook`, Item name이 `nb_apply_decision`, Workspace가 본인 작업 영역이고 Parameters가 2개인지 확인한 뒤 Create를 누릅니다.

    예상 결과: Actions에 `ApplyRebalanceOption`이 Action connected 상태로 보입니다.

7.  도구 모음 왼쪽의 저장 아이콘을 누릅니다.

## 4. Playbook 만들기

Playbook은 Operations agent가 지침과 데이터를 읽고 만드는 감시 규칙입니다. 규칙마다 KQL 쿼리가 있고, 에이전트는 시작한 동안 이 쿼리를 약 5분마다 실행해 조건을 평가합니다.

1.  Agent setup의 Generate playbook을 누릅니다(2–3분).

    예상 결과: 오른쪽 Agent playbook의 Business term glossary에 `LimitRiskEvent`를 읽는 Class가 하나 있고, 이벤트 ID·시간·상태·추천안 ID 속성이 `LimitRiskEvent`의 열(`event_id`, `status_time`, `event_status`, `recommended_option_id` 등)과 연결되어 있습니다. Class와 속성 이름은 생성할 때마다 다를 수 있습니다.

2.  Agent playbook을 아래로 내려 Rules의 규칙을 펼칩니다.

    확인할 기준: KQL 쿼리의 조회 시간은 `status_time`, 객체 ID는 `event_id`여야 하며, 같은 이벤트의 최신 상태를 평가해야 합니다(예: `summarize arg_max(status_time, *) by event_id`). 조건은 `event_status`가 `open`으로 바뀔 때입니다(`Becomes`, 화면에 따라 `Changes To`). 숫자 플래그를 0/1로 계산하고 Crosses above 0.5를 쓰는 동등한 전환 조건도 됩니다. `Is`·`Is above`처럼 값이 조건을 만족하는 동안 매번 충족되는 상태 조건은 같은 이벤트로 알림을 반복할 수 있습니다. 규칙 설명에 Teams 알림과 `ApplyRebalanceOption` 제안이 있는지도 봅니다.

3.  저장 아이콘을 누릅니다.

예상 결과: 오른쪽 위에 Configuration saved successfully가 보이고 도구 모음의 Start를 누를 수 있습니다. Playbook을 만들기 전과 저장하기 전에는 Start가 비활성입니다.

## 5. 에이전트를 시작하고 위험 이벤트 보내기

1.  도구 모음의 Start를 누릅니다. Start가 비활성이 되고 Stop을 누를 수 있게 되면 감시가 시작된 것입니다. 다음 Notebook은 Start 뒤에 실행합니다.

2.  작업 영역에서 `03_risk_event`를 열고, [02장 1단계](02-notebook-operations.md#1-notebook을-lakehouse에-연결하고-직접-실행)와 같은 방법으로 본인 `lh_am`을 기본 Lakehouse로 연결한 뒤 도구 모음의 Run all을 누릅니다. 세션 시작을 포함해 약 2–3분 걸립니다. 승인하기 전까지 이 Notebook은 한 번만 실행합니다. 실행할 때마다 Eventhouse에 같은 이벤트의 `open` 행이 하나씩 더 쌓이기 때문입니다.

    1.  리밸런싱안 평가

        한도를 넘은 BDST01의 리밸런싱안 5개를 하나씩 적용합니다. 각 안은 매도 수량을 기준일 종가로 팔고, 자산총액이 예상 비용만큼 줄어든다고 봅니다. 채무증권을 팔면 그 종목의 비중과 그 종목의 실질 차주 비중이 함께 줄어듭니다. 매도 후 이 펀드의 모든 종목·실질 차주 비중이 한도 이하가 되고(`cures_limits`), 기준일에 시작해 해소 기한 2026-11-20 안에 끝나는(`meets_deadline`) 안이 `feasible`입니다. 순위는 `feasible`인 안에만 비용 순으로 매깁니다.

        예상 결과: `ops.option_eval` 5행과 표.

        | 리밸런싱안 | 비용(원) | 완료일 | 매도 후 Tailspin건설(%) | cures_limits | meets_deadline | feasible | 순위 |
        |---|---|---|---|---|---|---|---|
        | OPT-S1 Alpine제일차 PF-ABCP 만기 상환 대기 | 0 | 2026-11-27 | 2.38 | true | false | false |  |
        | OPT-S2 Alpine제이차 PF-ABCP 전량 매도 | 961,000 | 2026-11-16 | 4.29 | false | true | false |  |
        | OPT-S3 Tailspin건설 제7회 무보증사채 전량 매도 | 1,869,000 | 2026-11-17 | 3.35 | false | true | false |  |
        | OPT-S4 Alpine제삼차 PF-ABSTB 전량 매도(주관 증권사 중개) | 3,480,000 | 2026-11-18 | 2.84 | true | true | true | 1 |
        | OPT-S5 Alpine제일차 PF-ABCP 전량 긴급 매도 | 7,604,000 | 2026-11-16 | 2.39 | true | true | true | 2 |

        비용이 더 적은 세 안은 `feasible`이 아닙니다.

        - OPT-S1은 Alpine제일차 PF-ABCP의 만기 상환을 기다려 비용이 0원이고 한도도 해소하지만, 2026-11-27에 끝나 해소 기한을 넘깁니다.
        - OPT-S2는 이름이 비슷한 Alpine제이차 PF-ABCP를 팝니다. 이 종목의 실질 차주는 Wingtip건설이라 Tailspin건설 합산은 4.29% 그대로입니다.
        - OPT-S3은 Tailspin건설이 직접 발행한 사채(0.93%)만 팝니다. 두 PF 유동화증권이 남아 3.35%로 여전히 한도 3%를 넘습니다.

        OPT-S4와 OPT-S5는 두 조건을 모두 만족하고, 그중 OPT-S4가 3,480,000원으로 더 싸서 순위 1입니다.

    2.  위험 이벤트와 추천 리밸런싱안

        한도를 넘은 펀드마다 이벤트 1건을 만들고, 순위 1 리밸런싱안을 추천합니다.

        예상 결과: 1행. `LIM-BDST01-20261113`, Contoso 단기채권 펀드, `Tailspin건설 실질 차주 합산 4.29%(한도 3.00%, 등급 BBB+) 초과 — 2026-11-10부터, 해소 기한 2026-11-20`, 대상 Tailspin건설, 추천 `OPT-S4`, 비용 `3480000`원, 매도 후 `2.84`%, 상태 `open`

        초과는 Tailspin건설의 신용등급이 A-에서 BBB+로 내려가 실질 차주 한도가 5%에서 3%로 줄어든 2026-11-10에 시작됐습니다. 해소 기한은 그로부터 10일 뒤인 2026-11-20입니다.

    3.  Eventhouse로 보내기

        예상 결과: `LIM-BDST01-20261113: LimitRiskEvent에 open 추가` 한 줄과, Eventhouse에서 다시 읽은 1행 표.

        이 셀은 실행할 때마다 `open` 상태인 이벤트를 다시 보냅니다. 승인 전에 Notebook을 다시 실행하면 같은 이벤트의 `open` 행이 늘고, 에이전트가 같은 제안을 다시 보낼 수 있습니다. 이 셀이 `LimitRiskEvent 테이블이 없습니다. 05장 1단계에서 테이블을 먼저 만드세요.` 오류로 멈추면 아직 아무것도 보내지 않은 것입니다. 1단계에서 테이블을 만든 뒤 Run all을 다시 누릅니다.

3.  `eh_am_queryset`에서 아래 쿼리로 Eventhouse 쪽도 확인합니다.

    ``` text
    LimitRiskEvent
    | project status_time, event_id, event_status, fund_code, target_name, exposure_pct, limit_pct, recommended_option_id, option_cost_krw
    | order by status_time asc
    ```

예상 결과: 1행. `LIM-BDST01-20261113`, `open`, `BDST01`, `Tailspin건설`, `4.29`, `3`, `OPT-S4`, `3480000`

## 6. Teams 제안 확인

에이전트는 약 5분마다 조회하며, 메시지 생성·전송 시간이 더해져 보통 5–10분 뒤에 제안이 옵니다. 기다리는 동안 강사는 10단계 이론을 먼저 설명합니다.

1.  Teams에서 Fabric Operations Agent 채팅을 엽니다. 채팅 목록에 없으면 Teams 왼쪽 Apps에서 `Fabric Operations Agent`를 검색해 추가합니다. 이전 실습이나 다른 에이전트의 메시지가 있으면 맨 아래의 `oa_am` 메시지를 봅니다.

    예상 결과: `oa_am`이 보낸 카드의 제목이 4단계 규칙의 이름이고, 본문에 위험 이벤트 `LIM-BDST01-20261113`이 `open`이 되었다는 내용과 근거(BDST01의 실질 차주 Tailspin건설 4.29%, 한도 3%, 신용등급 BBB+, 해소 기한 2026-11-20), 추천 리밸런싱안 `OPT-S4`(비용 3,480,000원, 매도 후 2.84%)가 있습니다. Recommended action에 `ApplyRebalanceOption`과 한국어로 입력한 설명이 있고, 아래에 Proceed, Investigate further (preview), Dismiss, Ask a question 버튼이 있습니다. 메시지 문장은 AI가 만들므로 다를 수 있고, 펀드 이름이나 비용이 빠질 수도 있습니다.

2.  카드의 Show details를 눌러 근거를 확인합니다.

    예상 결과: 이벤트 ID 속성은 `LIM-BDST01-20261113`, 상태 속성은 `open`, 추천안 속성은 `OPT-S4`입니다. Rule Condition에 이벤트별 최신 상태가 `open`으로 바뀔 때 알리고 승인 가능한 `ApplyRebalanceOption`을 제안하는 규칙이, Data Source에 `eh_am`이 보입니다. 속성 이름은 4단계 Playbook의 이름을 따릅니다.

3.  바로 Proceed를 누르지 않고 근거를 먼저 검토합니다.

    이미 실행한 `03_risk_event`를 열고 첫 번째 결과인 `ops.option_eval` 표를 봅니다. Notebook은 다시 실행하지 않습니다. 다시 실행하면 같은 이벤트의 `open` 행이 하나 더 쌓입니다. Teams 카드의 추천안 `OPT-S4`를 아래 값과 대조합니다.

    | 확인할 것 | OPT-S4에서 볼 값 |
    |---|---|
    | 매도 후 모든 한도를 지키는가? | `cures_limits` = `true`, `after_target_weight_pct` = `2.84`(실질 차주 Tailspin건설, 한도 3%) |
    | 해소 기한 안에 끝나는가? | `done_date` = `2026-11-18`, `cure_deadline` = `2026-11-20` |
    | 두 조건을 모두 충족하는가? | `feasible` = `true` |
    | 충족하는 안 중 가장 싼가? | `cost_rank` = `1`, `est_cost_krw` = `3480000`(348만 원) |

    더 싼 OPT-S1·OPT-S2·OPT-S3은 `feasible`이 `false`입니다. 04장 Q6의 정답(OPT-S4, 비용 3,480,000원, Tailspin건설 4.29% → 2.84%)과도 일치하는지 확인합니다.

    Show details의 이벤트 ID가 `LIM-BDST01-20261113`, 추천안 ID가 `OPT-S4`이고 위 값과 일치하면 7단계에서 Proceed → Confirm으로 승인합니다. 값이 다르거나 조회 결과를 확인하지 못했다면 승인하지 않고 원본 결과를 먼저 확인합니다. 에이전트나 위험 이벤트를 새로 만들거나 다시 보내지 않습니다. 같은 이벤트의 제안이 두 번 이상 왔다면 `03_risk_event`를 여러 번 실행한 것입니다. 그중 하나만 승인합니다.

## 7. Teams에서 승인

1.  Teams의 Fabric Operations Agent 채팅에서 6단계에서 확인한 `oa_am` 제안을 엽니다.
2.  Proceed를 누릅니다.
3.  Confirm details for ApplyRebalanceOption에서 값을 확인합니다.

    | 매개 변수 | 확인할 값 |
    |---|---|
    | `event_id` | `LIM-BDST01-20261113` |
    | `option_id` | `OPT-S4` |

4.  값이 맞으면 Confirm을 누릅니다. 다르면 Cancel을 누르고 5단계의 이벤트를 다시 확인합니다.

예상 결과: 카드에 You selected: Confirm이 보이고, 이어서 `oa_am`의 Action submitted 메시지(`ApplyRebalanceOption has been submitted using the provided parameters.`)가 옵니다. 접수 메시지가 완료를 뜻하지는 않습니다. `nb_apply_decision`이 `01_ingest_validate`까지 다시 실행하는 데 세션 시작을 포함해 약 3–5분 걸립니다.

## 8. 실행과 반영 확인

1.  Fabric 왼쪽 Monitor를 열고 Job runs에서 Item name이 `nb_apply_decision`, Item type이 `Notebook`인 행을 찾습니다. Workspace가 본인의 `ws-pNNN`인지도 확인합니다. Last run status가 `In progress`이면 실행 중이므로 Teams에서 다시 승인하거나 Notebook을 직접 실행하지 않습니다.
2.  Refresh를 누르며 Last run status가 `Succeeded`가 될 때까지 기다립니다.
3.  `nb_apply_decision` 행을 눌러 실행 상세를 엽니다. Item snapshots 탭의 왼쪽 목록에서 `nb_apply_decision`을 선택하고 마지막 셀의 출력으로 스크롤합니다. 오른쪽 Run details의 Status가 `Success`인지, 아래 Input parameter가 승인한 `event_id`·`option_id`와 일치하는지도 확인합니다.

    마지막 셀에 아래 줄이 있습니다.

    ``` text
    Contoso 단기채권 펀드 실질 차주 Tailspin건설: 2.84% / 한도 3.00% → 주의
    Alpine제삼차 PF-ABSTB: 남은 수량 0(액면 1만 원 단위)
    LIM-BDST01-20261113: LimitRiskEvent에 resolved 추가
    ```

    Alpine제삼차 PF-ABSTB 58,400(액면 1만 원 단위)을 모두 판 것으로 반영되어, 실질 차주 Tailspin건설 합산이 4.29%에서 2.84%로 내려왔습니다. 한도 3% 이하라 초과는 아니지만 한도의 90%(2.7%) 이상이라 주의입니다. 전량 매도한 종목은 `gold.holding`에서 빠집니다. 줄 아래에는 같은 이벤트의 상태 이력 표가 나옵니다. 비슷한 시각에 `ont_am_graph_…`의 새로 고침 기록이 생길 수 있습니다. 승인 반영 Notebook은 Graph 새로 고침을 요청만 하고 기다리지 않으므로, Graph로 다시 탐색하기 전에는 Monitor에서 새로 고침이 끝났는지 확인합니다.

4.  `eh_am_queryset`에서 아래 쿼리를 실행합니다.

    ``` text
    LimitRiskEvent
    | project status_time, event_id, event_status, target_name, exposure_pct, limit_pct, recommended_option_id
    | order by status_time asc
    ```

    예상 결과: 같은 `LIM-BDST01-20261113`의 3행이 시간 순서로 있습니다. 세 행 모두 `target_name`은 `Tailspin건설`, `limit_pct`는 `3`, `recommended_option_id`는 `OPT-S4`입니다.

    | event_status | exposure_pct | 뜻 |
    |---|---|---|
    | `open` | 4.29 | 5단계에서 보낸 위험 |
    | `approved` | 4.29 | 담당자 승인 직후(아직 재계산 전) |
    | `resolved` | 2.84 | 재계산 후 한도 초과 해소 |

    승인 전에 `03_risk_event`를 두 번 이상 실행했다면 `approved` 앞에 `open` 행이 실행한 횟수만큼 있습니다. Operations agent는 `event_status`가 `open`으로 바뀔 때만 알리므로, `approved`·`resolved` 행으로는 알림을 다시 보내지 않습니다.

5.  `lh_am`을 열고 오른쪽 위 Lakehouse ▾를 SQL analytics endpoint로 바꿉니다. 도구 모음 맨 왼쪽의 Sync metadata from the Lakehouse 아이콘을 누릅니다. 누르지 않으면 승인 전 값(4.29%, 체결 기록 없음)이 그대로 보일 수 있습니다.
6.  New SQL query를 누르고 아래 쿼리를 실행합니다.

    ``` sql
    SELECT trade_id, option_id, fund_code, sec_id, sell_qty, est_cost_krw, approved_by, source
    FROM ops.trade_log;

    SELECT holding_id, quantity, ROUND(weight_pct, 2) AS weight_pct
    FROM gold.holding
    WHERE fund_code = 'BDST01'
    ORDER BY weight_pct DESC;

    SELECT target_type, target_name, ROUND(weight_pct, 2) AS weight_pct, limit_pct, status
    FROM ops.limit_check
    WHERE fund_code = 'BDST01' AND status <> N'정상'
    ORDER BY weight_pct DESC;
    ```

    결과 창 오른쪽 위의 Result 드롭다운에서 쿼리 1–3의 결과를 차례로 고릅니다.

확인할 결과: Result: 1은 체결 기록 1행입니다. `TRD-LIM-BDST01-20261113`, `OPT-S4`, `BDST01`, `SEC-8031`, 매도 수량 `58400`, 비용 `3480000`, 승인자 `<에이전트를 만든 계정> (Teams 승인)`, 출처 `Operations agent`를 확인합니다. Result: 2는 BDST01의 보유 종목 7행이고(승인 전 8행), Alpine제삼차 PF-ABSTB 행(`BDST01|SEC-8031`)이 없습니다. Result: 3은 2행으로 실질 차주 Wingtip건설 `4.65`(한도 5)와 실질 차주 Tailspin건설 `2.84`(한도 3)가 모두 주의이고 초과는 없습니다.

승인 전후를 정리하면 다음과 같습니다.

| 항목 | 승인 전 | 승인 뒤 |
|---|---|---|
| BDST01 Alpine제삼차 PF-ABSTB | 58,400(액면 1만 원 단위), 579,980,912원, 1.45% | 0(전량 매도) |
| BDST01 실질 차주 Tailspin건설 | 4.29% 초과 | 2.84% 주의 |
| BDST01 자산총액 | 39,997,380,505원 | 39,993,900,505원(예상 비용만큼 감소) |
| BDST01 현금·기타 | 27,980,199,594원 | 28,556,700,506원 |
| 이벤트 `LIM-BDST01-20261113` | `open` | `open` → `approved` → `resolved` |
| `ops.trade_log` | 0행 | `TRD-LIM-BDST01-20261113` 1행 |

`approved_by`는 Notebook 실행 계정(에이전트를 만든 사람의 위임된 권한)을 기록한 값입니다. 뒤의 `(Teams 승인)` 문구만으로 실제 Teams 승인자 신원이 증명되지는 않습니다. 승인 증빙은 Teams 카드와 에이전트의 Activity log를 함께 확인합니다. 이 모든 변경은 실습 데이터 안의 기록과 재계산이며 실제 주문이 아닙니다. 공용 PostgreSQL 원천도 바뀌지 않습니다.

## 9. 감시 멈추기

`oa_am`으로 돌아가 도구 모음의 Stop을 누릅니다. Welcome 창이 다시 뜨면 X로 닫고 누릅니다. 에이전트는 멈추기 전까지 약 5분마다 조회하며 용량을 씁니다.

예상 결과: 오른쪽 위에 Agent stopped successfully가 보이고, 도구 모음의 Start가 활성, Stop이 비활성입니다.

## 10. 이론: 에이전트 권한·비용·다른 구성

| 주제 | 내용 |
|---|---|
| 신원과 권한 | 에이전트마다 Microsoft Entra Agent ID로 전용 신원(특수한 서비스 주체)이 만들어져 Entra 관리 센터에서 관리됩니다. 에이전트는 위임(On-Behalf-Of) 방식으로 동작해 만든 사람의 권한으로 조회하고 액션을 실행하며, 기록에는 에이전트 신원으로 남습니다. 받는 사람이 승인해도 액션은 만든 사람의 권한으로 실행됩니다. Agent ID는 에이전트 항목의 상태 표시줄에서 볼 수 있습니다. |
| 받는 사람 | 기본은 만든 사람에게 Teams 메시지를 보냅니다. 설정의 Agent behavior → Edit에서 다른 사용자나 Teams 채널로 바꿀 수 있고, 받는 사람은 같은 조직이며 에이전트 항목에 쓰기 권한이 있어야 합니다. 받는 사람을 바꿔도 조회·액션에 쓰는 자격 증명은 바뀌지 않습니다. |
| 데이터 원본 | 한 번에 하나만 연결합니다. Eventhouse는 테이블과 바로가기 테이블만 되고 함수·구체화된 뷰는 안 됩니다. Ontology를 원본으로 쓰려면 같은 작업 영역에 있고 식별자로 쓸 정적 속성이 있어야 하며, 평균 같은 집계나 AND 조건 규칙은 지원하지 않습니다. 그래서 이 실습은 실질 차주 합산 판정과 리밸런싱안 추천을 Notebook이 끝내고 Eventhouse에 이벤트로 보냈습니다. |
| 액션 | Teams 메시지(기본), Fabric 항목 실행(Notebook·파이프라인·사용자 데이터 함수 등), Power Automate 흐름. 3일 안에 응답하지 않은 제안은 만료되어 승인할 수 없습니다. |
| 설정과 점검 | 리본의 Copilot 채팅으로 목표·규칙·임계값을 대화하며 만들고 다듬을 수 있습니다. 지침과 업무 목표는 현재 영어만 지원합니다. 규칙마다 KQL 쿼리가 있어 Copy code로 꺼내 KQL Queryset에서 검증할 수 있고, Activity log에서 평가한 조건·추천·응답 기록을 봅니다. 열 이름만으로 뜻이 분명하지 않으면 KQL 테이블의 열 설명을 채워 두면 에이전트가 값을 더 정확히 해석합니다. |
| 비용 | Playbook 생성은 Copilot in Fabric, 시작한 동안의 감시는 Operations agent compute(시간당 0.46 CU 시간), 조건 충족 시 요약·추천은 autonomous reasoning 미터로 용량을 씁니다. 감시하는 Eventhouse의 쿼리와 30일 보관되는 감시 데이터의 OneLake 저장도 별도입니다. 실습이 끝나면 반드시 Stop합니다. Stop은 이 에이전트만 멈추며 용량 일시 중지와는 다릅니다. |

Operations agent도 원격 MCP 서버를 제공합니다. 04장의 Data agent MCP가 질문에 답하는 도구 1개라면, Operations agent MCP는 에이전트를 설정하고 상태를 조회하는 도구 모음입니다.

| 엔드포인트 | 제공 도구 |
|---|---|
| `https://api.fabric.microsoft.com/v1/mcp/workspaces/{WorkspaceId}/operationsAgents/{ItemId}/configure` | 지침·지식 원본·액션 조회와 변경(`get_agent_instructions`, `set_agent_instructions`, `get_agent_knowledge_sources`, `add_or_update_eventhouse_knowledge_source`, `add_or_update_fabric_ontology_knowledge_source`, `remove_knowledge_source`, `get_agent_actions`, `add_or_update_agent_action`, `remove_agent_action`), Playbook 생성과 확인(`generate_playbook`, `get_generate_playbook_status`, `get_playbook_summary`, `get_playbook_rules`, `get_rule_details`), 시작·중지(`start_agent`, `stop_agent`) |
| `https://api.fabric.microsoft.com/v1/mcp/workspaces/{WorkspaceId}/operationsAgents/{ItemId}/query` | 요약과 상태(`get_agent_summary`, `get_agent_state`: Active·Inactive·Unconfigured), 감시 규칙과 감시 기록(`get_monitored_rules`, `get_operation_details`, `query_operations`) |

인증은 Microsoft Entra ID 토큰(OAuth)이고 작업 영역 Contributor 이상이 필요합니다. 쓰기 도구는 로그인한 사용자의 권한으로 실행되므로 도구 호출을 승인하기 전에 검토합니다. 공식 문서의 클라이언트는 VS Code의 GitHub Copilot(`.vscode/mcp.json`)과 GitHub Copilot CLI(`/mcp add`)이고, 자동 검색이 없어 URL을 클라이언트 설정에 직접 넣습니다. URL 한 쌍은 에이전트 하나에만 쓰입니다. Real-Time Intelligence의 MCP 기능은 미리 보기입니다.

## 이 장의 완료 기준

- `oa_am`의 `ApplyRebalanceOption`이 Action connected이고, Teams에서 BDST01의 실질 차주 Tailspin건설 한도 초과와 추천 리밸런싱안 `OPT-S4`의 제안을 받았습니다.
- 근거를 `ops.option_eval`과 대조한 뒤 Teams에서 `OPT-S4`를 승인했고 `nb_apply_decision`이 Succeeded입니다.
- `LimitRiskEvent`에 `open` → `approved` → `resolved` 이력이 있습니다.
- `ops.trade_log`에 체결 기록 1행이 있고, `gold.holding`에서 BDST01의 Alpine제삼차 PF-ABSTB가 빠졌으며, `ops.limit_check`에서 BDST01의 실질 차주 Tailspin건설이 2.84%(주의)이고 초과가 없습니다.
- `oa_am`이 Stop 상태입니다.

여기에 남긴 것은 담당자의 승인과 그에 따른 실습 데이터의 재계산입니다. 실제 주문을 낸 것은 아닙니다.

## Troubleshooting

제안 받기(1–6단계)

- `.create-merge` 명령이 권한 오류로 실패하면 본인 작업 영역의 역할이 Contributor 이상인지 관리자에게 확인합니다.
- Generate playbook 뒤 No playbook generated가 보이면 지침에 `LimitRiskEvent.event_status`처럼 테이블 이름과 열 이름이 있는지, Knowledge가 `eh_am`인지 확인하고 저장한 뒤 다시 누릅니다. 그래도 열을 잘못 짚으면 공식 모범 사례대로 밑줄이 들어간 열 이름을 큰따옴표로 감쌉니다(예: `"event_status"`).
- 데이터 원본이 요청을 제한한다는 안내(rate-limiting)가 보이면 1–2분 뒤 다시 Generate playbook을 누릅니다.
- 규칙이 의도대로인지 직접 보려면 규칙의 Copy code로 쿼리를 복사해 `eh_am_queryset`에서 실행합니다. 쿼리의 `startTime`, `endTime`을 최근 시각이나 `now()`로 바꿉니다.
- Start를 누를 수 없으면 Playbook을 만든 뒤 저장했는지 확인합니다.
- `03_risk_event`에서 `LimitRiskEvent 테이블이 없습니다` 오류가 나면 1단계를 먼저 실행합니다. `eh_am Eventhouse가 정확히 1개 있어야 합니다` 오류는 작업 영역의 Eventhouse 이름이 `eh_am`인지 확인하고, 없으면 1단계의 첫 번째 항목대로 만듭니다.
- `ops.limit_check 기준일 …이 base_date=…와 다릅니다` 오류가 나면 `01_ingest_validate`가 다른 기준일로 성공한 상태입니다. 기준일 `2026-11-13`으로 파이프라인이나 `01_ingest_validate`를 다시 실행한 뒤 `03_risk_event`를 실행합니다.
- `open 상태인 위험 이벤트가 없어 보내지 않았습니다`가 나오면 이미 승인·해소된 이벤트입니다. 7–9단계를 마친 상태라면 정상이며, 이때 `ops.option_eval`도 0행입니다.
- `LimitRiskEvent`에 같은 `event_id`의 `open` 행이 여러 개이거나 Teams 제안이 여러 번 오면 `03_risk_event`를 여러 번 실행한 것입니다. 이 Notebook은 실행할 때마다 `open` 상태인 이벤트를 다시 보냅니다. 제안은 하나만 승인하고, 승인 전에는 다시 실행하지 않습니다. 다른 제안을 또 승인해도 체결 기록은 늘지 않고(`체결 기록이 이미 있어 추가하지 않았습니다`), 이벤트가 이미 `resolved`이면 `상태 'resolved'에서는 승인을 반영할 수 없습니다` 오류로 멈춥니다.
- Teams 채팅 목록에 Fabric Operations Agent가 없으면 Teams 왼쪽 Apps에서 `Fabric Operations Agent`를 검색해 추가합니다.
- 10분이 지나도 메시지가 오지 않으면 에이전트가 시작 상태인지, `03_risk_event`를 Start 뒤에 실행했는지 확인합니다. 왼쪽 Activity log에서 규칙 평가·오류 기록을 봅니다. 사용량이 많으면 AI가 만들지 않은 단순한 메시지가 올 수 있습니다.
- 반복 실습에서 새 알림이 필요하면 Stop한 뒤, 실습 전용 이력이 필요 없을 때만 `.clear table LimitRiskEvent data`로 지우고 [관리자 준비 가이드](../admin/README.md)의 초기화 순서를 따릅니다.

승인과 반영(7–9단계)

- `Action submitted` 뒤 Monitor에 실행 기록이 없으면 2–3분 기다립니다. 계속 없으면 `ApplyRebalanceOption`이 Action connected인지 3단계를 확인합니다.
- Failed이면 Monitor에서 실패한 셀을 확인합니다.
    - `option_id='…'가 이벤트의 추천 리밸런싱안 'OPT-S4'와 다릅니다`: Confirm 단계에서 값이 바뀐 경우입니다. 추천안과 다른 값은 기록하지 않습니다.
    - `OPT-S4는 BDST01의 한도를 기한 안에 해소하는 리밸런싱안이어야 합니다`: `ops.option_eval`에 `feasible`인 `OPT-S4`가 없습니다. 한도 초과가 해소된 뒤 `03_risk_event`를 다시 실행하면 `ops.option_eval`이 0행이 되어 이 오류가 납니다. 다시 승인하지 않고 8단계로 결과만 확인합니다.
    - `상태 'resolved'에서는 승인을 반영할 수 없습니다`: 이미 반영된 이벤트입니다. 8단계로 결과만 확인합니다.
    - `위험 이벤트가 정확히 1행이어야 합니다`: `nb_apply_decision`의 기본 Lakehouse가 본인 `lh_am`인지 2단계를 확인합니다.
    - `01_ingest_validate`를 찾지 못하는 오류: Notebook 이름이 바뀌었는지 확인합니다. 같은 작업 영역에 원래 이름으로 있어야 합니다.
- 실패 후에는 재승인 전에 8단계의 상태 이력·체결 기록·한도 점검을 읽기 전용으로 확인합니다. 실제로 승인했던 이벤트와 리밸런싱안이고 상태가 `open` 또는 `approved`인 경우에만 관리자 안내에 따라 같은 액션을 재시도합니다. 승인 증빙 없이 기본 매개 변수로 Notebook을 직접 실행하지 않습니다. `resolved`이면 재실행하지 않고 결과만 확인합니다. 같은 이벤트의 체결 기록은 중복으로 추가되지 않지만(`체결 기록이 이미 있어 추가하지 않았습니다`), 그것이 전체 실행 성공을 뜻하지는 않습니다.
- `approved`만 있고 `resolved`가 없으면 먼저 Monitor에서 실행이 끝났는지 확인합니다. `Succeeded`인데도 `resolved`가 없으면 마지막 셀의 `아직 한도 초과입니다` 사유를 확인합니다.
- 승인 전 상태로 다시 실습하려면 `lh_am` Explorer의 Tables → `ops`에서 `trade_log`의 … → Delete로 체결 기록을 지우고, `01_ingest_validate` → `03_risk_event` 순서로 실행합니다. 보유 수량이 승인 전으로 돌아가고 BDST01의 실질 차주 Tailspin건설이 다시 초과가 되어 새 `open`이 전송됩니다. 에이전트는 먼저 Start 상태로 둡니다.

## 공식 문서

- [Operations agent 만들기와 설정](https://learn.microsoft.com/en-us/fabric/real-time-intelligence/operations-agent)·[모범 사례와 제한](https://learn.microsoft.com/en-us/fabric/real-time-intelligence/operations-agent-limitations)·[액션](https://learn.microsoft.com/en-us/fabric/real-time-intelligence/operations-agent-actions)
- [Operations agent 과금](https://learn.microsoft.com/en-us/fabric/real-time-intelligence/operations-agent-billing)
- [Operations agent 원격 MCP 서버](https://learn.microsoft.com/en-us/fabric/real-time-intelligence/mcp-remote-operations-agent)
- [KQL Queryset 만들기](https://learn.microsoft.com/en-us/fabric/real-time-intelligence/create-query-set)

## 다음 단계

[06. Fabric app 대시보드와 코드 관리 (시연·이론)](06-code-management.md)
