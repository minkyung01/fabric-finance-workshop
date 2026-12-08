# 06. Fabric app 대시보드 (시연)

[목차](../README.md) \| 이전: [05. Operations agent](05-operations-agent.md) \| 다음: [07. 마무리](07-finish.md)

지금까지 파이프라인, Notebook, Ontology, Data agent, Operations agent를 본인 작업 영역에서 직접 만들고 고쳤습니다. 리스크 관리 담당자는 SQL이나 Notebook을 열지 않고 한도 점검 결과를 한 화면에서 보고 싶어 합니다. 이 장에서는 강사가 `ops` 결과를 Fabric app 대시보드로 배포해 공유하는 과정을 시연하고, 조직에서 Fabric app을 배포하는 구조를 그림으로 짚습니다.

Fabric app 대시보드 시연 → 조직의 앱 배포 구조 순서로 진행합니다. 참가자 실습은 없고 강사 시연 약 7분입니다.

이 장의 미션: 강사가 시연하는 대시보드의 숫자가 05장 승인 뒤 본인 결과와 같은지 확인하고, 앱을 공유할 때 앱 실행 권한과 데이터를 읽는 권한(앱 소유자·보는 사람)을 구분합니다.

## 시작 전 확인

- 이 장은 실습이 없습니다. 1절의 대시보드는 강사가 리허설 때 관리자 작업 영역에 배포해 둔 것이며, 참가자는 화면을 보기만 합니다. 워크샵 뒤 직접 배포해 보려면 [Fabric app 한도 대시보드](../apps/limit-dashboard/README.md)를 따릅니다.

## 1. 시연: Fabric app으로 한도 대시보드 배포

Fabric app은 TypeScript로 만든 웹 앱을 작업 영역의 App 항목으로 배포하는 기능입니다(미리 보기). 배포한 앱은 Fabric 로그인(Microsoft Entra)으로 열리고, 커넥터로 Lakehouse의 SQL 분석 엔드포인트 같은 Fabric 데이터를 읽습니다. 강사는 `ops` 스키마의 테이블 3개(`limit_check`, `option_eval`, `risk_event`)를 읽기만 하는 한도 대시보드를 명령줄 도구 `rayfin`으로 배포하고 공유하는 과정을 보여 줍니다. 배포하는 PC에 Node.js와 npm이 있어야 하고 테넌트 설정 Enable Fabric App Items (preview)를 켜야 하므로, 참가자는 따라 하지 않습니다.

| 순서 | 보여 줄 것 | 확인할 결과 |
|---|---|---|
| 1 | 리허설 때 배포해 둔 App 항목을 열어 요약, 주의·초과 대상, 리밸런싱안 비교, 위험 이벤트 네 영역을 봅니다. | 05장 승인 뒤 값이 보입니다. 기준일 2026-11-13, 점검 대상 34건, 초과 0건, 주의 3건이고 `LIM-BDST01-20261113`은 해소됨입니다. 그 작업 영역에서 05장 승인을 하지 않았다면 승인 전 값(35건, 초과 1건, 주의 2건, 이벤트 열림)이 보입니다. |
| 2 | 앱이 읽는 데이터 정의: `rayfin/connectors/limits/`의 엔터티 파일 3개(`LimitCheck.ts`, `OptionEval.ts`, `RiskEvent.ts`)와 `schema.ts` | 열 이름이 Notebook이 만드는 `ops` 테이블과 같고, 커넥터는 읽기(`read`)만 허용합니다. |
| 3 | `npx rayfin connector add`로 `lh_am` SQL 분석 엔드포인트를 읽기 전용 커넥터 `limits`로 추가하고, `npx rayfin up --workspace-id <작업 영역 ID>`로 배포합니다. | `rayfin.yml`에 커넥터 `limits`가 작업 영역 ID·`lh_am` 항목 ID와 함께 등록되고, 작업 영역에 App 항목이 생깁니다. |
| 4 | App 항목의 Share에서 공유할 사용자에게 앱 실행 권한(Run and interact)을 줍니다. | 기본 인증(앱 소유자 권한)에서는 보는 사람에게 `lh_am` 권한이 없어도 앱 소유자가 읽을 수 있는 데이터가 보입니다. 보는 사람의 권한으로 읽게 하려면 커넥터를 `--auth delegated`로 추가합니다. |

3번 순서의 `npx rayfin up` 결과입니다. Component results에서 `runtime`, `connectors`, `staticHosting`이 success이고 마지막에 `Project "limit-dashboard" is now deployed to Fabric!`이 나오면 배포된 것입니다. 이어서 Fabric 포털 주소와 앱 주소(`…fabricapps.net`)가 나옵니다.

<img src="../assets/screenshots/d06-rayfin-up.png" width="1000" alt="npx rayfin up 결과. 빨간 상자로 표시한 Component results(runtime, connectors, staticHosting success)와 deployed to Fabric 메시지" />

05장 승인 뒤 리허설에서 배포한 앱 화면입니다. 요약 카드(34건, 초과 0건, 주의 3건), OPT-S4 추천 행, `LIM-BDST01-20261113` 해소됨을 차례로 짚습니다.

<img src="../assets/screenshots/d06-app-dashboard.png" width="1000" alt="Fabric app 투자 한도 대시보드. 기준일 2026-11-13, 점검 대상 34건, 초과 0건, 주의 3건, 리밸런싱안 비교에서 OPT-S4 추천, 위험 이벤트 LIM-BDST01-20261113 해소됨" />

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

## 이 장의 완료 기준

- 강사가 시연한 Fabric app 대시보드가 `ops` 테이블 3개를 읽기만 하고, 보여 주는 숫자(승인 뒤 점검 대상 34건, 초과 0건, 주의 3건)가 05장 결과와 같다는 것을 확인했습니다. 앱을 공유할 때 앱 실행 권한과 데이터를 읽는 권한(앱 소유자·보는 사람)을 구분할 수 있습니다.
- 조직에서 Fabric app을 배포할 때 플랫폼 팀(템플릿, 테넌트 설정, 차단), 개발자(개발 작업 영역 배포), 배포 담당(배포 파이프라인, 단계별 비밀 값과 커넥터 확인, 공유)이 맡는 일을 구분할 수 있습니다.

## Troubleshooting

- 대시보드 숫자가 05장 결과와 다르면 앱이 읽는 작업 영역의 `ops` 테이블을 먼저 확인합니다. 앱 배포와 공유 문제는 [Fabric app 한도 대시보드의 Troubleshooting](../apps/limit-dashboard/README.md#troubleshooting)을 봅니다.

## 공식 문서

- [Fabric apps 개요](https://learn.microsoft.com/en-us/fabric/apps/overview)·[첫 Fabric app 만들기](https://learn.microsoft.com/en-us/fabric/apps/create-app)·[Fabric app 커넥터](https://learn.microsoft.com/en-us/fabric/apps/connectors)·[Fabric app 공유](https://learn.microsoft.com/en-us/fabric/apps/share-app)
- [Fabric app 템플릿](https://learn.microsoft.com/en-us/fabric/apps/author-templates)·[개발·운영 배포 흐름](https://learn.microsoft.com/en-us/fabric/apps/dev-prod-workflow)·[Fabric app Git 연동](https://learn.microsoft.com/en-us/fabric/apps/source-control)·[함수 비밀 값](https://learn.microsoft.com/en-us/fabric/apps/manage-function-secrets)·[정적 호스팅과 접근](https://learn.microsoft.com/en-us/fabric/apps/hosting)·[App Metrics](https://learn.microsoft.com/en-us/fabric/apps/app-metrics)·[Fabric app 차단](https://learn.microsoft.com/en-us/fabric/governance/block-unblock-fabric-apps)·[Fabric apps FAQ](https://learn.microsoft.com/en-us/fabric/apps/faq)

## 다음 단계

[07. 마무리](07-finish.md)
