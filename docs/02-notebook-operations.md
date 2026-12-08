# 02. Notebook 검증과 파이프라인 운영

[목차](../README.md) \| 이전: [01. PostgreSQL 원천 연결과 Copy job 적재](01-postgresql-pipeline.md) \| 다음: [03. Ontology와 Graph](03-ontology-graph.md)

01장의 Copy job은 데이터를 옮기기만 했습니다. 이 장에서는 파이프라인을 만들어 그 Copy job 다음에 Notebook 작업을 이어 붙입니다. Notebook은 적재된 데이터를 검증하고, 통과하면 Ontology가 읽을 `gold` 테이블과 투자 한도 점검 결과를 만듭니다. 그다음 매 영업일 실행되게 일정을 걸고, 일부러 실패시켜 어디서 무엇이 잘못됐는지 진단합니다.

Notebook 직접 실행 → 파이프라인 만들고 이어 붙이기 → 파이프라인 실행 → 일정 설정 → 실패 진단 순서로 진행합니다. 실습 약 21분입니다.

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
2.  왼쪽 Explorer에서 Add data items → From OneLake catalog를 누릅니다. 목록에 `lh_am`이 두 줄 보입니다. 아이콘이 Lakehouse인 줄(보통 첫 줄)을 선택하고 Add를 누릅니다. 다른 한 줄은 같은 이름의 SQL analytics endpoint입니다.

    <img src="../assets/screenshots/d02-add-lakehouse.png" width="1000" alt="OneLake catalog 창. lh_am이 두 줄 있고, 빨간 상자로 표시한 Lakehouse 아이콘의 lh_am 첫 줄이 선택되어 있으며, 오른쪽 아래 Add 버튼도 빨간 상자로 표시했습니다. 소유자와 위치는 가렸습니다." />

3.  Data items 아래 OneLake에 `lh_am`이 생기고, 이름 옆에 핀 아이콘이 보이면 기본 Lakehouse로 연결된 것입니다. 처음 추가한 Lakehouse는 자동으로 기본이 됩니다. 핀 아이콘이 없으면 `lh_am` 옆 … → Set as default lakehouse를 누릅니다.

    <img src="../assets/screenshots/d02-default-lakehouse.png" width="334" alt="Notebook의 Explorer. 빨간 상자로 표시한 Add data items 버튼 아래 OneLake에 lh_am이 있고, 빨간 상자로 표시한 lh_am 이름 옆에 기본 Lakehouse를 뜻하는 핀 아이콘이 있습니다." />

4.  도구 모음의 Run all을 누릅니다. 처음 실행할 때는 Spark 세션을 시작하느라 수십 초가 더 걸립니다. 매개 변수 셀(`base_date = "2026-11-13"`)은 고치지 않습니다. 전체 실행은 약 2–3분 걸리므로 기다리는 동안 2단계를 진행해도 됩니다.

예상 결과: 마지막 셀까지 오류 없이 끝나고 아래 내용이 차례로 출력됩니다. 01장 Copy job이 원천 스키마 이름을 그대로 써서 원천 테이블은 `am.ref_fund`처럼 보입니다. Map to destination을 바꿨다면 `dbo.ref_fund`처럼 다를 수 있으며, Notebook은 어느 쪽이든 찾습니다.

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

Copy job은 복사만 합니다. 복사가 성공했을 때만 검증을 실행하고, 두 작업을 한 일정으로 돌리고, 실패한 단계를 찾으려면 두 작업을 파이프라인으로 엮어야 합니다.

1.  본인 작업 영역에서 + New item을 누르고 `Pipeline`으로 검색해 Pipeline(한국어 UI: 파이프라인)을 선택합니다. Name에 `pl_am_ingest`를 입력하고 Create를 누릅니다.
2.  위쪽 Activities 탭에서 Copy data ▾ → Add copy job activity를 눌러 캔버스에 Copy job 작업을 추가합니다.

    <img src="../assets/screenshots/d02-add-copyjob-activity.png" width="498" alt="파이프라인의 Activities 탭. 빨간 상자로 표시한 Copy data 메뉴를 펼치면 Use copy assistant, Add copy job activity, Add copy data activity가 있고, Add copy job activity를 빨간 상자로 표시했습니다." />

3.  Copy job 작업을 선택하고 화면 아래 Settings 탭에서 다음과 같이 설정합니다. Connection이 비어 있으면 파이프라인이 저장되지 않습니다.

    | 항목 | 설정 |
    |---|---|
    | Connection | 처음에는 목록에 No results found만 보입니다. Browse all을 누르고 Get data 창의 New sources에서 Copy job을 고릅니다. Connection은 Create new connection, Authentication kind는 Organizational account 그대로 두고 Sign in으로 본인 계정에 로그인한 뒤 Connect를 누릅니다. 이미 만든 연결이 있으면 목록에서 고릅니다. |
    | Workspace / Copy job | 본인 작업 영역 / `cj_am_ingest` |

    이 Connection은 파이프라인이 작업 영역의 다른 항목(Copy job)을 실행할 때 쓰는 것으로, 01장의 PostgreSQL Connection과는 별개입니다. PostgreSQL 접속 정보는 Copy job 안에 그대로 있습니다.

    <img src="../assets/screenshots/d02-copyjob-connection.png" width="1000" alt="Get data의 Connect data source 창. 왼쪽에 빨간 상자로 표시한 Copy job이 선택되어 있고, Connection은 Create new connection, Connection name은 CopyJob, Data gateway는 (none)입니다. 빨간 상자로 표시한 Authentication kind는 Organizational account이고, 그 아래 빨간 상자로 표시한 Sign in 버튼과 오른쪽 아래 Connect 버튼이 있습니다." />

    <img src="../assets/screenshots/d02-copyjob-activity.png" width="704" alt="pl_am_ingest 캔버스에 빨간 상자로 표시한 Copy job 작업이 있고, 아래 Settings 탭에서 빨간 상자로 표시한 Connection에 Copy job 연결이 선택되어 있습니다. 그 아래 Workspace와 Copy job 항목이 선택되어 있고, 계정명과 작업 영역 이름은 가렸습니다." />

4.  캔버스의 빈 곳을 누르고 아래 Parameters 탭에서 + New를 누릅니다. Name `base_date`, Type String, Default value `2026-11-13`을 입력합니다.
5.  위쪽 Activities 탭에서 Notebook을 눌러 캔버스에 추가합니다.
6.  Copy job 작업에 마우스를 올리고, 오른쪽에 나오는 On success(초록 체크) 연결점을 Notebook 작업으로 끌어 놓습니다. 복사가 성공했을 때만 Notebook이 실행됩니다.
7.  Notebook 작업을 선택하고 아래 General 탭의 Name을 `validate_build_gold`로 바꿉니다. 실패했을 때 어느 작업인지 바로 알아볼 수 있게 이름을 붙입니다.
8.  Settings 탭에서 아래처럼 설정합니다.

    | 항목 | 설정 |
    |---|---|
    | Connection | 필수 항목이 아니므로 Select… 그대로 둡니다. 실습에서는 파이프라인을 저장하고 실행한 본인 계정으로 Notebook이 실행됩니다. |
    | Workspace / Notebook | 본인 작업 영역 / `01_ingest_validate` |
    | Base parameters | 펼치면 Notebook의 매개 변수 셀에서 `base_date`(String, `2026-11-13`), `refresh_graph`·`wait_for_graph`(Bool, `true`)가 자동으로 채워져 있습니다. 채워지지 않으면 + New로 `base_date`(String)를 추가합니다. |

9.  `base_date`의 Value 칸을 누르고 칸 아래에 나오는 Add dynamic content [Alt+Shift+D]를 누릅니다. 오른쪽 Pipeline expression builder의 Parameters 탭에서 `base_date`를 누르면 식 칸에 `@pipeline().parameters.base_date`가 들어갑니다. OK를 누릅니다. `refresh_graph`와 `wait_for_graph`는 기본값 그대로 둡니다.
10.  도구 모음의 저장 아이콘으로 저장합니다.

예상 결과: 캔버스에 Copy job 작업 → `validate_build_gold` 순서로 초록 화살표가 이어져 있고, `base_date`의 Value가 `@pipeline().parameters.base_date`입니다. Notebook 이름은 바꾸지 않습니다. 파이프라인이 이 이름으로 Notebook을 찾습니다.

<img src="../assets/screenshots/d02-pipeline-notebook.png" width="660" alt="빨간 상자로 표시한 캔버스에서 Copy job 작업과 validate_build_gold Notebook 작업이 초록 화살표로 이어져 있습니다. 아래 Settings 탭에서 Notebook은 01_ingest_validate이고, Base parameters의 base_date Value가 빨간 상자로 표시한 @pipeline().parameters.base_date입니다. refresh_graph와 wait_for_graph는 Bool, true입니다. 작업 영역 이름은 가렸습니다." />

## 3. 파이프라인 실행과 결과 확인

1.  1단계의 Notebook 실행이 끝났는지 확인하고, Notebook 도구 모음에서 Standard session 오른쪽의 네모 아이콘(Stop session / 세션 중지)을 누릅니다. 파이프라인은 별도 세션에서 Notebook을 실행합니다.

    <img src="../assets/screenshots/d02-stop-session.png" width="658" alt="Notebook 도구 모음. Standard session 오른쪽에 빨간 상자로 표시한 네모 아이콘이 있고, 마우스를 올리면 빨간 상자로 표시한 Stop session 도움말이 나옵니다." />

2.  `pl_am_ingest`에서 Run을 누릅니다. Pipeline run 창에 `base_date`가 `2026-11-13`으로 채워져 있는지 확인하고 OK를 누릅니다.
3.  아래 Output 탭이 열리고 Pipeline status가 In progress로 바뀝니다. Copy job 작업은 처음에 Queued로 보이다가 실행되고, 끝나면 `validate_build_gold` 행이 추가됩니다. Pipeline status와 두 작업이 모두 Succeeded가 될 때까지 기다립니다. 보통 4–6분 걸리지만, 용량이 붐비면 Copy job이 Queued 상태로 수십 분 머물 수도 있습니다. Duration에는 대기 시간도 들어갑니다. 기다리는 동안 4단계의 일정 화면을 미리 열어 봐도 됩니다.

    <img src="../assets/screenshots/d02-pipeline-output.png" width="1000" alt="파이프라인 실행 중 화면. 빨간 상자로 표시한 Output 탭에 빨간 상자로 표시한 Pipeline status In progress가 보이고, 아래 작업 목록에 빨간 상자로 표시한 Copy job1 행이 Queued 상태입니다." />

4.  `lh_am`을 열고 오른쪽 위 Lakehouse ▾를 SQL analytics endpoint로 바꿉니다. 도구 모음 맨 왼쪽의 Sync metadata from the Lakehouse 아이콘을 누릅니다. SQL analytics endpoint는 Lakehouse의 변경을 늦게 반영할 수 있어서, 누르지 않으면 새로 만든 테이블이 보이지 않거나 The warehouse is empty가 보일 수 있습니다. 동기화가 끝나면 Explorer의 Schemas 아래에 `am`, `gold`, `ops` 스키마가 보입니다.

    <img src="../assets/screenshots/d02-sync-metadata.png" width="1000" alt="SQL analytics endpoint 도구 모음. 맨 왼쪽에 빨간 상자로 표시한 아이콘에 마우스를 올리면 빨간 상자로 표시한 Sync metadata from the Lakehouse 도움말이 나옵니다." />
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

확인할 결과: Result: 1은 8행입니다(1단계를 여러 번 실행했다면 그만큼 더 많습니다). 파이프라인 실행(위 4행)과 1단계 직접 실행(아래 4행)의 V01–V04가 모두 `passed` = 1(True)입니다. SQL 결과에서는 참·거짓이 1·0으로 보입니다. `run_time`은 UTC 기준입니다. 검증 기록은 덮어쓰지 않고 실행할 때마다 쌓입니다. Result: 2는 3행입니다.

| fund_code | target_type | target_name | weight_pct | limit_pct | status | breach_since | cure_deadline |
|---|---|---|---|---|---|---|---|
| BDST01 | 실질 차주 | Tailspin건설 | 4.29 | 3 | 초과 | 2026-11-10 | 2026-11-20 |
| BDST01 | 실질 차주 | Wingtip건설 | 4.65 | 5 | 주의 | NULL | NULL |
| MXBL01 | 실질 차주 | Tailspin건설 | 2.86 | 3 | 주의 | NULL | NULL |

`breach_since`는 종가와 신용등급 이력으로 거슬러 계산한 초과 시작일입니다. 11월 10일(화)에 Tailspin건설의 등급이 BBB+로 내려가 한도가 5%에서 3%로 줄면서 BDST01이 초과가 되었습니다. 매주 금요일에만 수기로 점검했기 때문에 이 초과를 13일(금)에야 찾았습니다. 주의 2행도 확인합니다. BDST01의 Wingtip건설 4.65%에는 이름이 비슷한 Alpine제이차 PF-ABCP가 들어 있고, MXBL01의 Tailspin건설 2.86%에는 주식(Tailspin건설 보통주)이 빠져 있습니다. 다음 단계에서 매 영업일 점검하도록 일정을 겁니다.

## 4. 일정 실행 설정

1.  `pl_am_ingest`의 Home 탭에서 Schedule을 누릅니다. 오른쪽에 Schedule 창이 열리면 Schedules 아래 Add schedule을 누릅니다.

    <img src="../assets/screenshots/d02-schedule-pane.png" width="880" alt="pl_am_ingest의 Schedule 창. 위쪽 Failure notifications에 빨간 상자로 표시한 이름 또는 이메일 입력 칸이 있고, 아래 Schedules에 빨간 상자로 표시한 Add schedule 버튼이 있습니다." />

2.  아래처럼 설정하고 Save를 누릅니다.

    | 항목 | 설정 |
    |---|---|
    | Controller | 비워 둡니다. |
    | Schedule type | Fixed |
    | Repeat / On days | Weekly / Monday–Friday |
    | Time of day | 06:30 PM(장 마감 후 종가가 들어온 뒤) |
    | Start date and time / End date and time | 시작은 오늘, 종료는 실습 마지막 날. 종료 날짜는 반드시 정해야 합니다. 오래 운영하려면 먼 미래로 둡니다. |
    | Time zone | (UTC+09:00) Seoul |
    | Parameters | `base_date`가 String, `2026-11-13`으로 채워져 있는지 확인합니다. |

    <img src="../assets/screenshots/d02-add-schedule.png" width="764" alt="pl_am_ingest의 Add schedule 화면. Schedule type은 Fixed, Repeat는 Weekly이고 On days는 Monday부터 Friday까지 선택되어 있습니다. Time of day는 06:30 PM, Start date and time은 12/07/2026, End date and time은 12/11/2026, Time zone은 (UTC+09:00) Seoul입니다. 아래 Parameters에 base_date, String, 2026-11-13이 있습니다." />

3.  Schedules 아래에 Every week (Monday, …, Friday) 일정이 Active로 보이고, Next update에 다음 실행까지 남은 시간이 보이는지 확인합니다.
4.  같은 Schedule 창 위쪽의 Failure notifications 칸에 본인 이름이나 이메일을 입력해 추가합니다. 일정으로 실행된 파이프라인이 실패하면 이메일이 옵니다. 직접 실행(Run)한 실패에는 메일이 가지 않습니다.
5.  실습 중에 자동 실행되지 않도록 방금 만든 일정의 Turn Off를 누릅니다. 상태가 Inactive로 바뀌고 버튼이 Turn On으로 바뀝니다. 07장에서 꺼져 있는지 다시 확인합니다.

    <img src="../assets/screenshots/d02-schedule-off.png" width="650" alt="Schedule 창. 빨간 상자로 표시한 Failure notifications 칸에 본인 계정이 추가되어 있고(이름은 가렸습니다), 아래 Every week (Monday, Tuesday, Wednesday, Thursday, Friday) 일정이 빨간 상자로 표시한 Inactive 상태입니다. 오른쪽 아래에 Edit와 빨간 상자로 표시한 Turn On 버튼이 있습니다." />

예상 결과: 일정이 저장되고 꺼진 상태입니다. 파이프라인 하나에 일정을 최대 20개까지 둘 수 있고, Edit로 고치거나 지울 수 있습니다. 실습 데이터는 2026-11-13까지만 있어서 고정값을 넘겼습니다. 운영에서는 Notebook 작업의 `base_date` 값에 실행 날짜로 기준일을 계산하는 식(예: `@formatDateTime(convertFromUtc(pipeline().TriggerTime, 'Korea Standard Time'), 'yyyy-MM-dd')`)을 넣습니다.

## 5. 실패 주입과 진단

시세가 없는 날을 기준일로 넘겨 일부러 실패시킵니다. 2026-11-14는 토요일이라 종가가 없습니다.

1.  `pl_am_ingest`에서 Run을 누르고 Pipeline run 창의 `base_date`를 `2026-11-14`로 바꾼 뒤 OK를 누릅니다.
2.  Output 탭에서 결과를 봅니다.

    예상 결과: Copy job 작업은 Succeeded, `validate_build_gold`는 Failed이고 파이프라인 전체 상태도 Failed입니다.

3.  `validate_build_gold` 행의 Failed 옆 말풍선 아이콘을 누릅니다. Error details 창이 열립니다. Error code는 2451, Failure type은 User configuration issue입니다.

    확인할 결과: 오류 메시지 안에 아래 문구가 있습니다. 어느 작업이(`validate_build_gold`), 어느 검증에서(V04), 왜(기준일 종가 없음) 실패했는지가 한 번에 보입니다.

    ``` text
    [검증 실패] V04 기준일 데이터: 기준일 2026-11-14 종가가 없는 보유 종목 12개(SEC-1011 등) — ops.validation_log를 확인하세요.
    ```

    <img src="../assets/screenshots/d02-error-details.png" width="1000" alt="파이프라인 Output 탭. validate_build_gold 행의 빨간 상자로 표시한 Failed 옆 아이콘을 눌러 Error details 창을 열었습니다. 빨간 상자로 표시한 Details에 [검증 실패] V04 기준일 데이터: 기준일 2026-11-14 종가가 없는 보유 종목 12개(SEC-1011 등) 문구가 있습니다. Copy job1 행은 Succeeded입니다." />

4.  왼쪽 Monitor를 엽니다. Monitoring의 Job runs에서 `pl_am_ingest`를 누르고 Last run details 탭을 봅니다. Error 칸에 같은 오류 메시지가, Summary에 상태·실행 시각·소요 시간이 보입니다. Run history 탭에서는 지난 실행을 모아 보고, Rerun으로 다시 실행할 수 있습니다. 여러 사람이 함께 운영할 때는 Output 탭의 Pipeline run ID로 어떤 실행인지 공유합니다. 이전 모니터링 화면이 열리면 실행 이름을 눌러 같은 내용을 볼 수 있습니다.

    <img src="../assets/screenshots/d02-monitor-job-runs.png" width="1000" alt="Monitor의 Job runs 화면. 빨간 상자로 표시한 Job runs 메뉴에서 빨간 상자로 표시한 pl_am_ingest를 고르고, 빨간 상자로 표시한 Last run details 탭을 열었습니다. 빨간 상자로 표시한 Error 칸에 validate_build_gold 실패와 V04 검증 실패 문구, Error code 2451이 있고, 아래 Summary에 Status Failed와 실행 시각이 있습니다." />
5.  3단계의 SQL analytics endpoint에서 아래 쿼리를 실행합니다.

    ``` sql
    SELECT TOP 4 run_time, base_date, check_id, passed, detail
    FROM ops.validation_log
    ORDER BY run_time DESC, check_id;

    SELECT DISTINCT base_date FROM gold.holding;
    ```

    확인할 결과: Result: 1의 최근 4행은 `base_date` `2026-11-14`이고, V01–V03은 1(True), V04만 0(False)입니다. V04 행의 `detail`을 보면 세 펀드가 보유한 12종목 모두 토요일 종가가 없습니다.

    | check_id | passed | detail |
    |---|---|---|
    | V04 | 0 | 기준일 2026-11-14 종가가 없는 보유 종목 12개(SEC-1011 등) |

    Result: 2는 `2026-11-13` 한 행입니다. 검증에 실패하면 Gold를 덮어쓰지 않으므로 Ontology·Data agent는 계속 마지막으로 검증을 통과한 데이터를 봅니다.

6.  원인을 고쳐 다시 실행합니다. Run을 누르고 `base_date`를 `2026-11-13`으로 되돌려 실행합니다. 모니터링 허브의 Rerun(전체·실패한 작업부터·선택한 작업부터)은 원래 매개 변수를 그대로 쓰므로, 이번처럼 매개 변수가 원인일 때는 새로 실행합니다.

예상 결과: 파이프라인이 다시 Succeeded입니다. 03장 이후 실습은 기준일 2026-11-13 데이터로 진행합니다.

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

## 다음 단계

[03. Ontology와 Graph](03-ontology-graph.md)
