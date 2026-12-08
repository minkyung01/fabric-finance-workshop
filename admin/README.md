# 관리자 준비 가이드

[목차](../README.md)

Workshop 환경을 준비하고 정리하는 관리자용 문서입니다. 참가자는 보지 않아도 됩니다. 참가자 계정은 `p011`부터 차례로 쓰고, Fabric 작업 영역은 `ws-pNNN` 형식입니다(`p011` → `ws-p011`). 원천 DB의 참가자 로그인도 같은 번호를 씁니다. 아래 명령은 `p011`–`p022` 범위를 예로 들었으니 실제 인원에 맞게 범위만 바꿉니다.

원천 DB는 [PostgreSQL 원천 DB 준비](postgres/README.md)를, 가상 데이터 구조와 정답은 [데이터 설계](data-design.md)를 봅니다. Contoso 자산운용과 펀드·종목·발행사·신용평가사·신용등급·인물·수치는 모두 가상입니다. 동일종목 한도는 교육용으로 단순화했고, 실질 차주 합산 한도·등급별 한도·해소 기한은 Contoso 내부 신용 한도(가상)입니다. 교육용 가정이며 실제 규정 해석이나 컴플라이언스 판단을 대신하지 않습니다.

## 준비 일정

| 시점 | 할 일 |
|---|---|
| 1주 전 | Fabric 용량 준비, [테넌트 설정](#1-테넌트-설정), 참가자 계정과 라이선스, M365 Copilot·Teams 정책 확인, [원천 DB](#2-원천-db-준비) 서버 생성과 가상 데이터 적재 |
| 3일 전 | [참가자 작업 영역 일괄 준비](#3-참가자-작업-영역-일괄-준비), 원천 DB 참가자 로그인 생성 |
| 1–2일 전 | 관리자 작업 영역에서 00–07장 리허설, 06장 시연용 [Fabric app 대시보드](../apps/limit-dashboard/README.md) 배포, [사전 점검 체크리스트](#4-사전-점검-체크리스트) 확인, 리허설 뒤 [초기화](#6-반복-실습과-초기화) |
| 당일 | Fabric 용량이 Active인지, PostgreSQL 서버가 실행 중인지 확인. 원천 DB 접속 정보는 참가자마다 따로 전달 |

## 준비할 리소스

| 리소스 | 값 |
|---|---|
| Fabric 용량 | 유료 F SKU. F8 이상을 권장하고 최소 F2입니다. 공식 문서는 Operations agent를 평가판(Trial) 용량, East US 지역, 고객 관리형 키(CMK)를 쓰는 작업 영역에서 쓸 수 없다고 안내합니다. 리허설(Korea Central 평가판 용량)에서는 Operations agent 만들기, 지식·액션 추가까지 됐지만 Start 뒤 감시·알림은 Teams가 없어 확인하지 못했으므로 본 실습은 유료 F SKU로 진행합니다. Spark는 1 CU당 2 vCore를 쓰므로 F2는 4 vCore(버스트 20), F8은 16 vCore(버스트 48)입니다. 한도를 넘으면 Notebook 실행이 HTTP 430 오류로 거절되므로, 참가자가 동시에 실행해도 여유가 있는지 리허설 때 Capacity Metrics 앱으로 확인합니다. |
| 참가자 계정 | `p011`부터 참가자 수만큼 실습 테넌트에 미리 만듭니다(예: `p011@contoso.com`). 아래 스크립트는 계정을 만들지 않습니다. |
| 라이선스 | F SKU 용량의 작업 영역에서는 Fabric(무료) 라이선스로 충분합니다. Power BI 항목을 쓰지 않으므로 Pro가 필요 없습니다. 04장의 M365 Copilot에는 사용하는 사람마다 Microsoft Copilot 라이선스나 Office 365 상업용 구독 사용자 라이선스가 필요합니다. 05장은 Teams를 씁니다. Microsoft Fabric (Free)만 있는 계정에는 Copilot과 Teams가 모두 없습니다. Microsoft 365 관리 센터의 결제 > 서비스 구매에서 Teams가 포함된 Microsoft 365 요금제 체험판을 추가하면 Copilot Chat과 Teams를 쓸 수 있습니다. 다만 Microsoft 365 Copilot 라이선스가 없는 사용자는 조직 데이터를 쓰는 에이전트를 종량제로만 쓸 수 있고, 이 기능은 기본으로 꺼져 있어 Copilot Studio 청구 정책을 연결해야 합니다([Copilot Chat 에이전트 관리](https://learn.microsoft.com/en-us/copilot/manage/manage-agents-copilot-chat)). 라이선스를 준비하지 못하면 04장 5단계는 강사 시연이나 화면 캡처로 대신하고, 참가자는 Fabric의 Data agent 테스트 채팅까지 진행합니다. Teams도 없으면 05장 6–7단계의 Teams 제안·승인을 강사 시연으로 대신하고, 참가자는 `nb_apply_decision`을 기본 매개 변수(`LIM-BDST01-20261113`, `OPT-S4`)로 직접 실행해 8단계부터 확인합니다([05장 Troubleshooting](../docs/05-operations-agent.md#troubleshooting)). 체험판을 시작할 때 본인 확인용 카드를 등록해야 하는데, 리허설 테넌트에서는 청구지 국가가 테넌트의 결제 계정 국가(미국)로 잠겨 있어 한국 카드로 등록하지 못했습니다. 실습 테넌트를 고를 때 결제 계정 국가를 확인합니다. |
| 작업 영역 | 참가자마다 `ws-pNNN` 1개. 참가자에게 Contributor 역할을 줍니다. |
| 미리 넣는 항목 | Notebook 4개(`01_ingest_validate`, `02_answers`, `03_risk_event`, `nb_apply_decision`, Lakehouse 연결 없음). Lakehouse `lh_am`, 파이프라인, Eventhouse `eh_am`, Ontology, Data agent, Operations agent는 참가자가 만듭니다. |
| 원천 DB | Azure Database for PostgreSQL 유연한 서버 1대, 데이터베이스 `contoso_am`. General Purpose `Standard_D2ds_v5`. [PostgreSQL 원천 DB 준비](postgres/README.md) |
| Teams | 05장의 승인 카드는 Teams 앱 Fabric Operations Agent로 옵니다. Teams 관리 센터의 앱 정책이 이 앱을 막지 않는지 확인합니다. |
| 네트워크 | 참가자 PC는 브라우저로 Fabric, M365 Copilot, Teams에만 접속합니다. 원천 DB에는 Fabric이 클라우드에서 연결하므로 참가자 PC에서 PostgreSQL 포트(5432)를 열 필요가 없습니다. 외부 실습 테넌트를 쓰면 참가자 회사 네트워크가 외부 테넌트 로그인을 막지 않는지 미리 확인합니다. |
| 강사 PC(06장 시연) | Node.js 22.13 이상과 npm, 공용 npm 레지스트리 접속. 관리자 작업 영역에 Contributor 이상인 강사 계정으로 Fabric app 대시보드를 배포합니다([Fabric app 한도 대시보드](../apps/limit-dashboard/README.md)). 참가자 PC에는 필요 없습니다. |

## 1. 테넌트 설정

Fabric 관리 포털(Admin portal) → Tenant settings에서 아래 설정을 켭니다. 바꾼 설정이 반영되기까지 최대 1시간이 걸리므로 리허설 전에 켜 둡니다. 실습 계정에만 허용하려면 Specific security groups에 실습용 보안 그룹을 지정합니다.

| 설정 | 쓰는 장 | 비고 |
|---|---|---|
| Users can create Fabric items | 전체 | Lakehouse, 파이프라인, Eventhouse, Ontology, Data agent, Operations agent 등 Fabric 항목 생성 |
| Users can create ontology (preview) items | 03 | Ontology 생성. Graph는 테넌트 설정이 따로 없고, F2 이상 용량(또는 Trial)이 지원 지역에 있으면 됩니다(Korea Central 지원). |
| Users can use Copilot and other features powered by Azure OpenAI | 03–05 | Ontology agent, Data agent, Operations agent가 씁니다. 테넌트와 용량 두 수준에서 모두 허용되어야 합니다. |
| Capacities can be designated as Fabric Copilot capacities | 04 | 용량 관리자가 용량을 Copilot 용량으로 지정할 수 있게 합니다. Data agent가 씁니다. |
| Data sent to Azure OpenAI can be processed outside your capacity's geographic region, compliance boundary, or national cloud instance | 03–05 | 용량이 미국·EU 데이터 경계 밖(예: Korea Central)이면 필요합니다. |
| Data sent to Azure OpenAI can be stored outside your capacity's geographic region, compliance boundary, or national cloud instance | 04–05 | 용량이 미국·EU 데이터 경계 밖이면 필요합니다. Data agent의 대화 기록 저장에 씁니다. |
| Enable Fabric App Items (preview) | 06 | 강사가 시연용 Fabric app 대시보드를 관리자 작업 영역에 배포할 때 켭니다. 참가자는 앱을 만들지 않으므로 강사 계정이 속한 보안 그룹에만 허용해도 됩니다. |

Operations agent는 테넌트 설정 목록에 만들기 전용 설정이 따로 없습니다. 목록에 있는 Enable sending Operations Agents observability data to Agent 365 (preview)와 Insights for operations agents (preview)는 관찰·분석 기능이며 이 실습에서는 쓰지 않습니다. 위 Copilot·Azure OpenAI 설정을 켠 뒤 리허설 때 + New item에 Operations agent가 보이는지 확인합니다(실제 환경에서 미검증).

M365 Copilot과 Teams도 확인합니다. 04장에서 Also publish to Microsoft Copilot을 켜고 게시한 `da_am`을 M365 Copilot에서 쓰려면 Microsoft 365 관리 센터에서 Copilot 에이전트(확장)가 허용되어 있어야 합니다. 게시한 에이전트에 관리자 승인이 필요한지는 아직 확인하지 못했으므로, 리허설 때 실습 계정으로 게시해 M365 Copilot에 보이는지 확인합니다. 05장은 Teams 앱 Fabric Operations Agent를 씁니다.

공식 문서:

- [Ontology 테넌트 설정](https://learn.microsoft.com/en-us/fabric/iq/ontology/overview-tenant-settings)
- [Data agent 테넌트 설정](https://learn.microsoft.com/en-us/fabric/data-science/data-agent-tenant-settings)
- [Data agent를 M365 Copilot에서 쓰기](https://learn.microsoft.com/en-us/fabric/data-science/data-agent-microsoft-365-copilot)
- [Operations agent 요구 사항](https://learn.microsoft.com/en-us/fabric/real-time-intelligence/operations-agent#prerequisites)과 [제한 사항](https://learn.microsoft.com/en-us/fabric/real-time-intelligence/operations-agent-limitations)
- [Fabric apps 개요](https://learn.microsoft.com/en-us/fabric/apps/overview)
- [테넌트 설정 목록](https://learn.microsoft.com/en-us/fabric/admin/tenant-settings-index)
- [Graph 지원 지역](https://learn.microsoft.com/en-us/fabric/graph/overview#region-availability)
- [Fabric 라이선스](https://learn.microsoft.com/en-us/fabric/enterprise/licenses)
- [M365 Copilot 에이전트 관리](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/manage-copilot-agents-integrated-apps)

## 2. 원천 DB 준비

01장의 외부 원천은 관리자가 만든 Azure Database for PostgreSQL 유연한 서버 1대(데이터베이스 `contoso_am`)를 참가자 전원이 함께 씁니다. 명령은 [PostgreSQL 원천 DB 준비](postgres/README.md)를 따르고, 요점은 아래와 같습니다.

- 미러링은 서버 하나를 Fabric에 한 번만 미러링할 수 있고 Burstable 등급을 지원하지 않습니다. OneLake 바로가기는 PostgreSQL을 직접 가리키지 않습니다. 그래서 참가자마다 Connection을 만들고 Copy job으로 읽습니다.
- 크기는 연결 수로 고릅니다. 참가자 한 명의 Copy job이 테이블 10개를 동시에 읽을 수 있으므로, `Standard_D2ds_v5`(사용자 연결 844개) 하나로 참가자 수와 관계없이 충분합니다.
- 방화벽은 Azure 서비스 허용(`0.0.0.0`)과 관리자 IP입니다. Fabric 파이프라인이 이 규칙으로 접속되는지는 아직 검증하지 못했으므로 [접속 리허설](postgres/README.md#4-참가자-권한과-fabric-접속-확인)로 확인합니다.
- 참가자 번호와 같은 이름의 읽기 전용 로그인을 만듭니다. `admin/postgres/out/participant-logins.csv`의 접속 정보는 참가자마다 따로 전달하고, 화면 공유나 단체 채팅에 올리지 않습니다.

    ``` text
    python admin/postgres/create_logins.py --participants p011-p022 --server fabric-handson-psql
    ```

- 리허설 때 참가자 로그인 하나로 관리자 작업 영역에서 01장의 Connection 생성과 Copy 실행까지 해 봅니다.
- 중지한 서버는 7일이 지나면 자동으로 다시 시작됩니다. 실습 전날 서버가 실행 중인지 확인합니다.

## 3. 참가자 작업 영역 일괄 준비

`admin/provision.py`는 참가자마다 작업 영역 `ws-pNNN`을 만들어 용량에 할당하고, 참가자 계정에 역할을 준 뒤 Notebook 4개를 넣습니다. Eventhouse `eh_am`은 참가자가 05장 1단계에서 직접 만듭니다(`--with-eventhouse`를 주면 미리 만듭니다). 이미 있는 작업 영역과 항목은 그대로 두므로 여러 번 실행해도 됩니다. 계정을 만들거나 작업 영역 이름을 바꾸지 않고, 이미 있는 작업 영역의 용량도 바꾸지 않습니다. Python 3과 Azure CLI(`az`)만 있으면 되고 추가 패키지는 필요 없습니다. 실행하는 계정은 그 용량에 작업 영역을 할당할 수 있어야 합니다(용량 관리자 또는 용량 기여자).

1.  관리자 계정으로 Azure CLI에 로그인합니다.

    ``` text
    az login --tenant <실습 테넌트 ID 또는 도메인>
    ```

2.  용량 ID를 확인합니다. 결과에서 사용할 용량의 `id`를 복사합니다.

    ``` text
    az rest --method get --url https://api.fabric.microsoft.com/v1/capacities --resource https://api.fabric.microsoft.com
    ```

3.  참가자 번호와 계정을 적은 `users.csv`를 만듭니다. 계정은 미리 만들어 둔 것이어야 합니다.

    ``` text
    participant,upn
    p011,p011@contoso.com
    p012,p012@contoso.com
    ```

4.  `--dry-run`으로 무엇을 만들지 먼저 확인합니다. 이때는 아무것도 만들거나 바꾸지 않습니다.

    ``` text
    python admin/provision.py --capacity <용량 ID> --participants p011-p022 --users users.csv --dry-run
    ```

    예상 결과: 새로 만들 작업 영역마다 아래처럼 출력됩니다.

    ``` text
    p011: ws-p011
      [dry-run] create workspace
      [dry-run] import notebook 01_ingest_validate (unbound)
      [dry-run] import notebook 02_answers (unbound)
      [dry-run] import notebook 03_risk_event (unbound)
      [dry-run] import notebook nb_apply_decision (unbound)
    ```

5.  `--dry-run`을 빼고 실행합니다.

    ``` text
    python admin/provision.py --capacity <용량 ID> --participants p011-p022 --users users.csv
    ```

    확인할 결과: 참가자마다 아래처럼 출력됩니다. 다시 실행하면 `workspace exists`가 보이고, 이미 있는 Notebook과 역할은 건너뜁니다.

    ``` text
    p011: ws-p011
      create workspace
      assign Contributor to p011@contoso.com
      import notebook 01_ingest_validate
      import notebook 02_answers
      import notebook 03_risk_event
      import notebook nb_apply_decision
    ```

| 옵션 | 쓰는 때 |
|---|---|
| `--update-notebooks` | `notebooks/`의 Notebook을 고친 뒤 이미 넣은 Notebook을 덮어쓸 때. 참가자가 고친 셀, 출력, Lakehouse 연결이 모두 초기화되므로 실습 중에는 쓰지 않습니다. |
| `--copy-ontology-from ws-p011` | 03장을 시간 안에 끝내지 못한 참가자에게 검토된 `ont_am`을 복사할 때. 원본 작업 영역에는 `ont_am`과 `lh_am`이, 대상 작업 영역에는 02장까지 끝낸 `lh_am`이 있어야 합니다. 대상에 `ont_am`이 이미 있으면 덮어쓰지 않습니다. Graph는 복사되지 않으므로 참가자는 03장 6단계(Graph에 적재)부터 진행합니다. 실제 Fabric에서 검증하지 못한 기능이니 리허설 때 한 번 확인합니다. |
| `--with-eventhouse` | Eventhouse `eh_am`(같은 이름의 KQL Database 포함)을 미리 만들 때. 05장 시간이 부족할 때만 씁니다. 기본값은 참가자가 05장 1단계에서 직접 만드는 것입니다. |
| `--role` | 참가자에게 줄 역할. 기본값 Contributor로 충분합니다. 05장의 `.create-merge`에 Contributor 이상이 필요합니다. |
| `--prefix` | 작업 영역 이름 접두사. 기본값은 `ws-`입니다(`--prefix custom-` → `custom-p011`). |
| `--tenant` | 액세스 토큰을 받을 테넌트가 로그인한 기본 테넌트와 다를 때 |

Ontology 복사 예시입니다. 원본은 강사가 03장을 끝낸 작업 영역입니다.

``` text
python admin/provision.py --capacity <용량 ID> --participants p012-p013 --copy-ontology-from ws-p011
```

스크립트를 쓸 수 없으면 작업 영역마다 직접 준비합니다.

1.  작업 영역 `ws-pNNN`을 만들고 Workspace settings에서 Fabric 용량을 지정한 뒤, Manage access에서 참가자 계정에 Contributor 역할을 줍니다.
2.  Import → Notebook → From this computer로 `notebooks/` 폴더의 ipynb 4개를 가져옵니다. 이름을 바꾸지 않고 Lakehouse도 연결하지 않습니다. Eventhouse `eh_am`은 참가자가 05장에서 만드므로 준비하지 않습니다.

Notebook 원본은 `notebooks/src/`에 있습니다. 원본을 고치면 `python tools/build_notebooks.py`로 ipynb를 다시 만들고, 실습 전이면 `--update-notebooks`로 다시 넣습니다.

## 4. 사전 점검 체크리스트

리허설 때 장마다 아래 값이 나오는지 확인합니다. 값은 `python admin/postgres/build_sql.py --expected`와 Notebook 로컬 실행으로 계산한 것이며, 기준일은 2026-11-13입니다. 로컬 확인은 계산과 교재의 일관성만 보장하므로 실제 Fabric 리허설을 대신하지 않습니다.

| 장 | 확인할 값 |
|---|---|
| 01 | `cj_am_ingest` 실행이 Succeeded. `lh_am`의 Tables(`am` 스키마)에 10개 테이블: `ref_issuer` 10, `ref_security` 12, `ref_fund` 3, `fa_fund_cash` 3, `oms_holding` 21, `mkt_price` 120, `cmp_limit_rule` 4, `crd_issuer_rating` 8, `crd_credit_support` 3, `oms_rebalance_option` 5행 |
| 02 | 검증 V01–V04 통과. `gold` 7개 테이블: `issuer` 10, `security` 12, `fund` 3, `holding` 21, `limit_rule` 4, `rebalance_option` 5, `price` 120행. `ops.limit_check` 35행(종목 21행, 실질 차주 14행) 중 정상이 아닌 3행: BDST01 실질 차주 Tailspin건설 4.29% / 한도 3.00% 초과(2026-11-10부터, 해소 기한 2026-11-20), BDST01 실질 차주 Wingtip건설 4.65% / 한도 5.00% 주의, MXBL01 실질 차주 Tailspin건설 2.86% / 한도 3.00% 주의. Graph가 없으면 `Graph model이 없어 새로 고침을 건너뜁니다.`. 직접 실행과 파이프라인 실행을 한 번씩 한 뒤 `ops.validation_log` 8행 |
| 02(실패 주입) | `base_date` 2026-11-14 실행은 Copy가 Succeeded, `validate_build_gold`가 Failed이고 오류에 `[검증 실패] V04 기준일 데이터: 기준일 2026-11-14 종가가 없는 보유 종목 12개(SEC-1011 등)`. Gold는 2026-11-13 그대로이고, 2026-11-13으로 다시 실행하면 성공. 일정은 만든 뒤 꺼 둠 |
| 03 | 엔터티 형식 6개, 관계 형식 6개(Security → Issuer는 `Security_issuedBy_Issuer` 12개와 `Security_guaranteedBy_Issuer` 3개), Rules에 업무 규칙(실질 차주 정의, 주식 제외, 등급별 한도, 주의 90%, 해소 기한 10일, 동일종목 10%). Graph model `ont_am_graph_…`, 노드 55개·에지 67개(`Fund_has_Holding`이 빠지면 46개). GQL 쿼리 1은 3행(SEC-8011 1.9012, SEC-8031 1.45, SEC-3012 0.9347), 쿼리 2는 3행(BDST01 약 4.29, MXBL01 약 2.86, BDCP01 약 2.17). Alpine제이차 PF-ABCP는 쿼리 1에 나오지 않음 |
| 04 | `da_am`의 답이 `02_answers`의 정답과 같음. Q1: QZ5301000558 = BDST01, QZ6700811017 = Alpine제일차 PF-ABCP(SEC-8011), 76,300(액면 1만 원 단위), 760,434,794원(1.90%), 발행사 Alpine제일차(SPC), 실질 차주 Tailspin건설(채무인수 약정). Q2: BDST01 Tailspin건설 4.29% 초과, BDST01 Wingtip건설 4.65% 주의, MXBL01 Tailspin건설 2.86% 주의. Q3: Alpine제이차 PF-ABCP 2.40%는 실질 차주가 Wingtip건설이라 Tailspin건설 한도에 들어가지 않음. Q4: Tailspin건설 보통주 1.38%는 실질 차주 합산에서 빠지므로 MXBL01은 2.86% 주의이고 초과가 아님(주식을 더한 4.24%는 한도와 비교하는 값이 아님). Q5: BDST01 4.29% 초과, MXBL01 2.86% 주의, BDCP01 2.17%, BDST01 기여 종목 Alpine제일차 PF-ABCP 1.90%, Alpine제삼차 PF-ABSTB 1.45%, Tailspin건설 제7회 무보증사채 0.93%. Q6: OPT-S4, 3,480,000원, 2026-11-18 완료(기한 11-20), 결과 4.29% → 2.84%. S1(0원)은 기한을 못 맞추고 S2(961,000원)와 S3(1,869,000원)는 해소하지 못함. M365 Copilot에서도 같은 답 |
| 05(제안) | `ops.option_eval` 5행, 실행 가능한 안의 순위 S4 1, S5 2. `ops.risk_event` 1행: `LIM-BDST01-20261113` open, OPT-S4. KQL `LimitRiskEvent`에 open 1행(`exposure_pct` 4.29, `limit_pct` 3.0, OPT-S4, 3480000, `expected_exposure_pct` 2.84). `03_risk_event` 실행 5–10분 뒤 Teams 카드 도착 |
| 05(승인 후) | `nb_apply_decision` 3–5분. `Contoso 단기채권 펀드 실질 차주 Tailspin건설: 2.84% / 한도 3.00% → 주의`, `Alpine제삼차 PF-ABSTB: 남은 수량 0(액면 1만 원 단위)`, 이벤트 resolved. KQL에 open·approved·resolved 3행(`exposure_pct` 4.29, 4.29, 2.84). `ops.trade_log` 1행: `TRD-LIM-BDST01-20261113`, OPT-S4, SEC-8031, 58,400(액면 1만 원 단위), 3,480,000원, approved_by `<에이전트를 만든 사람> (Teams 승인)`, source `Operations agent`. `gold.holding` 20행, `ops.limit_check` 34행, 주의 3행(BDST01 Wingtip건설 4.65, MXBL01 Tailspin건설 2.86, BDST01 Tailspin건설 2.84). BDST01 자산총액 39,997,380,505원 → 39,993,900,505원, 현금·기타 27,980,199,594원 → 28,556,700,506원 |
| 06(시연) | 관리자 작업 영역의 Fabric app 대시보드가 열림. 05장 승인 뒤: 기준일 2026-11-13, 점검 대상 34건, 초과 0건, 주의 3건, 이벤트 `LIM-BDST01-20261113` 해소됨. 승인 전(초기화 뒤): 35건, 초과 1건(BDST01 Tailspin건설 4.29% / 3.00%, 해소 기한 2026-11-20), 주의 2건, 이벤트 열림. 리밸런싱안은 두 경우 모두 OPT-S4 추천(3,480,000원), OPT-S5 가능(7,604,000원). 작업 영역 구성원이 아니고 앱 실행 권한(Run and interact)만 받은 계정으로 열어도 데이터가 보임 |
| 07 | 다시 물은 답 중 Q2·Q5·Q6이 바뀜. Q2 주의 3건(BDST01 Wingtip건설 4.65%, MXBL01 Tailspin건설 2.86%, BDST01 Tailspin건설 2.84%). Q5 `MXBL01 2.86% 주의, BDST01 2.84% 주의, BDCP01 2.17%`. Q6 `BDST01: 한도 초과가 없어 리밸런싱이 필요 없음`. Graph 새로 고침 뒤 GQL 쿼리 2의 BDST01 약 2.84 |

리허설에서 함께 정해 둘 운영 기준입니다.

| 항목 | 사전 확인과 운영 시 기준 |
|---|---|
| Copy job | 참가자 로그인으로 Connection 생성과 10개 테이블 Copy가 성공하는지 확인합니다. 연결 수 초과 오류가 나면 1–2분 뒤 다시 실행하게 안내합니다. |
| Ontology agent | 에이전트가 만든 초안은 실행마다 조금씩 다를 수 있습니다. 시간 안에 끝내지 못한 참가자는 `--copy-ontology-from`으로 검토된 `ont_am`을 복사해 03장 6단계부터 진행하게 합니다. |
| Graph | 새로 고침이 Cancelled나 Failed이면 Graph는 이전 데이터를 보여 줍니다. 02장을 다시 실행한 뒤 GQL 결과가 바뀌지 않으면 Graph model의 새로 고침 기록을 확인합니다. |
| Data agent | runtime 선택 화면과 게시(Publish)에 걸리는 시간, Agent Store 게시 뒤 M365 Copilot에 보이기까지 걸리는 시간을 기록해 둡니다. |
| Operations agent | 지침(Instructions)은 영어만 지원합니다. 규칙은 `open` 상태 행에 반응하고 첫 카드는 `03_risk_event` 실행 5–10분 뒤 옵니다. 에이전트는 만든 사람의 위임 권한으로 실행되고, 제안한 작업은 3일이 지나면 만료됩니다. |
| 승인 증빙 | `ops.trade_log`의 `approved_by`에는 에이전트를 만든 사람(액션을 실행한 계정)이 기록됩니다. Teams에서 실제로 승인한 사람은 Operations agent의 활동 기록과 감사 로그로 확인합니다. |
| SQL 분석 엔드포인트 | Notebook이 방금 쓴 값이 SQL 쿼리나 Data agent 답에 늦게 보이면 SQL 분석 엔드포인트의 메타데이터 동기화가 끝났는지 확인합니다. |
| Teams 채팅 | 반복 실습으로 같은 채팅에 카드가 여러 장 쌓이면 맨 아래의 `oa_am` 카드를 씁니다. |

## 5. 실제 환경에서 확인하지 못한 항목

이 교재는 아직 실제 Fabric에서 끝까지 실행해 보지 않았습니다. 리허설 때 아래 항목을 확인하고, 화면 이름이나 결과가 다르면 교재를 고칩니다.

| 장 | 확인할 것 |
|---|---|
| 01 | `date`·`timestamp` 열의 변환 형식(02장 Notebook 실행으로 확인) |
| 03 | Ontology agent가 만든 `Fund_has_Holding`이 Graph에 적재되지 않는 원인(리허설에서 Edges 5개로 이 관계만 빠짐. GQL은 이 관계 없이 `Holding`에서 시작하도록 바꿈), Graph 새로 고침 API(refreshGraph), preview 표기 |
| 04 | Preview runtime 선택 목록의 항목 이름, Data agent가 Ontology 규칙을 읽는지, Graph 새로 고침 전의 답, Microsoft Copilot에 게시한 에이전트의 관리자 승인 필요 여부, M365 Copilot 에이전트 목록 표시, Microsoft 365 Copilot 라이선스 없이 Office 365 상업용 구독(Copilot Chat)만 있는 계정에서 `da_am`을 쓸 수 있는지와 그때 종량제 과금이 생기는지 |
| 05 | Operations agent 전용 테넌트 설정이 있는지, 만들기 메뉴 이름, 플레이북·규칙 이름, Teams 카드 문구와 버튼, `approved_by` 값, 중첩 실행(`notebook.run`)에 걸리는 시간, `.set-or-append` 동작, `notebook.run`의 bool 매개 변수, 승인 전 `03_risk_event`를 다시 실행해 같은 `event_id`의 `open` 행이 늘 때 제안이 반복되는지, `resolved` 뒤 같은 `event_id`로 새 `open`이 쌓일 때 다시 알림이 오는지 |
| 06 | Fabric app: 스키마를 쓰는 `lh_am`에 커넥터를 추가할 때 `metadata.json`에 `ops` 테이블이 잡히는지, `date`·`timestamp` 열의 형식, `rayfin up`으로 App 항목이 만들어지는지, 앱 실행 권한만 받은 사용자에게 데이터가 보이는지([대시보드 가이드](../apps/limit-dashboard/README.md#실제-fabric에서-확인하지-못한-것)). 엔터프라이즈 배포 구조: App 항목을 Git 연동·배포 파이프라인으로 옮긴 뒤 커넥터가 대상 단계의 `lh_am`을 가리키는지, 서비스 주체로 CI에서 배포할 수 있는지([배포 구조](../docs/06-fabric-app-dashboard.md#엔터프라이즈-환경에서-fabric-app을-배포하는-구조)) |
| 관리자 | `provision.py --copy-ontology-from`의 Ontology 정의 복사, Agent Store에 게시한 에이전트가 작업 영역 삭제 때 함께 지워지는지 |

교재의 화면 캡처는 리허설하면서 채우는 중입니다. 지금 시나리오(Tailspin건설 등급 하향과 실질 차주 한도 초과)의 화면은 모두 새로 찍어야 합니다. 리허설 때 아래 화면을 찍어 `assets/screenshots/`에 넣고 해당 단계에 연결합니다. 다른 실습이나 이전 시나리오의 화면은 다시 쓰지 않습니다.

| 장 | 새로 찍을 화면 |
|---|---|
| 01 | 작업 영역 유형과 용량, Copy 뒤 Lakehouse Tables(`am` 스키마). Lakehouse 만들기, 원천 선택, Connection 양식, 테이블 10개 선택, 대상 Lakehouse 선택, Settings(Full copy·Overwrite), Review + save, Copy job 실행 결과(Succeeded 10/10) 화면은 넣었습니다. 02장의 Copy job 작업과 Copy job 연결 화면도 넣었습니다. |
| 02 | Notebook 실행 결과(원천 10개 행 수, V01–V04, 정상이 아닌 한도 점검 3행), Notebook 작업을 추가한 파이프라인, 일정 설정, 검증 실패(V04) 실행의 오류 |
| 03 | Ontology Get started |
| 04 | M365 Copilot(Teams) 답변 |
| 05 | KQL `open` 행, `oa_am`의 Playbook, Teams 승인 카드, Confirm, Monitor, KQL 3행(open·approved·resolved), SQL 결과, Stop |
| 06 | Fabric app 대시보드(요약, 주의·초과 대상, 리밸런싱안 비교, 위험 이벤트), `rayfin up` 결과, App 항목의 Share 화면 |
| 07 | 다시 물은 답변(Q2·Q5·Q6), 최종 상태(`ops.limit_check`의 BDST01 Tailspin건설 2.84% 주의, `ops.trade_log` 1행) |

## 6. 반복 실습과 초기화

같은 작업 영역에서 05장을 다시 하거나 리허설 뒤 처음 상태로 돌릴 때 아래 순서를 따릅니다. 02–04장에서 만든 Lakehouse, 파이프라인, Ontology, Data agent는 그대로 둡니다.

1.  `oa_am`을 열어 Stop을 누릅니다. 감시 중에 데이터를 바꾸면 초기화 도중 알림이 갈 수 있습니다.
2.  (선택) `eh_am_queryset`에서 아래 명령으로 이벤트 이력을 지웁니다. `resolved` 뒤 같은 이벤트 ID로 `open`이 다시 쌓일 때 새 알림이 오는지는 확인하지 못했으므로, 새 알림이 필요하면 지우는 쪽을 권장합니다.

    ``` text
    .clear table LimitRiskEvent data
    ```

3.  `lh_am`의 Tables → `ops` → `trade_log`에서 … → Delete로 체결 기록을 지웁니다. 승인 반영이 실패해 `approved`로 남은 이벤트를 처음부터 다시 하려면 `risk_event`도 지웁니다.
4.  `pl_am_ingest`(또는 `01_ingest_validate`)를 `base_date` 2026-11-13으로 실행해 Gold와 한도 점검을 처음 값으로 되돌립니다.
5.  `oa_am`을 Start한 뒤 `03_risk_event`를 실행합니다.

    확인할 결과: `ops.limit_check`(35행)에 BDST01 실질 차주 Tailspin건설 4.29% 초과(해소 기한 2026-11-20)가 다시 보이고, `LimitRiskEvent`에 `open` 행이 추가됩니다. 5–10분 뒤 Teams에 새 카드가 옵니다.

06장 시연용 Fabric app은 데이터를 따로 저장하지 않고 `ops` 테이블을 그대로 읽으므로 다시 배포하지 않아도 됩니다. 초기화한 뒤 앱을 새로 고치면 승인 전 값(35건, 초과 1건)이 보입니다. 06장에서 참가자 결과와 같은 승인 뒤 값을 보여 주려면 당일 관리자 작업 영역에서도 05장 승인까지 진행해 둡니다.

작업 영역을 아예 처음 상태로 돌리려면 작업 영역을 삭제하고 `provision.py`를 다시 실행합니다. Connection은 작업 영역이 아니라 만든 사용자에게 속하므로 작업 영역을 지워도 남습니다. 참가자 계정의 Manage connections and gateways에서 `pg_contoso_am_`으로 시작하는 Connection을 지우거나, 01장에서 새로 만들지 말고 기존 Connection을 고르게 안내합니다.

`nb_apply_decision`이 실패했을 때는 아래 기준으로 다시 실행 여부를 정합니다.

- 먼저 Monitor에서 `nb_apply_decision`과 그 안에서 실행된 `01_ingest_validate`의 오류를 보고, `LimitRiskEvent` 상태 이력, `ops.trade_log`, `ops.risk_event`를 읽기 전용으로 확인합니다.
- 실제로 Teams에서 승인한 이벤트와 리밸런싱안이고 `ops.risk_event`의 상태가 `open` 또는 `approved`일 때만 다시 실행합니다. Operations agent의 같은 액션을 다시 실행하거나, `nb_apply_decision`의 매개 변수 셀에 승인한 `event_id`와 `option_id`를 직접 넣어 실행합니다. 직접 실행하면 `approved_by`에 실행한 사람이 기록되므로 승인 증빙(Teams 카드, 활동 기록)을 따로 남깁니다.
- 승인 증빙 없이 기본 매개 변수로 실행하지 않습니다. 상태가 `resolved`이면 다시 실행하지 않고 결과만 확인합니다.
- 같은 이벤트의 체결 기록은 중복으로 추가되지 않지만(`체결 기록이 이미 있어 추가하지 않았습니다`), 그 메시지가 전체 성공을 뜻하지는 않습니다. `resolved` 추가 메시지와 한도 점검 결과까지 확인합니다.

## 7. 종료 후 정리

1.  참가자 작업 영역마다 `oa_am`이 Stop 상태이고 `pl_am_ingest`의 일정이 꺼져 있는지 확인합니다(07장 3단계).
2.  Microsoft 365 관리 센터의 에이전트 관리(Agents)에서 실습 중 Agent Store에 게시한 `da_am`을 제거하거나 차단합니다. 작업 영역을 지우면 함께 지워지는지는 확인하지 못했으므로 직접 확인합니다.
3.  참가자 작업 영역 `ws-pNNN`을 삭제합니다. 작업 영역 안의 Lakehouse, 파이프라인, Ontology, Graph, Data agent, Eventhouse, Operations agent가 함께 지워집니다. 참가자마다 만든 Connection(`pg_contoso_am_`으로 시작)은 작업 영역과 따로 남으므로 Manage connections and gateways에서 지웁니다.
4.  관리자 작업 영역에 06장 시연용 Fabric app(App 항목)을 남겨 둘 필요가 없으면 삭제합니다. 앱도 용량의 CU를 씁니다. 같은 앱을 다시 배포하려면 강사 PC의 앱 프로젝트 폴더를 남겨 둡니다.
5.  원천 DB 서버와 리소스 그룹을 지웁니다([PostgreSQL 원천 DB 정리](postgres/README.md#6-종료-후-정리)).
6.  Fabric 용량을 일시 중지하거나 삭제합니다. 일시 중지해도 OneLake 저장소 비용은 따로 청구됩니다.
7.  실습 계정을 삭제하거나 로그인을 막고 M365 Copilot 등 라이선스를 회수합니다. `admin/postgres/out/` 폴더와 참가자에게 나눠 준 접속 정보 파일도 지웁니다.
