# 07. 마무리

[목차](../README.md) \| 이전: [06. Fabric app 대시보드 (시연)](06-fabric-app-dashboard.md)

지금까지 PostgreSQL 원천을 파이프라인으로 적재·검증했습니다. Ontology와 Graph로 시스템마다 다른 코드와 신용보강으로 이어진 실질 차주 관계를 연결했고, Data agent를 M365 Copilot에서 불러 질문했으며, Operations agent의 제안을 Teams에서 승인해 반영했습니다. 06장에서는 그 결과를 Fabric app 대시보드로 공유하는 시연을 보았습니다. 마지막으로 승인 뒤 같은 질문의 답이 어떻게 바뀌었는지 확인하고, 실습 중에 켠 감시·일정·세션을 멈춥니다.

만든 것 확인 → 승인 뒤 같은 질문 다시 하기 → 감시·일정·세션 멈추기 순서로 진행합니다. 실습 약 6분입니다.

이 장의 미션: “위험 판단에 쓴 근거, 담당자가 승인한 리밸런싱안, 데이터에 반영된 결과”를 구분해 설명합니다. 승인 뒤 Q2·Q5·Q6의 답이 정답 Notebook과 같이 바뀌었는지 확인하고, 감시와 일정이 멈췄는지 확인합니다. 건너뛰었거나 답을 확인하지 못한 단계는 실행 완료와 구분해 남깁니다.

## 시작 전 확인

- 05장 7–9단계를 마쳤습니다. `nb_apply_decision`이 Monitor에서 Succeeded이고, `LimitRiskEvent`에 `resolved`가 있고, `oa_am`을 Stop했습니다.
- 결과를 확인할 때 `nb_apply_decision`, `03_risk_event`, `pl_am_ingest`는 다시 실행하지 않습니다. 이 장에서 다시 실행하는 것은 데이터를 읽기만 하는 `02_answers`뿐입니다.

## 1. 만든 것 확인하기

| 장 | 만든 것 | 확인할 결과 |
|---|---|---|
| 01 | Connection `pg_contoso_am_pNNN`, Lakehouse `lh_am`, Copy job `cj_am_ingest` | 공용 PostgreSQL `contoso_am`의 원천 테이블 10개(신용심사의 신용등급 이력·신용보강 약정 포함)를 본인 읽기 전용 계정으로 읽어 `lh_am`에 복사했습니다. 원천 DB는 바뀌지 않았습니다. |
| 02 | Pipeline `pl_am_ingest`(Copy job 작업 → Notebook 작업 `01_ingest_validate`)와 일정, `gold`·`ops` 테이블 | 적재 → 검증 → Gold·한도 점검이 한 번에 실행되어 BDST01의 실질 차주 Tailspin건설 4.29%(한도 3%) 초과가 나왔고, 일부러 낸 실패(기준일 2026-11-14, V04)를 실패한 작업과 `ops.validation_log`로 진단했습니다. 일정은 만들어 두고 껐습니다. |
| 03 | Ontology `ont_am`, Graph model | 운용 코드·표준코드, 운용시스템 종목코드·ISIN을 같은 엔터티로 묶고 신용보강 관계(`Security_guaranteedBy_Issuer`)를 이었습니다. GQL로 BDST01의 실질 차주 Tailspin건설 합산 4.29%가 채무증권 3개(Alpine제일차 PF-ABCP 1.90%, Alpine제삼차 PF-ABSTB 1.45%, Tailspin건설 제7회 무보증사채 0.93%)에서 온 것을 찾았습니다. |
| 04 | Data agent `da_am`(Agent Store 게시), `02_answers` | 질문 6개의 답을 정답 Notebook과 대조했고, M365 Copilot에서 같은 에이전트에 BDST01의 초과 이유와 추천 리밸런싱안을 물었습니다. |
| 05 | `LimitRiskEvent`, Operations agent `oa_am`, `03_risk_event`, `nb_apply_decision` | 추천 리밸런싱안 `OPT-S4`(비용 3,480,000원)를 Teams에서 승인했고, 체결 기록 → Alpine제삼차 PF-ABSTB 보유 0 → 한도 재점검(실질 차주 Tailspin건설 4.29% → 2.84%) → 이벤트 `resolved`까지 반영했습니다. |
| 06 | (시연) Fabric app 한도 대시보드 | 강사가 배포한 대시보드의 숫자(점검 대상 34건, 초과 0건, 주의 3건, 이벤트 `LIM-BDST01-20261113` 해소됨)가 05장 승인 뒤 본인 결과와 같은 것을 확인했습니다. |

판단 근거는 Gold 데이터(신용등급과 신용보강 약정 포함)와 한도 규칙이고, 추천은 Notebook(`03_risk_event`)이 계산했으며, 결정은 담당자가 Teams에서 했습니다. Data agent와 Operations agent의 설명은 그 계산과 대조해 확인했습니다. 승인으로 바뀐 것은 실습 Lakehouse의 체결 기록과 다시 계산한 비중이며, 실제 주문은 나가지 않았습니다.

## 2. 승인 뒤 같은 질문 다시 하기

05장에서 `OPT-S4`를 반영해 BDST01의 Alpine제삼차 PF-ABSTB 58,400(액면 1만 원 단위)을 모두 판 것으로 계산했고, 실질 차주 Tailspin건설 합산이 4.29%(초과)에서 2.84%(주의)로 내려왔습니다. 04장과 같은 질문을 다시 해서 정답과 에이전트의 답이 함께 바뀌는지 확인합니다.

1.  작업 영역에서 `02_answers`를 열고 도구 모음의 Run all을 누릅니다. 04장에서 기본 Lakehouse를 `lh_am`으로 연결해 두었으므로 다시 연결하지 않습니다. 약 1분 걸립니다.

    확인할 결과: 첫 출력이 `Gold 기준일 2026-11-13, 한도 점검 대상 34행(종목 20행, 실질 차주 14행)`입니다. 04장에서는 35행(종목 21행)이었고, 전량 매도한 Alpine제삼차 PF-ABSTB의 종목 행이 빠졌습니다. Q5의 두 번째 표(종목별 내역)는 한도를 넘은 펀드가 없어 비어 있고, Q6 셀은 리밸런싱안 표 대신 `BDST01: 기준일에 한도를 넘은 대상이 없어 리밸런싱이 필요 없습니다.`를 출력합니다.

    맨 아래 정답 요약은 아래와 같습니다. Q1·Q3·Q4는 04장과 같고 Q2·Q5·Q6이 바뀝니다. 셀마다 적힌 예상 결과는 승인 전 값이므로, 이 단계에서는 셀의 출력과 아래 내용을 비교합니다.

    ``` text
    Q1  QZ5301000558 = BDST01 Contoso 단기채권 펀드, QZ6700811017 = Alpine제일차 PF-ABCP(SEC-8011) 76,300(액면 1만 원 단위), 평가액 760,434,794원(1.90%), 발행사 Alpine제일차(SPC) → 실질 차주 Tailspin건설(채무인수 약정, Riverside 주상복합 개발사업)
    Q2  BDST01 실질 차주 Wingtip건설 4.65%(한도 5%) 주의, MXBL01 실질 차주 Tailspin건설 2.86%(한도 3%) 주의, BDST01 실질 차주 Tailspin건설 2.84%(한도 3%) 주의
    Q3  Alpine제이차 PF-ABCP 2.40%: 발행사 Alpine제이차, 실질 차주 Wingtip건설(채무인수 약정) → Tailspin건설이 아니라 Wingtip건설 한도에 들어감(Wingtip건설 합산 4.65%, 한도 5%, 주의)
    Q4  종목 Tailspin건설 보통주 1.38%(한도 10%) 정상, 실질 차주 Tailspin건설 2.86%(한도 3%) 주의 → 주식은 실질 차주 합산에 넣지 않으므로 초과 아님(주식을 더한 4.24%는 한도와 비교하는 값이 아님)
    Q5  MXBL01 2.86% 주의, BDST01 2.84% 주의, BDCP01 2.17%
    Q6  BDST01: 한도 초과가 없어 리밸런싱이 필요 없음
    ```

    Q1은 팔지 않은 Alpine제일차 PF-ABCP를 묻는 질문이라 그대로입니다. 자산총액이 비용만큼 줄어 비중이 아주 조금 커졌지만 반올림하면 1.90%로 같습니다.

2.  본인 작업 영역에서 Data agent `da_am`을 열고 채팅 창의 Clear chat을 눌러 앞 대화를 지운 뒤 Q2, Q5, Q6을 하나씩 다시 묻습니다. 아래 표의 질문 문장을 그대로 복사해 붙여 넣습니다([04장 4단계](04-data-agent-m365.md#4-질문하고-정답과-비교)와 같은 문장). 시간이 부족하면 Q2와 Q6만 묻습니다.

    | 번호 | 질문(복사해 붙여 넣기) | 승인 전(04장) | 승인 뒤 확인할 정답 |
    |---|---|---|---|
    | Q2 | 기준일에 투자 한도를 넘었거나 한도의 90% 이상인 펀드와 대상을 비중과 함께 알려줘. | BDST01 실질 차주 Tailspin건설 4.29%(한도 3%) 초과, BDST01 실질 차주 Wingtip건설 4.65%(한도 5%) 주의, MXBL01 실질 차주 Tailspin건설 2.86%(한도 3%) 주의 | BDST01 실질 차주 Wingtip건설 4.65%(한도 5%) 주의, MXBL01 실질 차주 Tailspin건설 2.86%(한도 3%) 주의, BDST01 실질 차주 Tailspin건설 2.84%(한도 3%) 주의 |
    | Q5 | Tailspin건설이 실질 차주인 증권을 펀드별로 합산하면 각각 몇 %야? 한도를 넘은 펀드는 종목별로 나눠서 보여줘. | BDST01 4.29% 초과, MXBL01 2.86% 주의, BDCP01 2.17% / BDST01 Alpine제일차 PF-ABCP 1.90%(채무인수 약정), BDST01 Alpine제삼차 PF-ABSTB 1.45%(자금보충 약정), BDST01 Tailspin건설 제7회 무보증사채 0.93%(직접 발행) | MXBL01 2.86% 주의, BDST01 2.84% 주의, BDCP01 2.17% |
    | Q6 | Contoso 단기채권 펀드의 한도 초과를 해소 기한 안에 해소하는 리밸런싱안 중 비용이 가장 낮은 안은 뭐야? 실행하면 비중이 어떻게 돼? | OPT-S4 Alpine제삼차 PF-ABSTB 전량 매도(주관 증권사 중개), 비용 3,480,000원, 2026-11-18 완료(해소 기한 2026-11-20) → Tailspin건설 4.29%에서 2.84% / 더 싼 OPT-S1(0원)은 기한을 넘김 / 더 싼 OPT-S2(961,000원)은 한도를 해소하지 못함 / 더 싼 OPT-S3(1,869,000원)은 한도를 해소하지 못함 | BDST01: 한도 초과가 없어 리밸런싱이 필요 없음 |

    확인할 결과: 답의 대상·수치·결론이 표의 승인 뒤 정답과 같습니다. BDST01의 Tailspin건설 2.84%는 한도 3% 이하지만 한도의 90%(2.7%) 이상이라 정상이 아니라 주의입니다. Q5에서 한도를 넘은 펀드가 없으면 종목별 내역은 없어도 됩니다. Data agent는 Ontology를 문맥으로만 쓰고 질문할 때마다 `lh_am`의 `gold` 테이블을 조회하므로, 다시 게시하지 않아도 바뀐 데이터로 답합니다. M365 Copilot에 게시한 같은 에이전트도 같은 답을 하므로, 라이선스가 있는 환경에서는 M365 Copilot의 새 채팅에서 물어도 됩니다.

    Q6은 "초과가 없어 필수 리밸런싱안이 없다"는 결론이 맞으면 정답입니다. 리허설에서는 결론 뒤에 "그래도 비용이 가장 낮은 안"으로 OPT-S1(0원)을 덧붙이기도 했습니다. 초과가 없으니 OPT-S1의 해소 기한 문제도 따질 필요가 없으므로 틀린 답은 아닙니다. 그러나 승인 전처럼 OPT-S4를 추천하면 앞 대화나 승인 전 데이터를 쓴 것입니다.

    리허설에서 Fabric `da_am`에 다시 물은 답입니다. 빨간 상자로 표시한 결론과 수치를 표의 승인 뒤 정답과 비교합니다.

    <img src="../assets/screenshots/d07-q2-after.png" width="1000" alt="승인 뒤 Q2 답. 빨간 상자로 표시한 초과 0건, 주의 3건(BDST01 Tailspin건설 2.8362%, BDST01 Wingtip건설 4.6528%, MXBL01 Tailspin건설 2.8603%)" />

    <img src="../assets/screenshots/d07-q5-after.png" width="1000" alt="승인 뒤 Q5 답. 빨간 상자로 표시한 한도 초과 펀드 없음과 BDST01 2.8362%, BDCP01 2.1674%, MXBL01 2.8603%" />

    <img src="../assets/screenshots/d07-q6-after.png" width="1000" alt="승인 뒤 Q6 답. 빨간 상자로 표시한 BDST01 한도 초과 없음 결론과 덧붙인 OPT-S1 0원 안" />

3.  (선택) 작업 영역에서 `ont_am_graph`로 시작하는 Graph model을 열고 [03장 7단계](03-ontology-graph.md#7-gql로-실질-차주-노출-탐색)의 두 번째 GQL을 다시 실행합니다.

    확인할 결과: 3행이 나오고 맨 위 행이 `MXBL01` 약 2.86입니다. 이어서 `BDST01` 약 2.84, `BDCP01` 약 2.17이며 3%를 넘는 행이 없습니다. 첫 번째 GQL을 다시 실행하면 Alpine제일차 PF-ABCP(약 1.90)와 Tailspin건설 제7회 무보증사채(약 0.93) 2행만 나옵니다. 전량 매도한 Alpine제삼차 PF-ABSTB는 `gold.holding`에서 빠졌기 때문입니다. BDST01이 여전히 약 4.29이면 Graph 새로 고침이 아직 끝나지 않은 것입니다(Troubleshooting 참고).

## 3. 감시·일정·세션 멈추기

1.  본인 작업 영역에서 `oa_am`을 엽니다. 05장 9단계에서 멈췄다면 도구 모음의 Start가 활성입니다. Stop이 활성이면 아직 감시 중이므로 Stop을 누릅니다.
2.  `pl_am_ingest`를 열고 Home 탭의 Schedule을 누릅니다. 02장 4단계에서 만든 일정의 토글이 꺼져 있는지 확인하고, 켜져 있으면 끕니다.
3.  열려 있는 Notebook에 활성 Spark 세션이 남아 있으면 Stop session을 누릅니다.

확인할 결과: `oa_am`의 Start가 활성이고 Stop이 비활성입니다. `pl_am_ingest`의 일정이 꺼져 있고 활성 Spark 세션이 없습니다. Operations agent Stop과 Fabric 용량 일시 중지는 다릅니다. Stop은 이 에이전트의 감시만 멈추고, 용량 일시 중지는 그 용량의 모든 작업 영역을 멈춥니다. 용량 일시 중지, 실습 작업 영역·계정 삭제, 공용 PostgreSQL 서버 삭제, Agent Store에 게시한 에이전트 정리는 관리자가 [관리자 준비 가이드](../admin/README.md)의 순서대로 합니다. 참가자는 실습 항목을 지우지 않아도 됩니다.

## 이 장의 완료 기준

- 장마다 만든 항목과 확인한 결과를 1절의 표와 대조했습니다.
- 승인 뒤 `02_answers`의 정답 요약에서 Q2·Q5·Q6이 바뀐 것을 확인했고, Fabric의 Data agent `da_am`에 Q2와 Q6 이상을 다시 물어 같은 답을 받았습니다. 받지 못했다면 받지 못한 질문을 따로 적었습니다.
- `oa_am`이 Stop 상태이고, `pl_am_ingest`의 일정이 꺼져 있고, 활성 Spark 세션이 없습니다.

## Troubleshooting

- `02_answers`의 첫 출력이 35행이고 정답 요약이 승인 전 값(Q2의 Tailspin건설 4.29% 초과, Q6의 `OPT-S4`)이면 승인 반영이 끝나지 않은 것입니다. 05장 8단계로 돌아가 `nb_apply_decision`이 Succeeded인지, `LimitRiskEvent`에 `resolved`가 있는지, `ops.trade_log`에 체결 기록 1행이 있는지 확인합니다.
- `02_answers`가 `Gold 기준일 … base_date=…와 다릅니다`처럼 기준일 오류로 멈추면 다른 기준일로 파이프라인을 실행한 것입니다. 기준일 `2026-11-13`으로 `pl_am_ingest`를 한 번 실행한 뒤 다시 Run all을 누릅니다. 승인한 체결 기록은 `ops.trade_log`에 남아 있어 다시 실행해도 승인 뒤 상태로 계산됩니다.
- `02_answers`는 맞는데 에이전트가 승인 전 수치를 말하면 앞 대화의 수치를 가져다 쓴 것일 수 있습니다. M365 Copilot에서는 새 채팅을 열고, Fabric에서는 Clear chat을 누른 뒤 다시 묻습니다. 실행 단계의 쿼리를 열어 `gold.holding`을 실제로 조회했는지 봅니다.
- Q6에 리밸런싱안을 추천하면 먼저 `BDST01에 지금 실질 차주 한도나 동일종목 한도를 넘은 대상이 있어?`라고 묻습니다. 초과가 없으면 리밸런싱이 필요 없다는 것이 정답이고, 어떤 안이든 추천했다면 오답으로 봅니다.
- 3단계 두 번째 GQL에서 BDST01이 여전히 약 4.29이거나 첫 번째 GQL에 Alpine제삼차 PF-ABSTB가 남아 있으면 Graph가 승인 전 데이터를 보여 주는 것입니다. `nb_apply_decision`은 Graph 새로 고침을 요청만 하고 기다리지 않습니다. `ont_am`의 Manage → Graph 화면에서 Last refresh를 확인하고, 필요하면 새로 고침 아이콘을 누른 뒤 몇 분 뒤 다시 실행합니다.
- `oa_am`에서 Stop을 눌러도 상태가 바뀌지 않으면 페이지를 새로 고친 뒤 도구 모음을 다시 확인합니다. 그래도 Stop이 활성이면 강사에게 알립니다.

## 공식 문서

- [Data agent의 Ontology 문맥과 실행 원본](https://learn.microsoft.com/en-us/fabric/data-science/data-agent-ontology-sources)
- [Operations agent 과금](https://learn.microsoft.com/en-us/fabric/real-time-intelligence/operations-agent-billing)·[파이프라인 실행과 일정](https://learn.microsoft.com/en-us/fabric/data-factory/pipeline-runs)
- [Fabric 용량 일시 중지와 다시 시작](https://learn.microsoft.com/en-us/fabric/enterprise/pause-resume)

## 다음 단계

이 장까지 마치면 실습이 끝납니다. 필요한 장은 [목차](../README.md)에서 다시 볼 수 있습니다.
