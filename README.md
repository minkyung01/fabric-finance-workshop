# Workshop: 자산운용 투자 한도 컨트롤 타워

Contoso 자산운용의 Contoso 단기채권 펀드(`BDST01`)는 Tailspin건설 사채를 0.93%만 직접 가지고 있습니다. 2026-11-10 가상 신용평가사 Adatum신용평가가 Tailspin건설의 신용등급을 A-에서 BBB+로 낮추자, Contoso 내부 신용 한도에 따라 Tailspin건설의 실질 차주 합산 한도가 5%에서 3%로 줄었습니다. 이 펀드에는 Tailspin건설이 채무인수·자금보충 약정으로 신용을 보강한 부동산 PF 유동화증권 2종목도 있어서, 상환을 실제로 책임지는 회사(실질 차주) 기준으로 합치면 <b>4.29%</b>로 한도를 넘었습니다. 신용보강 약정은 신용심사 원장에만 있고 시스템마다 같은 펀드와 종목을 다른 코드로 부르다 보니, 매주 발행사 기준으로만 하던 수기 점검은 초과를 사흘 늦게 찾았습니다. 어느 펀드가 무엇을 왜 넘었는지, 기한 안에 한도를 해소하는 리밸런싱안 가운데 비용이 가장 낮은 안은 무엇인지 데이터로 확인해야 합니다.

이 hands-on Workshop에서는 Microsoft Fabric을 중심으로 운용 원천 DB(Azure Database for PostgreSQL)의 데이터를 파이프라인으로 적재하고, Notebook으로 검증과 한도 점검을 자동화합니다. Ontology와 Graph로 시스템별 코드와 신용보강 관계를 하나의 업무 모델로 연결하고, Data agent를 M365 Copilot에 게시해 질문합니다. Operations agent가 Teams로 제안한 리밸런싱안을 담당자가 승인하면 체결을 기록하고 비중을 다시 계산합니다. 강사는 그 결과를 Fabric app 대시보드로 배포해 공유하는 과정을 시연합니다. 실습으로 다루기 어려운 주제(다른 연결 방식과 인증, MCP, 코드 관리)는 이론으로 다룹니다.

원천 적재·검증 → 코드와 관계 연결 → 한도 위험 질문 → Teams 제안·승인 → 체결 반영과 재계산 → 대시보드 공유(시연)

처음 시작한다면 [00. 시나리오와 실습 순서](docs/00-scenario.md)에서 업무 상황과 판단 기준을 확인합니다.

## 다루는 주제

| 주제 | 실습으로 하는 것 | 이론으로 다루는 것 | 장 |
|---|---|---|---|
| 외부 원천 연결 | Azure Database for PostgreSQL에 Connection(기본 인증)을 만들고, Copy job으로 원천 테이블 10개를 Lakehouse에 적재합니다. | 미러링·바로가기·파이프라인 Copy·Copy job 비교, Snowflake 연결, 인증 방식(사용자 이름·암호, Microsoft Entra, 키 쌍)과 게이트웨이 | 01 |
| 노트북 파이프라인 운영 | 파이프라인에 Notebook 작업을 이어 검증·Gold 테이블·한도 점검을 만들고, 일정 실행을 건 뒤 일부러 실패시켜 원인을 진단합니다. | 실행 계정, 재시도, 실패 알림, 실행 기록 보관 | 01–02 |
| Ontology와 Graph | Ontology Agent로 엔터티·관계·규칙을 정의해 Gold 테이블에 바인딩하고, Graph에서 펀드 → 종목 → 발행사·신용보강 제공자 경로로 실질 차주 합산 노출을 탐색합니다. | 도메인별 지식 관리, 규칙과 변경 이력, 정의 관리 | 03 |
| Data agent와 MCP | Ontology를 연결한 Data agent를 만들어 답을 정답 Notebook과 비교하고, M365 Copilot에 게시해 질문합니다. | MCP 서버로 쓰는 Data agent와 Ontology의 도구 목록, Claude 등 외부 에이전트 연결 | 04 |
| Operations agent | 한도 위험 이벤트를 감시해 Teams로 받은 제안을 검토·승인하고, 체결 기록과 재계산을 확인합니다. | 실행 신원과 권한, 받는 사람, 비용 | 05 |
| 대시보드 공유 | — | 강사 시연: `ops` 결과를 읽기만 하는 Fabric app 대시보드의 배포와 공유, 데이터를 읽는 권한(앱 소유자·보는 사람) | 06 |
| 코드 관리 | — | Fabric Git 연동, 배포 파이프라인, fabric-cicd, 클라우드 Git을 쓸 수 없는 환경의 대안 | 06 |

추천 리밸런싱안은 Notebook 계산으로 정하고, AI 답변은 그 계산 결과와 비교해 확인합니다. 최종 결정은 담당자가 합니다. 실습에서는 체결을 기록하고 다시 계산하는 데까지만 진행하며, 실제 주문은 내지 않습니다.

## 실습 순서와 일정

실습과 이론을 합쳐 3시간(180분)입니다. 실습 약 123분, 이론과 소개 약 57분(06장의 강사 시연 약 7분 포함)이며, 휴식과 AI 응답 대기는 진행 상황에 따라 조정합니다. 각 장의 완료 기준을 확인하며 순서대로 진행합니다.

| 시간 | 장 | 실습 | 이론 |
|---|---|---|---|
| 0:00–0:10 | [00. 시나리오와 실습 순서](docs/00-scenario.md) | — | 업무 상황, 판단 기준, 실습 흐름 소개 (10분) |
| 0:10–0:35 | [01. PostgreSQL 원천 연결과 Copy job 적재](docs/01-postgresql-pipeline.md) | Lakehouse `lh_am` 생성, 원천 DB Connection 생성, Copy job `cj_am_ingest`로 적재 (18분) | 미러링·바로가기·파이프라인 Copy·Copy job 비교, Snowflake, 인증 방식(암호·Microsoft Entra·키 쌍)과 게이트웨이 (7분) |
| 0:35–1:00 | [02. Notebook 검증과 파이프라인 운영](docs/02-notebook-operations.md) | Notebook 직접 실행, 파이프라인에 Notebook 작업 연결, 일정 실행, 실패 주입과 진단 (21분) | 실행 계정, 재시도, 실패 알림, 실행 기록 보관 (4분) |
| 1:00–1:30 | [03. Ontology와 Graph](docs/03-ontology-graph.md) | Ontology `ont_am`(엔터티 6개, 관계 6개, 업무 규칙) 생성과 바인딩, Graph로 실질 차주 합산 노출 탐색 (26분) | 도메인별 지식 관리, 규칙과 변경 이력, 정의 관리 (4분) |
| 1:30–2:00 | [04. Data agent와 M365 Copilot](docs/04-data-agent-m365.md) | Data agent `da_am` 구성, 질문 6개를 정답 Notebook과 비교, Agent Store 게시와 M365 Copilot·Teams에서 질문 (22분) | MCP 도구 목록, Claude 등 외부 에이전트 연결 (8분) |
| 2:00–2:35 | [05. Operations agent](docs/05-operations-agent.md) | 위험 이벤트 → Operations agent `oa_am` → Teams 제안 → 승인 → 체결 기록과 재계산 → Stop (30분) | 실행 신원과 권한, 받는 사람, 비용, Operations agent MCP (5분) |
| 2:35–2:50 | [06. Fabric app 대시보드와 코드 관리 (시연·이론)](docs/06-code-management.md) | — | 강사 시연: Fabric app으로 한도 대시보드 배포와 공유(약 7분). Fabric Git 연동, 배포 파이프라인, fabric-cicd, 설치형 Git 환경의 대안 (15분) |
| 2:50–3:00 | [07. 마무리](docs/07-finish.md) | 결과 확인, 감시와 일정 실행 중지 (6분) | 정리와 Q&A (4분) |

05장에서는 Teams 제안 → 근거 검토 → 승인 → 반영 확인 → Stop 순서를 지킵니다. AI가 만든 구조와 답변은 실행할 때마다 달라질 수 있습니다. 완료 메시지만 보고 넘어가지 말고, 각 장에 적힌 데이터·필드·값과 비교합니다. 실제 반영은 05장에서 사람이 승인한 뒤에만 수행합니다.

## 전체 구성

관리자가 준비한 원천 DB(Azure Database for PostgreSQL) 하나에 참가자 모두가 각자 Connection을 만들어 붙습니다. Copy job `cj_am_ingest`가 원천 테이블 10개를 <b>OneLake의 Lakehouse 하나(스키마 사용)</b>에 그대로 복사하고, 파이프라인 `pl_am_ingest`가 이 Copy job 다음에 Notebook을 실행해 검증한 뒤 `gold` 업무 테이블과 `ops` 운영 기록을 만듭니다.

<img src="assets/architecture.svg" width="1000" alt="전체 구성. 관리자가 준비한 Azure Database for PostgreSQL의 원천 테이블 10개를 파이프라인 Copy가 Lakehouse로 적재하고, 이어서 Notebook이 검증·Gold·한도 점검을 만듭니다. Gold는 Ontology와 Graph, Data agent를 거쳐 M365 Copilot으로 이어지고, 위험 이벤트는 Eventhouse와 Operations agent를 거쳐 Teams로 전달됩니다. 담당자가 승인하면 Notebook이 체결을 기록하고 Gold와 한도 점검을 다시 계산합니다. 강사는 ops 운영 기록을 읽기 전용으로 보여 주는 Fabric app 대시보드를 시연합니다." />

[그림 크게 보기](assets/architecture.png)

- `gold`에는 원천에서 정리한 데이터만 두고, 한도 초과 여부는 저장하지 않습니다. 한도 판정 기준은 03장에서 Ontology의 업무 규칙으로 정의하고, 감시와 비교에 쓰는 계산 결과(검증 기록, 한도 점검, 리밸런싱안 평가, 위험 이벤트, 체결 기록)는 따로 `ops` 스키마에 저장합니다.
- Ontology는 `gold` 테이블에 바인딩하고, Graph는 그 Ontology에서 만듭니다. Data agent는 Ontology를 원본으로 답하고, M365 Copilot과 Teams에서 같은 에이전트를 씁니다.
- Operations agent는 Lakehouse를 직접 감시하지 않고, 05장에서 Notebook이 Eventhouse `eh_am`의 `LimitRiskEvent` 테이블로 보낸 위험 이벤트를 감시합니다.
- 06장에서 강사가 시연하는 Fabric app 대시보드는 Lakehouse의 SQL 분석 엔드포인트로 `ops` 테이블 3개(한도 점검, 리밸런싱안 평가, 위험 이벤트)를 읽기만 합니다. 데이터를 저장하거나 판정을 다시 계산하지 않습니다. 조직에서 Fabric app을 개발·테스트·운영으로 나눠 배포하는 구조는 [06장의 배포 구조 그림](docs/06-code-management.md#엔터프라이즈-환경에서-fabric-app을-배포하는-구조)에 있습니다.
- 구성도의 파란 선은 실습 흐름, 초록 선은 승인 후 반영, 파란 점선은 06장 강사 시연입니다.

## 실습 환경

| 방식 | 내용 | 고객 쪽에서 확인할 것 |
|---|---|---|
| 기본: 외부(External) 실습 테넌트 | 강사가 준비한 실습 테넌트에서 진행합니다. Fabric 용량, 테넌트 설정, M365 Copilot 라이선스, 원천 DB를 강사가 준비하고 참가자마다 실습 계정과 작업 영역을 하나씩 나눠 줍니다. 데이터는 모두 가상이며 고객 테넌트와 데이터에는 접근하지 않습니다. | 실습 PC와 회사 네트워크에서 외부 테넌트 계정으로 로그인할 수 있는지 미리 확인합니다. |
| 대안: 고객 테넌트 | 고객 테넌트의 Fabric 용량에 실습 작업 영역을 만들어 진행합니다. 아래 강사·관리자 준비 사항을 고객 쪽 관리자가 맡습니다. | 준비 사항을 모두 충족했는지 리허설로 확인하고, 실습 후 만든 항목과 Agent Store에 게시한 에이전트를 정리합니다. |

## 사전 준비 사항

강사·관리자가 준비할 것입니다. 설정 이름과 절차는 [관리자 준비 가이드](admin/README.md)에 있습니다.

| 항목 | 준비할 것 |
|---|---|
| Fabric 용량 | 활성 상태의 유료 F SKU. 평가판(Trial) 용량과 East US 지역에서는 Operations agent를 쓸 수 없고, Data agent는 F2 이상이 필요합니다. 참가자가 Notebook을 동시에 실행하므로 F8 이상을 권장하고 인원이 많으면 용량을 늘리며, 리허설 때 Capacity Metrics 앱으로 여유를 확인합니다. |
| 테넌트 설정 | Fabric 항목 생성, Ontology(preview), Copilot·Azure OpenAI, 용량이 미국·EU 밖이면 용량 지역 밖 AI 처리·저장 허용, Operations agent, 06장 시연용 Fabric app(Enable Fabric App Items (preview))([설정 목록](admin/README.md#1-테넌트-설정)) |
| 계정과 라이선스 | 참가자별 실습 계정. M365 Copilot에서 Data agent를 쓰려면 사람마다 Microsoft Copilot 라이선스나 Office 365 상업용 구독 사용자 라이선스가 필요합니다. |
| Microsoft 365와 Teams | Copilot 에이전트(확장) 허용, Agent Store 게시 정책 확인, Teams 앱 Fabric Operations Agent 허용 |
| 원천 DB | Azure Database for PostgreSQL 유연한 서버 1대(General Purpose `Standard_D2ds_v5`), 가상 데이터, 참가자별 읽기 전용 로그인, Azure 서비스의 공용 접속 허용([PostgreSQL 원천 준비](admin/postgres/README.md)) |
| 작업 영역 | 참가자별 작업 영역에 Notebook 4개를 `admin/provision.py`로 준비 |
| Fabric app 대시보드(06장 시연) | 강사 PC에 Node.js 22.13 이상과 npm. 리허설 때 관리자 작업 영역에 [한도 대시보드](apps/limit-dashboard/README.md)를 배포해 둡니다. 앱도 작업 영역 용량의 CU를 씁니다. 참가자 PC에는 필요 없습니다. |
| 리허설 | 실습 전에 실습 계정 하나로 00–07장을 끝까지 진행해 정답 수치와 Teams 제안을 확인 |

고객과 참가자가 확인할 것입니다.

| 항목 | 내용 |
|---|---|
| 참석 인원 | 미리 확정해 알려 줍니다. 인원수만큼 실습 계정과 작업 영역을 만들고, 인원에 맞춰 Fabric 용량과 PostgreSQL 등급을 정합니다. |
| PC와 브라우저 | 참가자마다 노트북 1대와 최신 Microsoft Edge 또는 Chrome. 회사 계정과 섞이지 않게 InPrivate(시크릿) 창을 씁니다. 설치할 프로그램은 없습니다. |
| 네트워크 | Fabric(`app.fabric.microsoft.com`), M365 Copilot(`m365.cloud.microsoft`), Teams 웹에 접속할 수 있어야 합니다. 회사 네트워크가 [테넌트 제한](https://learn.microsoft.com/en-us/entra/external-id/tenant-restrictions-v2)으로 외부 테넌트 로그인을 막으면 실습 계정으로 로그인할 수 없으니 미리 확인합니다. 원천 DB에는 Fabric이 클라우드에서 연결하므로 참가자 PC에서 PostgreSQL 포트(5432)를 열 필요가 없습니다. |
| 사전 지식 | SQL과 Python을 읽을 수 있으면 충분합니다. 준비된 Notebook을 실행하며 코드를 직접 작성하지 않습니다. |
| 일시 | 3시간 연속으로 진행합니다. 날짜는 협의해 정하고, 계정 안내와 접속 점검을 위해 1주 전까지 확정하는 것을 권장합니다. |

방화벽에서 허용할 주소 전체는 [Fabric URL 허용 목록](https://learn.microsoft.com/en-us/fabric/security/fabric-allow-list-urls)과 [Microsoft 365 URL과 IP 주소 범위](https://learn.microsoft.com/en-us/microsoft-365/enterprise/urls-and-ip-address-ranges)를 참고합니다.

## 시작 전 확인

| 참가자가 확인할 것 | 관리자에게 받을 안내 |
|---|---|
| 실습 계정과 참가자 번호 | Fabric, M365 Copilot, Teams에 쓸 계정과 본인 번호 |
| 작업 영역 | 용량이 할당된 본인 작업 영역, 미리 넣어 둔 Notebook 4개. Lakehouse `lh_am`은 01장에서, Eventhouse `eh_am`은 05장에서 직접 만듭니다. |
| 원천 DB 접속 정보 | 서버 주소, 데이터베이스 `contoso_am`, 본인 사용자 이름과 비밀번호(01장) |
| 에이전트 사용 환경 | Ontology·Data agent·Operations agent 테넌트 설정, M365 Copilot 사용 가능 여부, Teams의 Fabric Operations Agent 앱 |
| Teams와 M365 Copilot 로그인 | Fabric과 같은 계정으로 Teams(웹 또는 데스크톱)와 M365 Copilot에 로그인되는지 미리 확인(04·05장) |

관리자가 안내한 계정과 본인 작업 영역을 사용합니다. `lh_am`, `cj_am_ingest`, `pl_am_ingest`, `ont_am`, `da_am`, `oa_am` 같은 항목 이름은 본인 작업 영역 안에서 그대로 씁니다. 테넌트 전체에서 보이는 원천 DB Connection 이름에만 본인 번호를 붙입니다(01장).

## 실습 파일

관리자는 Notebook 4개만 본인 작업 영역에 넣어 둡니다. Lakehouse, 파이프라인, Eventhouse, Ontology, Graph, Data agent, Operations agent는 참가자가 실습 중에 직접 만듭니다. PC로 내려받을 파일은 없습니다.

| Notebook | 사용하는 장 | 용도 |
|---|---|---|
| `01_ingest_validate` | 02장(직접 실행과 파이프라인의 Notebook 작업) | 적재한 원천 테이블을 검증하고 `gold` 테이블과 한도 점검(`ops`)을 만듭니다. |
| `02_answers` | 04장 | 질문 6개의 정답을 계산해 Data agent의 답과 비교합니다. |
| `03_risk_event` | 05장 | 한도 위험 이벤트를 Eventhouse로 보냅니다. |
| `nb_apply_decision` | 05장(Operations agent 액션, 직접 실행 안 함) | 승인된 리밸런싱안의 체결을 기록하고 `01_ingest_validate`를 다시 실행해 비중을 재계산합니다. |

원본은 이 저장소의 [notebooks](notebooks) 폴더이며, `notebooks/src`의 소스에서 만들어집니다(`python tools/build_notebooks.py`). 원천 DB의 가상 데이터와 적재 SQL은 관리자용 [admin/postgres](admin/postgres) 폴더에 있습니다. 06장에서 강사가 시연하는 Fabric app 대시보드의 코드와 배포 방법은 [apps/limit-dashboard](apps/limit-dashboard/README.md)에 있으며, 참가자는 실습 중에 쓰지 않습니다.

저장소를 수정했다면 아래 명령으로 Notebook·원천 데이터·문서·정답이 서로 맞는지 로컬에서 확인합니다. 클라우드에는 접속하지 않습니다.

``` bash
python tools/build_notebooks.py --check
python admin/postgres/build_sql.py --check
python -m unittest discover -s tests -v
```

## 관리자용

- [관리자 준비 가이드](admin/README.md) — 용량·테넌트 설정, 참가자 작업 영역 일괄 준비(`admin/provision.py`), 리허설 점검, 반복 실습 초기화와 종료 후 정리
- [PostgreSQL 원천 준비](admin/postgres/README.md) — 서버 생성, 가상 데이터 적재, 참가자별 읽기 전용 로그인
- [데이터 설계](admin/data-design.md) — 테이블 구조, 코드 연결, 한도 규칙, 정답 수치
- [Fabric app 한도 대시보드](apps/limit-dashboard/README.md) — 06장 강사 시연용 대시보드 코드와 배포·공유 방법
- [구성도 아이콘 출처](assets/icon-attribution.md)

Contoso 자산운용과 펀드·종목·발행사·신용평가사·신용등급·인물은 모두 가상입니다. 동일종목 한도는 교육용으로 단순화했고, 실질 차주 합산 한도·등급별 한도·해소 기한은 Contoso 내부 신용 한도(가상)입니다. 교육용 가정이며 실제 규정 해석이나 컴플라이언스 판단을 대신하지 않습니다. 공공 데이터나 외부 원본 파일은 쓰지 않습니다.
