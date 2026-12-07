# 02. Notebook 검증과 파이프라인 운영

[목차](../README.md) \| 이전: [01. PostgreSQL 원천 연결과 Copy job 적재](01-postgresql-pipeline.md) \| 다음: [03. Ontology와 Graph](03-ontology-graph.md)

01장의 Copy job은 데이터를 옮기기만 했습니다. 이 장에서는 파이프라인을 만들어 그 Copy job 다음에 Notebook 작업을 이어 붙여 적재된 데이터를 검증하고, 통과하면 Ontology가 읽을 `gold` 테이블과 투자 한도 점검 결과를 만듭니다. 그다음 매 영업일 실행되게 일정을 걸고, 일부러 실패시켜 어디서 무엇이 잘못됐는지 진단합니다.

Notebook 직접 실행 → 파이프라인 만들고 이어 붙이기 → 파이프라인 실행 → 일정 설정 → 실패 진단 → 운영 이론 순서로 진행합니다. 실습 약 21분, 이론 약 4분입니다.

이 장의 미션: 매 영업일 “적재 → 검증 → Gold·한도 점검”이 한 번에 실행되게 만들고, 실패했을 때 실패한 작업·실패한 검증·원인을 화면과 검증 기록으로 찾습니다. 검증에 실패하면 이전 Gold가 그대로 남는다는 것도 확인합니다.

## 시작 전 확인

- 01장을 마쳐 Copy job `cj_am_ingest`가 있고, `lh_am`의 Tables에 원천 테이블 10개가 있습니다.
- 관리자가 넣어 둔 Notebook `01_ingest_validate`가 본인 작업 영역에 있습니다.

`01_ingest_validate`가 하는 일은 아래와 같습니다. 데이터가 수백 행 이하로 작아서 Spark로 읽은 뒤 Python으로 검증·계산합니다.

| 순서 | 내용 | 결과 |
|---|---|---|
| 1 | V01 원천 적재: 원천 테이블 10개와 필요한 열·행이 있는가<br>V02 키 중복: 종목 ID·펀드 코드 같은 키가 한 번씩만 나오는가 | 검증 결과 |
| 2 | V03 코드 연결: 운용시스템의 펀드 코드·종목 코드(ISIN·A+단축코드), 사무관리 표준코드, 시세 ISIN, 신용보강 약정의 ISIN과 보강 제공자가 모두 기준정보와 연결되고, 신용등급이 등급 체계(AAA … D) 안에 있는가 | 검증 결과 |
| 3 | V04 기준일 데이터: 기준일 종가와 그 이전의 보유 수량·현금이 있는가. 검증 결과를 기록하고 하나라도 실패하면 여기서 멈춥니다. | `ops.validation_log`(실행마다 추가) |
| 4 | 코드를 종목 ID(`sec_id`)와 운용 펀드 코드(`fund_code`)로 통일합니다. 발행사에는 기준일 현재 신용등급과 실질 차주 한도를, PF 유동화증권에는 신용보강 제공자를 붙이고 평가액·비중을 계산합니다. | `gold` 스키마 7개 테이블 |
| 5 | 동일종목 한도와 등급별 실질 차주 합산 한도(신용보강 제공자 기준, 주식 제외)를 판정하고, 초과이면 시작일과 해소 기한을 계산합니다. | `ops.limit_check` |
| 6 | 03장에서 만들 Graph가 있으면 새로 고칩니다. | Graph 새로 고침 요청 |

## 1. Notebook을 Lakehouse에 연결하고 직접 실행

파이프라인에 넣기 전에 Notebook을 한 번 직접 실행해 출력을 확인합니다.

1.  본인 작업 영역에서 `01_ingest_validate`를 엽니다. Copilot 안내 창이 나오면 Skip for now를 누릅니다.
2.  왼쪽 Explorer에서 Add data items → From OneLake catalog를 누르고, 본인 `lh_am`을 선택한 뒤 Add를 누릅니다. 같은 이름의 SQL analytics endpoint가 아니라 Lakehouse를 고릅니다.
3.  Data items 아래 OneLake의 `lh_am` 옆 … → Set as default lakehouse를 누릅니다. `lh_am` 옆에 핀 아이콘이 보이면 기본 Lakehouse로 연결된 것입니다.
4.  도구 모음의 Run all을 누릅니다. 처음 실행할 때는 Spark 세션을 시작하느라 수십 초가 더 걸립니다. 파라미터 셀(`base_date = "2026-11-13"`)은 고치지 않습니다. 전체 실행은 약 2–3분 걸리므로 기다리는 동안 2단계를 진행해도 됩니다.

예상 결과: 마지막 셀까지 오류 없이 끝나고 아래와 같은 내용이 차례로 출력됩니다. 01장 Copy job이 원천 스키마 이름을 그대로 써서 원천 테이블은 `am.ref_fund`처럼 보입니다. Map to destination을 바꿨다면 `dbo.ref_fund`처럼 다를 수 있으며, Notebook은 어느 쪽이든 찾습니다.

``` text
ref_issuer             am.ref_issuer                         10행
ref_security           am.ref_security                       12행
ref_fund               am.ref_fund                            3행
fa_fund_cash           am.fa_fund_cash                        3행
oms_holding            am.oms_holding                        21행
mkt_price              am.mkt_price                         120행
cmp_limit_rule         am.cmp_limit_rule                      4행
crd_issuer_rating      am.crd_issuer_rating                   8행
crd_credit_support     am.crd_credit_support                  3행
oms_rebalance_option   am.oms_rebalance_option                5행
V01 원천 적재: 통과
V02 키 중복: 통과
V03 코드 연결: 통과
V04 기준일 데이터: 통과
(검증 결과 4행 표)
gold.issuer                 10행
gold.security               12행
gold.fund                    3행
gold.holding                21행
gold.limit_rule              4행
gold.rebalance_option        5행
gold.price                 120행
ops.limit_check             35행
BDST01 실질 차주 Tailspin건설: 4.29% / 한도 3.00% → 초과 (2026-11-10부터, 해소 기한 2026-11-20)
BDST01 실질 차주 Wingtip건설: 4.65% / 한도 5.00% → 주의
MXBL01 실질 차주 Tailspin건설: 2.86% / 한도 3.00% → 주의
Graph model이 없어 새로 고침을 건너뜁니다.
```

`gold` 테이블의 행 수는 `issuer` 10, `security` 12, `fund` 3, `holding` 21, `limit_rule` 4, `rebalance_option` 5, `price` 120입니다. `ops.limit_check`는 보유 종목별 동일종목 판정 21행과 펀드별 실질 차주 합산 판정 14행을 합친 35행이고, 위 3행 외에는 모두 `정상`입니다. 실질 차주 행은 주식을 빼고 채무증권만 신용보강 제공자(없으면 발행사)별로 합칩니다. Graph는 03장에서 만들기 때문에 지금은 새로 고침을 건너뜁니다.

## 2. 파이프라인을 만들고 Copy job과 Notebook 이어 붙이기

Copy job은 복사만 합니다. 복사가 성공했을 때만 검증을 돌리고, 둘을 한 일정으로 실행하고, 실패한 단계를 찾으려면 두 작업을 파이프라인으로 엮습니다.

1.  본인 작업 영역에서 + New item을 누르고 `Pipeline`으로 검색해 Pipeline(한국어 UI: 파이프라인)을 선택합니다. Name에 `pl_am_ingest`를 입력하고 Create를 누릅니다.
2.  위쪽 Activities 탭에서 Copy job을 눌러 캔버스에 추가합니다. 보이지 않으면 오른쪽 …(더 보기)에서 찾습니다.
3.  Copy job 작업을 선택하고 아래 Settings 탭에서 아래처럼 설정합니다. Connection이 비어 있으면 파이프라인이 저장되지 않습니다.

    | 항목 | 설정 |
    |---|---|
    | Connection | 목록에서 Browse all(또는 More)을 누르고 Copy job을 고릅니다. Authentication kind는 Organizational account로 두고 본인 계정으로 로그인한 뒤 Connect를 누릅니다. |
    | Workspace / Copy job | 본인 작업 영역 / `cj_am_ingest` |

    이 Connection은 파이프라인이 작업 영역의 다른 항목(Copy job)을 실행할 권한을 주는 것으로, 01장의 PostgreSQL Connection과 다릅니다. PostgreSQL 접속 정보는 Copy job 안에 그대로 있습니다.

    <img src="../assets/screenshots/d02-copyjob-activity.png" width="704" alt="pl_am_ingest 캔버스에 빨간 상자로 표시한 Copy job 작업이 있고, 아래 Settings 탭에서 빨간 상자로 표시한 Connection에 Copy job 연결이 선택되어 있습니다. 그 아래 Workspace와 Copy job 항목이 선택되어 있고, 계정명과 작업 영역 이름은 가렸습니다." />

4.  캔버스의 빈 곳을 누르고 아래 Parameters 탭에서 + New를 누릅니다. Name `base_date`, Type String, Default value `2026-11-13`을 입력합니다.
5.  위쪽 Activities 탭에서 Notebook을 눌러 캔버스에 추가합니다.
6.  Copy job 작업에 마우스를 올리고, 오른쪽에 나오는 On success(초록 체크) 연결점을 Notebook 작업으로 끌어 놓습니다. 복사가 성공했을 때만 Notebook이 실행됩니다.
7.  Notebook 작업을 선택하고 아래 General 탭의 Name을 `validate_build_gold`로 바꿉니다. 실패했을 때 어느 작업인지 바로 알아볼 수 있게 이름을 붙입니다.
8.  Settings 탭에서 아래처럼 설정합니다.

    | 항목 | 설정 |
    |---|---|
    | Connection | 항목이 보이면 비워 둡니다. 실습에서는 파이프라인을 저장하고 실행한 본인 계정으로 실행합니다. |
    | Workspace / Notebook | 본인 작업 영역 / `01_ingest_validate` |
    | Base parameters | Notebook의 파라미터 셀에서 `base_date`, `refresh_graph`, `wait_for_graph`가 자동으로 채워집니다. 채워지지 않으면 + New로 `base_date`(String)를 추가합니다. |

9.  `base_date`의 Value 칸을 누르고 Add dynamic content(동적 콘텐츠 추가)를 엽니다. Parameters 아래 `base_date`를 누르면 식 칸에 `@pipeline().parameters.base_date`가 들어갑니다. OK를 누릅니다. `refresh_graph`와 `wait_for_graph`는 기본값 그대로 둡니다.
10.  도구 모음의 저장 아이콘으로 저장합니다.

예상 결과: 캔버스에 Copy job 작업 → `validate_build_gold` 순서로 초록 화살표가 이어져 있습니다. Notebook 이름은 바꾸지 않습니다. 파이프라인이 이 이름으로 Notebook을 찾습니다.

## 3. 파이프라인 실행과 결과 확인

1.  1단계의 Notebook 실행이 끝났는지 확인하고, Notebook 도구 모음의 Stop session / 세션 중지를 누릅니다. 파이프라인은 별도 세션으로 Notebook을 실행합니다.
2.  `pl_am_ingest`에서 Run을 누릅니다. Pipeline run 창에 `base_date`가 `2026-11-13`으로 채워져 있는지 확인하고 OK를 누릅니다.
3.  아래 Output 탭에서 Copy job 작업과 `validate_build_gold`가 차례로 Succeeded가 될 때까지 기다립니다. 보통 4–6분 걸립니다. 기다리는 동안 4단계의 일정 화면을 미리 열어 봐도 됩니다.
4.  `lh_am`을 열고 오른쪽 위 Lakehouse ▾를 SQL analytics endpoint로 바꿉니다. 도구 모음 맨 왼쪽의 Sync metadata from the Lakehouse 아이콘을 누릅니다. SQL analytics endpoint는 Lakehouse의 변경을 늦게 반영할 수 있어서, 누르지 않으면 새로 만든 테이블이 보이지 않을 수 있습니다.
5.  New SQL query를 누르고 아래 쿼리를 실행합니다.

    ``` sql
    SELECT run_time, base_date, check_id, check_name, passed, detail
    FROM ops.validation_log
    ORDER BY run_time DESC, check_id;

    SELECT fund_code, target_type, target_name, ROUND(weight_pct, 2) AS weight_pct, limit_pct, status, breach_since, cure_deadline
    FROM ops.limit_check
    WHERE status <> N'정상'
    ORDER BY status DESC, fund_code, target_name;
    ```

    결과 창 오른쪽 위의 Result 드롭다운에서 쿼리 1–2의 결과를 차례로 고릅니다.

확인할 결과: Result: 1은 8행입니다(1단계를 여러 번 실행했다면 그만큼 더 많습니다). 파이프라인 실행(위 4행)과 1단계 직접 실행(아래 4행)의 V01–V04가 모두 `passed` = True입니다. 검증 기록은 덮어쓰지 않고 실행할 때마다 쌓입니다. Result: 2는 3행입니다.

| fund_code | target_type | target_name | weight_pct | limit_pct | status | breach_since | cure_deadline |
|---|---|---|---|---|---|---|---|
| BDST01 | 실질 차주 | Tailspin건설 | 4.29 | 3.00 | 초과 | 2026-11-10 | 2026-11-20 |
| BDST01 | 실질 차주 | Wingtip건설 | 4.65 | 5.00 | 주의 | NULL | NULL |
| MXBL01 | 실질 차주 | Tailspin건설 | 2.86 | 3.00 | 주의 | NULL | NULL |

`breach_since`는 종가와 신용등급 이력으로 거슬러 계산한 초과 시작일입니다. 11월 10일(화)에 Tailspin건설의 등급이 BBB+로 내려가 한도가 5%에서 3%로 줄면서 BDST01이 초과가 되었습니다. 매주 금요일에만 수기로 점검했기 때문에 이 초과를 13일(금)에야 찾았습니다. 주의 2행도 확인합니다. BDST01의 Wingtip건설 4.65%에는 이름이 비슷한 Alpine제이차 PF-ABCP가 들어 있고, MXBL01의 Tailspin건설 2.86%에는 주식(Tailspin건설 보통주)이 빠져 있습니다. 다음 단계에서 매 영업일 점검하도록 일정을 겁니다.

## 4. 일정 실행 설정

1.  `pl_am_ingest`의 Home 탭에서 Schedule을 누르고 Add schedule을 누릅니다.
2.  아래처럼 설정하고 Save를 누릅니다.

    | 항목 | 설정 |
    |---|---|
    | 일정 종류 | Fixed schedule |
    | 반복 | 매주(Weekly), 월–금 |
    | 시간 | 18:30(장 마감 후 종가가 들어온 뒤) |
    | 시작·종료 | 시작은 오늘, 종료는 실습 마지막 날. 종료 날짜는 반드시 정해야 합니다. 오래 운영하려면 먼 미래로 둡니다. |
    | 표준 시간대 | (UTC+09:00) Seoul |
    | 매개 변수 | 항목이 보이면 `base_date`에 `2026-11-13`을 입력합니다. |

3.  일정 목록에 새 일정과 다음 실행 시각이 보이는지 확인합니다.
4.  같은 Schedule 화면의 Failure notifications에 본인 계정을 추가합니다. 일정으로 실행된 파이프라인이 실패하면 이메일이 옵니다. 직접 실행(Run)한 실패에는 메일이 가지 않습니다.
5.  실습 중에 자동 실행되지 않도록 방금 만든 일정의 토글을 끕니다. 07장에서 꺼져 있는지 다시 확인합니다.

예상 결과: 일정이 저장되고 꺼진 상태입니다. 파이프라인 하나에 일정을 최대 20개까지 둘 수 있고, 연필 아이콘으로 고치거나 지울 수 있습니다. 실습 데이터는 2026-11-13까지만 있어서 고정값을 넘겼습니다. 운영에서는 Notebook 작업의 `base_date` 값에 실행 날짜로 기준일을 계산하는 식(예: `@formatDateTime(convertFromUtc(pipeline().TriggerTime, 'Korea Standard Time'), 'yyyy-MM-dd')`)을 넣습니다.

## 5. 실패 주입과 진단

시세가 없는 날을 기준일로 넘겨 일부러 실패시킵니다. 2026-11-14는 토요일이라 종가가 없습니다.

1.  `pl_am_ingest`에서 Run을 누르고 Pipeline run 창의 `base_date`를 `2026-11-14`로 바꾼 뒤 OK를 누릅니다.
2.  Output 탭에서 결과를 봅니다.

    예상 결과: Copy job 작업은 Succeeded, `validate_build_gold`는 Failed이고 파이프라인 전체 상태도 Failed입니다.

3.  `validate_build_gold` 행에 마우스를 올리고 Error(오류) 아이콘을 누릅니다.

    확인할 결과: 오류 메시지 안에 아래 문구가 있습니다. 어느 작업이(`validate_build_gold`), 어느 검증에서(V04), 왜(기준일 종가 없음) 실패했는지가 한 번에 보입니다.

    ``` text
    [검증 실패] V04 기준일 데이터: 기준일 2026-11-14 종가가 없는 보유 종목 12개(SEC-1011 등) — ops.validation_log를 확인하세요.
    ```

4.  왼쪽 Monitor(모니터링 허브)를 열고 `pl_am_ingest`의 실패한 실행 이름을 누릅니다. 실행 상세 화면에서 파이프라인 다이어그램, 실행 ID, 오류, 작업별 실행 기록과 입력·출력을 볼 수 있습니다. 여러 사람이 운영할 때는 이 화면의 실행 ID로 같은 실행을 가리킵니다.
5.  3단계의 SQL analytics endpoint에서 아래 쿼리를 실행합니다.

    ``` sql
    SELECT TOP 4 run_time, base_date, check_id, passed, detail
    FROM ops.validation_log
    ORDER BY run_time DESC, check_id;

    SELECT DISTINCT base_date FROM gold.holding;
    ```

    확인할 결과: Result: 1의 최근 4행은 `base_date` `2026-11-14`이고, V01–V03은 True, V04만 False입니다. V04 행의 `detail`을 보면 세 펀드가 보유한 12종목 모두 토요일 종가가 없습니다.

    | check_id | passed | detail |
    |---|---|---|
    | V04 | False | 기준일 2026-11-14 종가가 없는 보유 종목 12개(SEC-1011 등) |

    Result: 2는 `2026-11-13` 한 행입니다. 검증에 실패하면 Gold를 덮어쓰지 않으므로 Ontology·Data agent는 계속 마지막으로 검증을 통과한 데이터를 봅니다.

6.  원인을 고쳐 다시 실행합니다. Run을 누르고 `base_date`를 `2026-11-13`으로 되돌려 실행합니다. 모니터링 허브의 Rerun(전체·실패한 작업부터·선택한 작업부터)은 원래 매개 변수를 그대로 쓰므로, 이번처럼 매개 변수가 원인일 때는 새로 실행합니다.

예상 결과: 파이프라인이 다시 Succeeded입니다. 03장 이후 실습은 기준일 2026-11-13 데이터로 진행합니다.

## 6. 이론: 운영할 때 더 챙길 것

| 주제 | 내용 |
|---|---|
| 실행 계정 | 실습에서는 본인 계정으로 실행했습니다. 운영에서는 담당자 퇴사·비밀번호 변경에 영향받지 않도록 Notebook 작업의 Connection에 작업 영역 ID(Workspace Identity)나 서비스 주체를 씁니다. 서비스 주체로 실행하면 Notebook 안의 Semantic Link 기능 일부가 제한되므로(이 Notebook의 Graph 새로 고침이 해당) 미리 시험합니다. |
| 재시도 | 작업의 General 탭에서 Retry, Retry interval, Timeout을 정합니다. 연결 수 초과 같은 일시 오류에는 Copy job 작업 재시도가 효과적이지만, 이번처럼 데이터가 원인인 검증 실패는 재시도해도 다시 실패합니다. |
| 실패 알림 | 일정 실행의 실패는 4단계의 Failure notifications로 메일을 받습니다. 그 밖에 작업 실패(On fail) 경로에 Teams·Outlook 작업을 붙여 메시지를 보내거나, 새 모니터링 허브(preview)의 Alerts에서 파이프라인 단위 알림을 만듭니다. |
| AI 진단 | 새 모니터링 허브(preview)에서 실패한 실행을 열고 Investigate를 누르면 운영 에이전트가 실행 로그를 분석해 실패한 작업과 예상 원인, 다음 조치를 알려 줍니다(preview). |
| 실행 기록 보관 | 작업 영역 모니터링을 켜면 파이프라인·작업 실행 로그가 Eventhouse에 쌓여 KQL로 실행 이력과 실패 추세를 분석할 수 있습니다. |

## 이 장의 완료 기준

`pl_am_ingest`가 Copy job 작업(`cj_am_ingest`) → `validate_build_gold` 순서로 이어져 있고 `base_date` 매개 변수를 넘깁니다. 기준일 2026-11-13 실행이 Succeeded이고, `ops.limit_check`에 초과 1행(BDST01의 실질 차주 Tailspin건설 4.29%, 2026-11-10부터, 해소 기한 2026-11-20)과 주의 2행(BDST01의 Wingtip건설 4.65%, MXBL01의 Tailspin건설 2.86%)이 있습니다. 2026-11-14 실행이 V04에서 실패한 기록이 `ops.validation_log`에 남았고, Gold 기준일은 2026-11-13 그대로입니다. 일정은 만들어 두었고 꺼져 있습니다.

## Troubleshooting

- 파이프라인이 저장되지 않으면 Copy job 작업의 Settings 탭에서 Connection이 비어 있지 않은지 확인합니다(2단계 3번).
- `[검증 실패] V01 원천 적재: … 테이블 없음`이면 01장 복사가 끝나지 않았거나 다른 Lakehouse에 적재된 것입니다. Notebook에 연결한 기본 Lakehouse가 `lh_am`인지도 확인합니다.
- `[검증 실패] V02 키 중복`이면 Copy job의 Write method가 Append인 상태로 두 번 이상 실행된 것입니다. `cj_am_ingest`를 열어 01장 3단계처럼 Write method를 Overwrite로 바꾸고 파이프라인을 다시 실행합니다.
- 기준일 2026-11-13으로 실행했는데 V04에서 실패하면 Pipeline run 창이나 Base parameters에 다른 날짜가 들어갔는지 확인합니다. 날짜는 `2026-11-13`처럼 하이픈을 넣어 씁니다.
- Notebook 작업이 Notebook을 찾지 못하면 Notebook 이름이 `01_ingest_validate`인지, Settings의 Workspace가 본인 작업 영역인지 확인합니다.
- Base parameters가 자동으로 채워지지 않으면 + New로 `base_date`(String)만 추가해도 됩니다. 나머지는 Notebook의 기본값이 쓰입니다.
- SQL analytics endpoint에서 `ops` 테이블이 보이지 않으면 Sync metadata from the Lakehouse를 누르고 1분쯤 뒤 다시 실행합니다.
- Notebook 실행 중 "this Fabric capacity is currently paused"가 보이면 관리자에게 알립니다.

## 공식 문서

- [파이프라인의 Copy job 작업과 Copy job 연결](https://learn.microsoft.com/en-us/fabric/data-factory/copy-job-activity)
- [Notebook 작업](https://learn.microsoft.com/en-us/fabric/data-factory/notebook-activity)
- [파이프라인 매개 변수](https://learn.microsoft.com/en-us/fabric/data-factory/parameters)
- [파이프라인 실행과 일정](https://learn.microsoft.com/en-us/fabric/data-factory/pipeline-runs)
- [파이프라인 실행 모니터링](https://learn.microsoft.com/en-us/fabric/data-factory/monitor-pipeline-runs)·[기존 모니터링 허브에서 실행 기록 확인과 재실행](https://learn.microsoft.com/en-us/fabric/data-factory/monitoring-hub-pipeline-runs)
- [파이프라인 실행 알림](https://learn.microsoft.com/en-us/fabric/data-factory/create-alerts-for-pipeline-runs)·[파이프라인용 운영 에이전트(preview)](https://learn.microsoft.com/en-us/fabric/data-factory/operations-agent-for-pipelines)

## 다음 단계

[03. Ontology와 Graph](03-ontology-graph.md)
