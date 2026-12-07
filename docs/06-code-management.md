# 06. Fabric app 대시보드와 코드 관리 (시연·이론)

[목차](../README.md) \| 이전: [05. Operations agent](05-operations-agent.md) \| 다음: [07. 마무리](07-finish.md)

지금까지 파이프라인, Notebook, Ontology, Data agent, Operations agent를 본인 작업 영역에서 직접 만들고 고쳤습니다. 리스크 관리 담당자는 SQL이나 Notebook을 열지 않고 한도 점검 결과를 한 화면에서 보고 싶어 합니다. 운영에서는 누가 언제 무엇을 바꿨는지 이력을 남기고, 개발 작업 영역에서 검증한 정의만 운영 작업 영역에 배포해야 합니다. 이 장에서는 먼저 강사가 `ops` 결과를 Fabric app 대시보드로 배포해 공유하는 과정을 시연합니다. 이어서 Fabric의 Git 연동, 배포 파이프라인, fabric-cicd와 Fabric CLI를 비교하고, 이 워크샵에서 만든 항목을 Git과 배포로 옮길 때 무엇이 따라가고 무엇을 따로 챙겨야 하는지 정리합니다.

Fabric app 대시보드 시연과 조직의 앱 배포 구조 → Git 연동으로 이력 남기기 → 배포 방식 고르기 → 이 워크샵 항목에 적용하기 → 설치형 Git만 쓰는 환경 순서로 진행합니다. 실습은 없고 이론 약 15분입니다. 이 가운데 약 7분은 강사가 Fabric app 대시보드를 시연합니다.

이 장의 미션: 강사가 시연하는 대시보드의 숫자가 05장 승인 뒤 본인 결과와 같은지 확인합니다. 그리고 본인 작업 영역을 개발·테스트·운영 세 단계로 나눈다고 가정하고 배포 방식을 하나 고릅니다. 마지막으로 이 워크샵의 항목마다 Git에 남는 것(항목 정의)과 남지 않는 것(테이블 데이터, Connection 자격 증명, 실행 기록)을 구분합니다.

| 질문 | 이 장의 답 | 절 |
|---|---|---|
| 만든 데이터를 대시보드로 어떻게 공유하나요? | `ops` 결과를 읽기만 하는 Fabric app을 배포하고 App 항목을 공유합니다. 이 장에서는 강사가 시연합니다. | 1 |
| 조직에서 여러 팀이 Fabric app을 배포하게 하려면요? | 플랫폼 팀이 템플릿, 테넌트 설정, 단계별 작업 영역을 준비하고, 개발 작업 영역에서 검증한 앱 정의만 배포 파이프라인으로 운영에 올립니다. | 1 |
| 변경 이력은 어떻게 남기나요? | 작업 영역을 Git 브랜치에 연결하고 Fabric 화면에서 커밋·업데이트합니다. | 2 |
| 개발에서 운영으로 어떻게 배포하나요? | 배포 파이프라인, 단계별 Git 브랜치, 공통 릴리스 커밋 가운데 고릅니다. | 3 |
| 환경마다 다른 값(Connection, Lakehouse)은 어떻게 바꾸나요? | 배포 규칙과 자동 바인딩, Variable Library, fabric-cicd의 `parameter.yml`을 씁니다. | 3, 4 |
| 사내 설치형 Git만 쓸 수 있다면요? | Fabric CLI로 항목 정의를 내보내 사내 Git에 커밋하고, 사내 CI에서 fabric-cicd나 Fabric CLI로 배포합니다. | 5 |

## 시작 전 확인

- 이 장은 실습이 없습니다. 1절의 대시보드는 강사가 리허설 때 관리자 작업 영역에 배포해 둔 것이며, 참가자는 화면을 보기만 합니다. 워크샵 뒤 직접 배포해 보려면 [Fabric app 한도 대시보드](../apps/limit-dashboard/README.md)를 따릅니다.
- 본인 작업 영역 `ws-pNNN`의 항목 목록을 열어 두면 4절의 표와 대조하기 쉽습니다.
- 작업 영역을 Git에 연결하려면 작업 영역 Admin 권한과 테넌트 설정이 필요합니다. 참가자는 Contributor이므로 본인 작업 영역에서 Git 연동을 켜지 않습니다.

## 1. 시연: Fabric app으로 한도 대시보드 배포

Fabric app은 TypeScript로 만든 웹 앱을 작업 영역의 App 항목으로 배포하는 기능입니다(미리 보기). 배포한 앱은 Fabric 로그인(Microsoft Entra)으로 열리고, 커넥터로 Lakehouse의 SQL 분석 엔드포인트 같은 Fabric 데이터를 읽습니다. 강사는 `ops` 스키마의 테이블 3개(`limit_check`, `option_eval`, `risk_event`)를 읽기만 하는 한도 대시보드를 명령줄 도구 `rayfin`으로 배포하고 공유하는 과정을 보여 줍니다. 배포하는 PC에 Node.js와 npm이 있어야 하고 테넌트 설정 Enable Fabric App Items (preview)를 켜야 하므로, 참가자는 따라 하지 않습니다.

| 순서 | 보여 줄 것 | 확인할 결과 |
|---|---|---|
| 1 | 리허설 때 배포해 둔 App 항목을 열어 요약, 주의·초과 대상, 리밸런싱안 비교, 위험 이벤트 네 영역을 봅니다. | 05장 승인 뒤 값이 보입니다. 기준일 2026-11-13, 점검 대상 34건, 초과 0건, 주의 3건이고 `LIM-BDST01-20261113`은 해소됨입니다. 그 작업 영역에서 05장 승인을 하지 않았다면 승인 전 값(35건, 초과 1건, 주의 2건, 이벤트 열림)이 보입니다. |
| 2 | 앱이 읽는 데이터 정의: `rayfin/connectors/limits/`의 엔터티 파일 3개(`LimitCheck.ts`, `OptionEval.ts`, `RiskEvent.ts`)와 `schema.ts` | 열 이름이 Notebook이 만드는 `ops` 테이블과 같고, 커넥터는 읽기(`read`)만 허용합니다. |
| 3 | `npx rayfin connector add`로 `lh_am` SQL 분석 엔드포인트를 읽기 전용 커넥터 `limits`로 추가하고, `npx rayfin up --workspace-id <작업 영역 ID>`로 배포합니다. | `rayfin.yml`에 커넥터 `limits`가 작업 영역 ID·`lh_am` 항목 ID와 함께 등록되고, 작업 영역에 App 항목이 생깁니다. |
| 4 | App 항목의 Share에서 공유할 사용자에게 앱 실행 권한(Run and interact)을 줍니다. | 기본 인증(앱 소유자 권한)에서는 보는 사람에게 `lh_am` 권한이 없어도 앱 소유자가 읽을 수 있는 데이터가 보입니다. 보는 사람의 권한으로 읽게 하려면 커넥터를 `--auth delegated`로 추가합니다. |

앱은 데이터를 저장하거나 판정을 다시 계산하지 않고, Notebook이 `ops`에 남긴 결과를 그대로 보여 줍니다. 숫자가 05장 결과와 다르면 앱보다 `01_ingest_validate`와 `03_risk_event`의 실행 상태를 먼저 확인합니다. 앱도 작업 영역 용량의 CU를 씁니다. 화면 구성, 배포 순서, 실제 Fabric에서 확인하지 못한 점은 [Fabric app 한도 대시보드](../apps/limit-dashboard/README.md)에 있습니다.

### 엔터프라이즈 환경에서 Fabric app을 배포하는 구조

시연에서는 강사 한 명이 `rayfin up`으로 작업 영역 하나에 바로 배포했습니다. 조직에서 여러 팀이 Fabric app을 만들어 쓰게 하려면 역할을 나눕니다. 플랫폼 팀이 조직 템플릿, 테넌트 설정, 단계별 작업 영역과 역할을 준비하고, 개발자는 개발 작업 영역에만 배포하며, 배포 담당이 검토를 마친 앱 정의를 배포 파이프라인으로 테스트·운영 작업 영역에 올립니다. 아래 그림은 공식 문서(미리 보기 기준)를 바탕으로 그린 예시이며, 이 워크샵에서 실제로 구성해 보지는 않았습니다. 시연 마지막에 그림만 짧게 짚고, 표는 워크샵 뒤 도입을 검토할 때 참고합니다.

<img src="../assets/fabric-app-deploy.svg" width="1000" alt="엔터프라이즈 Fabric app 배포 구조. 플랫폼 팀의 조직 템플릿으로 시작한 개발자가 rayfin CLI로 개발 작업 영역에 배포하고, 앱 소스와 앱 정의는 Git 저장소에서 검토합니다. 배포 파이프라인이 앱 정의를 테스트·운영 작업 영역으로 옮기고, 비밀 값, 커넥터 작업 영역·항목 ID, 리디렉션 URI, 공유 대상은 단계마다 설정합니다. 운영 앱은 커넥터로 Fabric 데이터를 읽어 사용자에게 공유되며, 플랫폼 팀은 테넌트 설정, 작업 영역 역할, OneLake 카탈로그, App Metrics로 통제하고 관찰합니다. 서비스 주체로 CI에서 자동 배포하는 경로는 확인이 필요합니다." />

[그림 크게 보기](../assets/fabric-app-deploy.png)

| 단계 | 누가 | 무엇을 |
|---|---|---|
| 조직 템플릿 | 플랫폼 팀 | 사내 표준 스택, 데이터 모델, 규칙을 담은 템플릿(`rayfin-template.yml`)을 Git 저장소에 두고 릴리스 태그로 버전을 고정합니다. 개발자는 `npx rayfin init <앱 이름> -t <저장소 주소>#<태그>`로 시작합니다. `template-registries.yml`에 템플릿을 등록해 두면 `-t <템플릿 이름>`으로 줄여 쓸 수 있고, 새 태그를 내면 등록 정보의 `ref`를 바꿉니다. 비공개 저장소는 개발자의 기존 Git 자격 증명으로 읽습니다. |
| 개발 | 개발자(개발 작업 영역 Contributor) | `npx rayfin login` 뒤 `npx rayfin up --workspace-id <개발 작업 영역 ID>`로 개발 작업 영역에만 배포합니다. 앱 소스는 Git 저장소에 두고 Pull request로 검토합니다. |
| 앱 정의 커밋 | 작업 영역 Admin이 Git에 연결하고, Contributor 이상이 커밋 | Git에 연결한 작업 영역에서 App 항목은 `AppBackend` 정의(화면·함수 빌드 묶음, 커넥터 구성, 비밀 이름만 적힌 `rayfin.yml`)로 저장됩니다. 처음 연결한 뒤에는 자동으로 동기화되지 않으므로 Source control의 Changes에서 커밋합니다. 빌드 묶음은 소스가 아니므로 앱 소스는 따로 버전 관리합니다. |
| 단계 승격 | 배포 담당(파이프라인 Admin, 두 작업 영역 모두 Contributor 이상) | 배포 파이프라인으로 앱 정의를 테스트, 운영 순서로 옮깁니다. 데이터베이스 행, 올린 파일, 사용자 계정, 비밀 값은 옮겨지지 않습니다. 정의를 가져오면 데이터베이스 스키마 변경도 적용되고 그 가운데 데이터를 지우는 변경이 있을 수 있으므로, 배포 전에 변경 내용을 검토합니다. |
| 단계별 설정 | 배포 담당 | 비밀은 이름만 옮겨지므로 첫 배포 뒤 대상 단계에서 값을 입력합니다. 이후 배포에서는 이미 입력한 값이 유지됩니다. 커넥터가 가리키는 작업 영역·항목 ID와 절대 주소로 적은 인증 리디렉션 URI가 그 단계에 맞는지 확인합니다. 정의를 복사해도 외부 연결이 자동으로 바뀐다는 보장은 없습니다. |
| 공유 | 운영 작업 영역 Admin | App 항목의 Share로 사용자에게 직접 공유하거나 org app에 넣어 배포합니다. org app으로 배포해도 앱의 인증 방식과 데이터 작업에 필요한 권한은 따로 있어야 합니다. 화면만 보면 되는 사람에게는 앱 실행 권한(Run and interact)만 줍니다. 작업 영역 구성원은 모두 기본으로 이 권한을 받으므로 운영 작업 영역의 구성원은 최소로 둡니다. 보는 사람 권한(`delegated`)으로 Lakehouse를 읽는 앱은 공유할 때 SQL 분석 엔드포인트 권한만 주어지므로 Lakehouse 읽기(Read) 권한을 따로 줍니다. |
| 통제·관찰 | Fabric 관리자, 플랫폼 팀 | 테넌트 설정 Enable Fabric App Items (preview)는 개발자 보안 그룹에만 켭니다. Enable anonymous data access for Fabric Apps (Preview)는 공개용 앱이 없다면 꺼 두고, 있다면 그 앱을 만드는 보안 그룹에만 켭니다. `rayfin.yml`의 `services.staticHosting.assetAccess`는 로그인과 앱 보기 권한이 있어야 열리는 `protected`로 둡니다. Fabric 관리자는 OneLake 카탈로그의 Govern 탭 → Apps (Preview)에서 조직의 앱 목록을 보고 문제가 있는 앱을 차단(Block)합니다. 앱에 쓰기 권한이 있는 담당자는 App 항목(실행 중인 앱에서는 Manage app)의 Metrics에서 로그인, 쿼리, 오류를 보고, 필요하면 `npx rayfin telemetry enable`로 앱 이벤트와 로그를 Application Insights에 보냅니다. |

- 되돌릴 때는 Git에서 이전 커밋을 체크아웃한 뒤 `npx rayfin up`으로 다시 배포합니다.
- Git 연동 없이 CLI만으로 단계를 나눌 수도 있습니다. 같은 앱 소스에서 `npx rayfin up --workspace-id <운영 작업 영역 ID>`를 실행하면 운영 작업 영역에 별도의 App 항목이 생기고 활성 배포가 운영으로 바뀝니다. `npx rayfin up list`로 기록된 배포를 보고 `npx rayfin up switch`로 활성 배포를 바꿉니다. 운영에 배포하기 전에는 `npx rayfin up --dry-run --verbose`로 할 일을 먼저 확인하고, 운영에는 `--force`를 쓰지 않습니다.
- 앱 소유자 권한(`application`)으로 읽는 커넥터는 App 항목 소유자의 권한으로 데이터를 읽습니다. 운영에서는 어떤 계정이 운영 App 항목을 소유할지 먼저 정합니다.
- 확인 필요: 서비스 주체로 CI에서 자동 배포하는 방법은 공식 문서끼리 설명이 다릅니다. [GitHub Actions 배포](https://learn.microsoft.com/en-us/fabric/apps/deploy-github-actions) 문서는 `rayfin login --service-principal`을 쓰지만, [Rayfin CLI 참조](https://learn.microsoft.com/en-us/fabric/apps/cli-reference)는 이 옵션이 도움말에는 있으나 아직 지원되지 않는다고 적습니다. 항목 정의 API(Get Item Definition, Create Item, Update Item Definition)를 서비스 주체로 `AppBackend`에 쓸 수 있는지도 문서에서 찾지 못했습니다. 도입 전에 테스트 테넌트에서 확인합니다.
- Fabric apps는 아직 테넌트·작업 영역 Private Link와 작업 영역 아웃바운드 액세스 보호를 지원하지 않습니다. 이 설정을 쓰는 테넌트라면 보안 정책부터 확인합니다.

## 2. 이론: Git 연동으로 변경 이력 남기기

Git 연동은 작업 영역 하나를 Git 저장소의 브랜치 하나(필요하면 그 안의 폴더)에 연결합니다. 작업 영역의 항목 정의가 폴더와 파일로 저장되고, 작업 영역의 폴더 구조도 그대로 유지됩니다. 작업 영역에서 바꾼 내용은 Source control 패널의 Changes에서 커밋하고, 브랜치에 들어온 변경은 같은 패널의 Updates에서 작업 영역에 반영합니다. 커밋 기록과 Pull request에 누가 언제 무엇을 바꿨는지 남습니다. 잘못 바꿨다면 Git에서 이전 커밋으로 되돌린 뒤 작업 영역을 업데이트합니다.

| 구분 | 내용 |
|---|---|
| 지원 Git | Azure DevOps, GitHub, GitHub Enterprise의 클라우드 서비스만 연결할 수 있습니다. GitHub Enterprise Server 같은 설치형 서버는 연결할 수 없습니다(5절). |
| 저장되는 것 | 항목 정의(메타데이터)만 저장합니다. Notebook은 `notebook-content.py` 같은 원본 파일로 저장되어 diff로 검토하기 쉽고, 셀 출력은 저장되지 않습니다. Lakehouse는 이름·바로가기·OneLake 보안 역할 같은 메타데이터만 저장하고, 테이블과 파일 데이터는 저장하지도 덮어쓰지도 않습니다. KQL Database는 테이블 정의 같은 스키마(`DatabaseSchema.kql`)를 저장합니다. |
| 지원 항목 | 이 워크샵에서 쓰는 Lakehouse, Pipeline, Notebook, Data agent, Eventhouse·KQL Database·KQL queryset, Graph model이 지원 목록에 있습니다. Ontology와 Operations agent는 미리 보기로 들어 있습니다. 지원하지 않는 항목은 연결된 작업 영역에 있어도 무시되어 저장·동기화·삭제되지 않습니다. |
| 작업 영역 권한 | 연결과 연결 해제는 작업 영역 Admin만 할 수 있습니다. 커밋과 업데이트는 모든 항목에 쓰기 권한이 있는 Contributor 이상이 할 수 있고, Git 저장소 쪽 권한도 함께 필요합니다. Viewer는 Git 정보를 볼 수 없습니다. |
| 테넌트 설정 | Fabric 관리자가 Users can synchronize workspace items with their Git repositories(Azure DevOps)나 Users can sync workspace items with GitHub repositories(GitHub)를 켭니다. 용량과 Azure DevOps 저장소의 지역이 다르면 Users can export items to Git repositories in other geographical locations도 켭니다. 민감도 레이블이 붙은 항목은 Users can export workspace items with applied sensitivity labels to Git repositories 설정의 영향을 받습니다. |

여러 사람이 함께 개발할 때는 각자 작업용 작업 영역을 기능 브랜치에 연결하고(Branch out), Pull request로 공용 개발 브랜치에 합칩니다. 공용 개발 작업 영역은 개발 브랜치에서 업데이트합니다. 운영에 내보내는 방법은 3절에서 고릅니다.

## 3. 이론: 배포 방식 고르기

개발 과정은 같고, 검증한 변경을 테스트와 운영에 내보내는 방식이 다릅니다. Microsoft 문서는 아래 방식을 제시하며, 여러 방식을 섞어 쓰는 조직도 많습니다(독립 소프트웨어 공급업체용 방식은 생략).

| 방식 | 기준 원본 | 단계마다 배포하는 것 | 배포 도구 | 환경별 값 | 어울리는 팀 |
|---|---|---|---|---|---|
| 배포 파이프라인 | Fabric 작업 영역(Git은 개발 단계까지만 연결) | 앞 단계 작업 영역의 내용 | Fabric 화면 또는 배포 파이프라인 API | 배포 규칙, 자동 바인딩 | 코드를 적게 쓰고 Fabric 안에서 개발 → 테스트 → 운영으로 옮기려는 팀 |
| 단계별 Git 브랜치 | Git(단계마다 브랜치) | 그 단계 브랜치의 정의 | Git 연동, fabric-cicd, Fabric 항목 API | 단계별 정의, fabric-cicd 매개 변수, Variable Library 값 집합 | 브랜치 사이 Pull request로 승격하는 팀 |
| 공통 릴리스 커밋 | Git(개발은 Dev 브랜치, 릴리스는 Main의 태그) | Main의 같은 태그를 테스트에, 검증·승인 뒤 운영에 | fabric-cicd 또는 Bulk Import Item Definitions API를 GitHub Actions·Azure Pipelines에서 실행 | fabric-cicd `parameter.yml`, Variable Library 값 집합 | 테스트한 커밋을 그대로 운영에 배포하려는 팀 |

<b>배포 파이프라인</b>은 Fabric에 들어 있는 배포 도구입니다. 단계는 2–10개(기본 3개)이고 단계마다 작업 영역 하나를 지정합니다. 배포하면 원본 단계의 항목이 짝(pairing)이 맞는 대상 단계의 항목을 덮어씁니다. 짝이 없으면 이름이 같아도 새 항목이 하나 더 생기고, 원본 단계에 없는 대상 항목은 그대로 남습니다. Notebook의 기본 Lakehouse처럼 같은 작업 영역 안의 의존 관계는 자동 바인딩으로 대상 단계의 항목에 다시 연결됩니다. 특정 Lakehouse를 지정하려면 대상 단계에서 배포 규칙을 만듭니다. 배포 순서나 배포 전후 작업이 필요하면 배포 계획(미리 보기)을 붙입니다. 배포 파이프라인만으로는 코드 변경 내역이 남지 않으므로, 개발 단계를 Git에 연결해 이력을 남깁니다.

<b>fabric-cicd</b>는 Microsoft가 오픈 소스로 공개한 Python 라이브러리(`pip install fabric-cicd`)입니다. Git 저장소 폴더의 항목 정의를 대상 작업 영역에 게시하며, 대상 작업 영역은 Git에 연결하지 않아도 됩니다. 매번 변경분이 아니라 전체를 배포하고, 실행한 ID(사용자, 서비스 주체 등)의 테넌트에 배포하며, 소스 제어와 공개 생성·수정 API가 있는 항목만 지원합니다. 지원 항목에는 Notebook, DataPipeline, Lakehouse, Eventhouse, KQLDatabase, DataAgent, GraphModel, Ontology, VariableLibrary 등이 있고, 작성 시점의 목록에 Operations agent는 없습니다. 배포 계획은 지원하지 않습니다. 기본 사용 형태는 아래와 같습니다.

``` text
from azure.identity import AzureCliCredential
from fabric_cicd import FabricWorkspace, publish_all_items, unpublish_all_orphan_items

target = FabricWorkspace(
    workspace_id="<대상 작업 영역 ID>",
    environment="PROD",
    repository_directory="<저장소에서 항목 정의가 있는 폴더>",
    item_type_in_scope=["Notebook", "DataPipeline", "Lakehouse"],
    token_credential=AzureCliCredential(),
)
publish_all_items(target)
unpublish_all_orphan_items(target)
```

`environment`는 `parameter.yml`의 환경 이름과 맞춰야 하며, 이 파일에 환경마다 바꿀 Connection ID, Lakehouse ID 같은 값을 적습니다. `unpublish_all_orphan_items`는 `item_type_in_scope`의 형식 가운데 저장소에 없는 항목을 대상 작업 영역에서 지웁니다. 운영 작업 영역에서 손으로 만든 항목이 있다면 실행 전에 범위를 확인합니다.

<b>Fabric 항목 API</b>를 직접 부를 수도 있습니다. 이 저장소의 `admin/provision.py`가 그 예입니다. Notebook 정의(`.ipynb`)를 Create item·Update item definition API로 참가자 작업 영역마다 가져오고, `--copy-ontology-from`은 Get item definition으로 받은 Ontology 정의의 작업 영역·Lakehouse·SQL endpoint ID를 대상 작업 영역의 것으로 바꿔 만듭니다. 이처럼 API를 직접 부르면 환경별 값 치환을 스크립트가 맡아야 합니다.

## 4. 이론: 이 워크샵 항목에 적용하면

본인 작업 영역을 개발 단계로 보고 테스트·운영 작업 영역에 배포한다고 가정합니다. 데이터는 배포로 옮겨지지 않으므로, 배포한 뒤 운영 작업 영역에서 파이프라인을 실행해 다시 적재합니다.

| 항목 | Git·배포로 옮겨지는 것 | 따로 챙길 것 |
|---|---|---|
| `lh_am`(Lakehouse) | 이름·설명, 바로가기, OneLake 보안 역할 | 테이블과 파일 데이터는 옮겨지지 않습니다. 배포 뒤 `pl_am_ingest`를 실행해 다시 적재합니다. |
| `pl_am_ingest`(Pipeline) | Copy job 작업과 Notebook 작업 구성, `base_date` 매개 변수, Connection 참조 | Connection은 작업 영역 항목이 아니어서 Git에 들어가지 않고, 자격 증명도 저장되지 않습니다. 단계마다 Connection을 만들고 참조를 그 ID로 바꿉니다(`parameter.yml`, Variable Library). 배포 뒤 Notebook 작업이 대상 작업 영역의 `01_ingest_validate`를 가리키는지, 일정이 의도대로 켜져 있는지 확인합니다. 실행 기록은 옮겨지지 않습니다. |
| Notebook 4개 | `notebook-content.py` 원본(셀 출력 제외), 기본 Lakehouse 정보 | 같은 작업 영역의 `lh_am`은 자동 바인딩으로 다시 연결됩니다. 다른 Lakehouse를 쓰려면 배포 규칙이나 `parameter.yml`을 씁니다. `nb_apply_decision`은 `01_ingest_validate`를 이름으로 찾아 실행하므로 두 Notebook의 이름을 바꾸지 않습니다. |
| `ont_am`과 Graph model | 엔터티·관계 정의, 바인딩 | 바인딩이 가리키는 작업 영역·Lakehouse ID를 대상의 것으로 바꿔야 할 수 있습니다(`--copy-ontology-from`이 하는 일). Graph에 적재된 데이터는 옮겨지지 않으므로 배포 뒤 새로 고칩니다. Ontology는 미리 보기이며 Git·배포 동작은 이 워크샵에서 검증하지 않았습니다. |
| `da_am`(Data agent) | 지침, 원본(Ontology) 설정 | 대상 단계에서 게시하고 M365 Copilot(Agent Store) 게시와 관리자 승인을 다시 확인합니다. 배포 뒤 게시 상태가 어떻게 되는지는 검증하지 않았습니다. |
| `eh_am`과 KQL Database | 데이터베이스 스키마(`LimitRiskEvent` 테이블 정의 등) | `LimitRiskEvent`에 쌓인 행은 옮겨지지 않습니다. |
| `oa_am`(Operations agent) | Git 연동과 배포 파이프라인의 지원 목록에 미리 보기로 있습니다. | fabric-cicd 지원 목록에는 없습니다. 수신자, Teams 승인, 작업에 연결한 `nb_apply_decision`이 대상 단계에서 그대로 동작하는지는 검증하지 않았습니다. 에이전트는 만든 사람의 권한으로 동작하므로 운영에서는 어떤 계정으로 만들지 먼저 정합니다. |
| Fabric app 대시보드(1절) | Git 연동과 배포 파이프라인에서 App 항목은 `AppBackend` 정의(화면 빌드 묶음, 커넥터 구성, `rayfin.yml`)로 옮겨집니다. 빌드 묶음은 소스가 아니므로 앱 소스(엔터티 정의, 화면 코드)는 Git에 따로 둡니다. | 이 대시보드는 비밀 값을 쓰지 않습니다. 단계마다 `rayfin.yml`의 커넥터 `limits`가 그 단계의 작업 영역과 `lh_am`(`workspaceId`·`itemId`)을 가리키는지 확인하고, 공유 대상, 데이터를 읽는 권한(앱 소유자·보는 사람), 운영 App 항목을 소유할 계정을 정합니다. CLI만 쓴다면 `--workspace-id`로 그 단계의 작업 영역에 배포합니다. App 항목의 Git·배포 동작은 이 워크샵에서 검증하지 않았습니다([1절의 배포 구조](#엔터프라이즈-환경에서-fabric-app을-배포하는-구조)). |
| Connection `pg_contoso_am_pNNN` | 옮겨지지 않습니다. | 단계마다 따로 만듭니다. 운영에서는 개인 계정 대신 운영용 계정이나 Entra 인증을 씁니다([01장 5절](01-postgresql-pipeline.md#5-이론-외부-원천-연결-방식과-인증)). |

정리하면, Git과 배포가 맡는 것은 항목의 정의입니다. 데이터 적재, Connection과 자격 증명, 일정, 게시·승인, 앱 공유 같은 운영 설정은 배포 절차서에 단계별로 적어 둡니다.

## 5. 이론: 사내 설치형 Git만 쓸 수 있는 경우

Fabric Git 연동은 클라우드형 Azure DevOps, GitHub, GitHub Enterprise만 연결합니다. GitHub Enterprise Server 같은 설치형 Git만 허용되는 환경에서는 작업 영역을 Git에 직접 연결할 수 없으므로, 항목 정의를 파일로 꺼내 사내 Git에서 이력을 관리하고 사내 CI에서 Fabric API로 배포합니다.

1.  개발 작업 영역의 항목 정의를 Fabric CLI(`pip install ms-fabric-cli`, 명령 이름 `fab`)로 내보냅니다. `fab export ws-dev.Workspace/01_ingest_validate.Notebook -o <폴더>`처럼 항목별로 내보내거나 `-a`를 붙여 모든 항목을 내보냅니다. Notebook은 `.ipynb`나 `.py` 형식을 고를 수 있고, 민감도 레이블은 내보내지 않습니다.
2.  내보낸 폴더를 사내 Git에 커밋하고 Pull request로 검토합니다.
3.  사내 CI 실행기에서 서비스 주체나 관리 ID로 로그인하고(`fab auth login`), fabric-cicd나 `fab import`로 테스트·운영 작업 영역에 배포합니다. CI 실행기는 Fabric API(`api.fabric.microsoft.com`)와 Entra 로그인 주소로 나갈 수 있어야 합니다.

`fab export`로 내보낸 폴더 구조를 fabric-cicd가 그대로 읽는지는 이 워크샵에서 검증하지 않았습니다. 도입 전에 Notebook 하나로 내보내기 → 커밋 → 배포를 시험합니다. 이 방식에서는 작업 영역 화면에 Git 상태가 보이지 않으므로, 운영 작업 영역에서 직접 고치지 않도록 권한을 나누고 변경은 개발 작업 영역에서 내보낸 정의로만 반영합니다. Git 없이 배포 파이프라인만 쓸 수도 있지만, 그러면 코드 변경 이력은 남지 않습니다.

## 이 장의 완료 기준

- 강사가 시연한 Fabric app 대시보드가 `ops` 테이블 3개를 읽기만 하고, 보여 주는 숫자(승인 뒤 점검 대상 34건, 초과 0건, 주의 3건)가 05장 결과와 같다는 것을 확인했습니다. 앱을 공유할 때 앱 실행 권한과 데이터를 읽는 권한(앱 소유자·보는 사람)을 구분할 수 있습니다.
- 조직에서 Fabric app을 배포할 때 플랫폼 팀(템플릿, 테넌트 설정, 차단), 개발자(개발 작업 영역 배포), 배포 담당(배포 파이프라인, 단계별 비밀 값과 커넥터 확인, 공유)이 맡는 일을 구분할 수 있습니다.
- 작업 영역을 Git에 연결할 수 있는 역할(Admin)과 커밋·업데이트할 수 있는 역할(Contributor 이상), 필요한 테넌트 설정을 설명할 수 있습니다.
- 배포 파이프라인, 단계별 Git 브랜치, 공통 릴리스 커밋 가운데 본인 조직에 맞는 방식을 하나 골랐습니다.
- 4절의 표로 이 워크샵 항목마다 Git에 남는 것과 따로 챙길 것을 구분했습니다. 테이블 데이터, Connection 자격 증명, 실행 기록은 Git에 남지 않습니다.
- 사내 설치형 Git만 쓸 수 있을 때의 대안(Fabric CLI 내보내기 → 사내 Git → fabric-cicd 배포)과 도입 전에 검증할 점을 알고 있습니다.

## Troubleshooting

- 대시보드 숫자가 05장 결과와 다르면 앱이 읽는 작업 영역의 `ops` 테이블을 먼저 확인합니다. 앱 배포와 공유 문제는 [Fabric app 한도 대시보드의 Troubleshooting](../apps/limit-dashboard/README.md#troubleshooting)을 봅니다.
- 작업 영역 설정에 Git integration이 보이지 않거나 연결할 수 없으면 Git 연동 테넌트 설정과 작업 영역 Admin 권한을 확인합니다.
- 커밋이나 업데이트가 안 되면 Contributor 이상이고 모든 항목에 쓰기 권한이 있는지, Git 저장소에 쓰기 권한이 있는지 확인합니다.
- 업데이트나 배포 뒤 Notebook의 기본 Lakehouse가 다른 작업 영역을 가리키면 Notebook 설정의 Git 섹션에 있는 Lakehouse 자동 바인딩이나 대상 단계의 배포 규칙을 확인합니다.
- 배포 파이프라인으로 배포했더니 같은 이름의 항목이 두 개 생겼다면 두 단계의 항목이 짝으로 묶이지 않은 것입니다. 배포 전에 비교 화면에서 짝을 확인합니다.

## 공식 문서

- [Fabric apps 개요](https://learn.microsoft.com/en-us/fabric/apps/overview)·[첫 Fabric app 만들기](https://learn.microsoft.com/en-us/fabric/apps/create-app)·[Fabric app 커넥터](https://learn.microsoft.com/en-us/fabric/apps/connectors)·[Fabric app 공유](https://learn.microsoft.com/en-us/fabric/apps/share-app)
- [Fabric app 템플릿](https://learn.microsoft.com/en-us/fabric/apps/author-templates)·[개발·운영 배포 흐름](https://learn.microsoft.com/en-us/fabric/apps/dev-prod-workflow)·[Fabric app Git 연동](https://learn.microsoft.com/en-us/fabric/apps/source-control)·[함수 비밀 값](https://learn.microsoft.com/en-us/fabric/apps/manage-function-secrets)·[정적 호스팅과 접근](https://learn.microsoft.com/en-us/fabric/apps/hosting)·[App Metrics](https://learn.microsoft.com/en-us/fabric/apps/app-metrics)·[Fabric app 차단](https://learn.microsoft.com/en-us/fabric/governance/block-unblock-fabric-apps)·[Fabric apps FAQ](https://learn.microsoft.com/en-us/fabric/apps/faq)
- [Git 연동 개요](https://learn.microsoft.com/en-us/fabric/cicd/git-integration/intro-to-git-integration)·[Git 연동 권한과 과정](https://learn.microsoft.com/en-us/fabric/cicd/git-integration/git-integration-process)·[Git 연동 테넌트 설정](https://learn.microsoft.com/en-us/fabric/admin/git-integration-admin-settings)
- [CI/CD 배포 방식](https://learn.microsoft.com/en-us/fabric/cicd/manage-deployment)·[배포 파이프라인](https://learn.microsoft.com/en-us/fabric/cicd/deployment-pipelines/intro-to-deployment-pipelines)·[Variable Library](https://learn.microsoft.com/en-us/fabric/cicd/variable-library/variable-library-overview)
- [Notebook 소스 제어와 배포](https://learn.microsoft.com/en-us/fabric/data-engineering/notebook-source-control-deployment)·[Lakehouse Git 연동](https://learn.microsoft.com/en-us/fabric/data-engineering/lakehouse-git-deployment-pipelines)·[Pipeline CI/CD](https://learn.microsoft.com/en-us/fabric/data-factory/cicd-pipelines)·[Real-Time Intelligence Git 연동](https://learn.microsoft.com/en-us/fabric/real-time-intelligence/git-deployment-pipelines)
- [fabric-cicd](https://microsoft.github.io/fabric-cicd/latest/)·[Fabric CLI](https://microsoft.github.io/fabric-cli/)·[fab export](https://microsoft.github.io/fabric-cli/commands/fs/export/)

## 다음 단계

[07. 마무리](07-finish.md)
