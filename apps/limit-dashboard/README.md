# Fabric app 한도 대시보드

[목차](../../README.md) | [06. Fabric app 대시보드 (시연)](../../docs/06-fabric-app-dashboard.md)

05장까지 만든 `lh_am`의 투자 한도 점검 결과를 Fabric app으로 배포해 한 화면에서 보는 간단한 대시보드입니다. 06장에서 강사가 약 7분 동안 시연하며, 참가자는 따라 하지 않아도 됩니다. 워크샵 뒤 본인 작업 영역에 직접 배포해 보려면 이 문서를 따릅니다.

이 폴더에는 앱 전체가 아니라 Fabric app 기본 템플릿에 덮어쓸 파일만 있습니다. `@microsoft/create-rayfin` 2.1.0의 `blankapp` 템플릿 위에서 형식 검사, 단위 테스트, 린트, 빌드를 통과하는 것까지 확인했고, 실제 Fabric에는 배포해 보지 않았습니다. 시작하기 전에 [실제 Fabric에서 확인하지 못한 것](#실제-fabric에서-확인하지-못한-것)을 먼저 봅니다.

## 화면 구성

앱은 `lh_am`의 SQL 분석 엔드포인트에서 `ops` 스키마의 테이블 3개를 읽기만 합니다. 데이터를 바꾸거나 Notebook을 실행하지 않습니다.

| 영역 | 읽는 테이블 | 보여 주는 것 |
|---|---|---|
| 요약 | `ops.limit_check` | 기준일, 점검 대상 수, 초과·주의 건수 |
| 주의·초과 대상 | `ops.limit_check` | 정상이 아닌 대상의 펀드, 비중과 한도, 상태, 해소 기한 |
| 리밸런싱안 비교 | `ops.option_eval` | 안마다 예상 비용, 완료 예정일, 매도 후 비중, 판정(추천·가능·한도 미해소·해소 기한 넘김) |
| 위험 이벤트 | `ops.risk_event` | 이벤트별 추천안, 비용, 예상 비중, 상태(열림·승인됨·해소됨) |

오른쪽 위 새로 고침 버튼을 누르면 세 테이블을 다시 읽습니다.

## 확인할 결과

기준일은 두 경우 모두 `2026-11-13`입니다. 05장에서 승인까지 마친 작업 영역이면 승인 뒤 값이 보입니다. 06장 시연 때도 관리자 작업 영역에서 05장 승인을 마쳤다면 참가자 결과와 같은 승인 뒤 값이 보입니다. 주의·초과 대상은 초과를 먼저, 같은 상태에서는 한도 대비 비중이 높은 순으로, 리밸런싱안은 예상 비용이 낮은 순으로 보여 줍니다.

| 영역 | 승인 전(04장까지) | 승인 뒤(05장 이후) |
|---|---|---|
| 요약 | 점검 대상 35건, 초과 1건, 주의 2건 | 점검 대상 34건, 초과 0건, 주의 3건 |
| 주의·초과 대상 | BDST01 Tailspin건설 4.29% / 3.00% 초과(해소 기한 2026-11-20), MXBL01 Tailspin건설 2.86% / 3.00% 주의, BDST01 Wingtip건설 4.65% / 5.00% 주의 | MXBL01 Tailspin건설 2.86% / 3.00% 주의, BDST01 Tailspin건설 2.84% / 3.00% 주의, BDST01 Wingtip건설 4.65% / 5.00% 주의 |
| 리밸런싱안 비교 | OPT-S1 해소 기한 2026-11-20 넘김, OPT-S2·OPT-S3 한도 미해소, OPT-S4 추천(비용 1순위, 3,480,000원), OPT-S5 가능(비용 2순위, 7,604,000원) | 승인 전과 같습니다. `03_risk_event`를 다시 실행하지 않기 때문입니다. |
| 위험 이벤트 | `LIM-BDST01-20261113` 열림, Tailspin건설 4.29% → 2.84%, 추천안 OPT-S4 | 같은 이벤트가 해소됨 |

`01_ingest_validate`는 실행할 때마다 `ops.limit_check`를 덮어씁니다. 승인 뒤에는 Alpine제삼차 PF-ABSTB를 모두 팔았으므로 그 종목 행이 빠져 34건이 됩니다.

## 이 폴더의 파일

| 파일 | 역할 |
|---|---|
| `rayfin/connectors/limits/LimitCheck.ts`, `OptionEval.ts`, `RiskEvent.ts` | `ops` 테이블 3개를 앱의 엔터티로 정의합니다. 열 이름은 Notebook이 만드는 테이블과 같습니다. |
| `rayfin/connectors/limits/schema.ts` | 세 엔터티를 묶어 `fabric-sqlanalytics` 커넥터의 읽기 전용 설정으로 내보냅니다. |
| `packages/frontend/src/lib/connectors.ts` | 커넥터 `limits`를 앱 클라이언트에 연결합니다. |
| `packages/frontend/src/lib/limits-data.ts` | 세 테이블을 한 번에 읽어 화면용 값으로 바꿉니다. |
| `packages/frontend/src/App.tsx` | 대시보드 화면입니다. |
| `packages/frontend/src/App.spec.tsx`, `Root.spec.tsx` | 승인 전·뒤 화면과 로그인 전 화면을 확인하는 단위 테스트입니다. |

커넥터 이름 `limits`는 `rayfin.yml`, `connectors.ts`, 앱 코드(`client.connectors.limits`)에서 모두 같아야 합니다.

## 시작 전 확인

- 05장까지 마친 작업 영역과 `lh_am`이 있습니다. `ops.limit_check`, `ops.option_eval`, `ops.risk_event`가 모두 있어야 합니다.
- 테넌트 관리자가 Fabric 관리 포털(Admin portal) → Tenant settings에서 Enable Fabric App Items (preview)를 켰습니다. 조직 전체 또는 배포하는 사람이 속한 보안 그룹에 켜 둡니다.
- 배포할 작업 영역에 Fabric 용량(또는 평가판)이 할당되어 있고, 배포하는 사람이 작업 영역 Contributor 이상입니다. 앱도 용량의 CU를 씁니다.
- Node.js 22.13.0 이상과 npm이 있고, 공용 npm 레지스트리에서 패키지를 받을 수 있습니다.
- 작업 영역 ID와 `lh_am`의 항목 ID를 압니다. Fabric에서 `lh_am`을 열었을 때 주소의 `/groups/` 뒤가 작업 영역 ID, `/lakehouses/` 뒤가 항목 ID입니다.

## 배포 순서

아래 명령은 Windows PowerShell 기준입니다. `<저장소>`는 이 워크샵 저장소를 내려받은 경로, `<작업 영역 ID>`와 `<lh_am 항목 ID>`는 위에서 확인한 값입니다.

1.  빈 폴더에서 템플릿으로 앱 프로젝트를 만들고 그 폴더로 이동합니다. 덮어쓸 파일이 이 버전에 맞춰져 있으므로 버전을 바꾸지 않습니다.

    ```powershell
    npx -y @microsoft/create-rayfin@2.1.0 --project-name limit-dashboard --template blankapp
    cd limit-dashboard
    ```

2.  커넥터 기능을 추가합니다.

    ```powershell
    npm run pack:add -- connectors
    ```

3.  Fabric에 로그인합니다. 브라우저가 열리면 작업 영역에 접근할 수 있는 계정으로 로그인합니다.

    ```powershell
    npx rayfin login
    ```

4.  `lh_am`의 항목 ID를 다시 확인합니다. 결과의 항목 ID가 앞에서 확인한 값과 같아야 합니다.

    ```powershell
    npx rayfin connector search "lh_am" --workspace-id <작업 영역 ID> --type fabric-sqlanalytics --json
    ```

5.  `lh_am`의 SQL 분석 엔드포인트를 읽기 전용 커넥터 `limits`로 추가합니다. `rayfin.yml`에 커넥터가 등록되고 `rayfin/connectors/limits/`에 `metadata.json`과 임시 `schema.ts`가 생깁니다.

    ```powershell
    npx rayfin connector add --type fabric-sqlanalytics --workspace-id <작업 영역 ID> --item-id <lh_am 항목 ID> --name limits --operations read
    ```

6.  5단계 출력의 Install the packages this connector needs 아래에 나온 `npm install` 명령을 그대로 복사해 실행합니다. 패키지 이름 뒤의 버전도 그대로 둡니다.
7.  이 폴더의 파일을 프로젝트에 덮어씁니다. 5단계가 만든 임시 `schema.ts`와 `connectors.ts`가 이 폴더의 파일로 바뀝니다.

    ```powershell
    Copy-Item -Recurse -Force <저장소>\apps\limit-dashboard\rayfin\* .\rayfin\
    Copy-Item -Recurse -Force <저장소>\apps\limit-dashboard\packages\* .\packages\
    ```

8.  `rayfin\connectors\limits\metadata.json`을 열어 스키마 `ops`의 `limit_check`, `option_eval`, `risk_event`가 있는지 확인합니다. 없으면 [Troubleshooting](#troubleshooting)을 봅니다.
9.  형식 검사, 단위 테스트, 린트를 실행합니다. 세 명령 모두 오류 없이 끝나야 합니다.

    ```powershell
    npm run typecheck
    npm test
    npm run lint
    ```

10. `lh_am`이 있는 작업 영역에 배포하고 상태를 확인합니다. 작업 영역을 지정하지 않으면 내 작업 영역(My workspace)에 배포될 수 있으니 `--workspace-id`를 꼭 붙입니다. 처음 배포는 몇 분 걸립니다.

    ```powershell
    npx rayfin up --workspace-id <작업 영역 ID>
    npx rayfin up status
    ```

11. `up status`의 Portal 주소를 열거나 작업 영역에서 App 항목을 열어 [확인할 결과](#확인할-결과)와 비교합니다.
12. 다른 사람에게 보여 주려면 Fabric에서 App 항목을 열고 Share를 눌러 공유할 사용자를 지정합니다. 여러 사람에게 한꺼번에 배포하려면 org app에 넣는 방법도 있습니다. 화면만 보면 되는 사람에게는 앱 실행 권한(Run and interact)만 줍니다. 작업 영역 구성원은 기본으로 이 권한이 있습니다. 앱 소유자 권한으로 읽는 `lh_am`은 공유 화면의 관련 항목 목록에 나오지 않습니다.

## 누구의 권한으로 읽나요

`fabric-sqlanalytics` 커넥터의 기본 인증은 앱 소유자 권한(`application`)입니다. 앱을 여는 사람이 `lh_am`에 권한이 없어도, 앱 소유자가 읽을 수 있는 데이터는 화면에 나옵니다. 보는 사람마다 자기 권한으로 읽게 하려면 5단계에 `--auth delegated`를 붙입니다. 이때는 보는 사람에게도 `lh_am` SQL 분석 엔드포인트의 읽기 권한이 있어야 합니다. 실제 환경에서는 공유 범위와 함께 어느 방식을 쓸지 먼저 정합니다.

## 실제 환경에서 배포하려면

위 순서는 한 사람이 작업 영역 하나에 바로 배포하는 방법입니다. 조직에서 개발·테스트·운영 작업 영역을 나눠 배포하는 구조는 [06장의 엔터프라이즈 배포 구조](../../docs/06-fabric-app-dashboard.md#엔터프라이즈-환경에서-fabric-app을-배포하는-구조)에 있습니다. 이 대시보드에 적용할 때는 아래를 먼저 정합니다.

- 이 폴더를 덮어쓴 프로젝트 전체를 앱 소스로 Git 저장소에 두고, `rayfin up`으로는 개발 작업 영역에만 배포합니다.
- 테스트·운영 작업 영역으로는 배포 파이프라인이나 `npx rayfin up --workspace-id <작업 영역 ID>`로 옮깁니다. CLI로 옮길 때는 `rayfin.yml`의 커넥터 `limits`(`workspaceId`·`itemId`)를 그 단계의 작업 영역과 `lh_am`으로 바꾼 뒤 배포하고, 배포 파이프라인으로 옮길 때도 커넥터가 그 단계를 가리키는지 확인합니다.
- 운영 App 항목을 어떤 계정이 소유할지 정합니다. 기본 인증(앱 소유자 권한)에서는 그 계정이 읽을 수 있는 데이터가 화면에 나옵니다.

## Troubleshooting

- PowerShell에서 `npm run pack:add -- connectors`의 `--` 뒤 인수가 전달되지 않으면 `npm.cmd run pack:add -- connectors`로 실행합니다.
- `metadata.json`에 `ops` 테이블이 없거나 화면에 한도 데이터를 읽지 못했다는 오류가 나오면, `lh_am`에서 `03_risk_event`까지 실행했는지 확인합니다. Notebook 실행 직후에는 SQL 분석 엔드포인트에 새 테이블이 늦게 보일 수 있으니 몇 분 뒤 5단계를 다시 실행합니다.
- `SELECTION_REQUIRED` 오류는 조회가 `select([...])`로 시작하지 않을 때 납니다. `limits-data.ts`를 고쳤다면 모든 조회 앞에 `select`가 있는지 확인합니다.
- `client.connectors.limits`가 없다는 형식 오류는 커넥터 이름이 다를 때 납니다. 5단계의 `--name`, `rayfin.yml`, `connectors.ts`가 모두 `limits`인지 확인합니다.
- 배포 중 The built bundle is not parseable JavaScript 오류가 나면 엔터티 파일의 데코레이터(`@entity()`, `@role(...)`)가 변환되지 않은 것입니다. 1단계의 버전(2.1.0)으로 만든 프로젝트인지, `packages\frontend\vite.config.ts`의 데코레이터 설정(`decoratorVersion`)을 지우지 않았는지 확인합니다.
- 앱 항목을 만들 수 없거나 `rayfin up`이 권한 오류로 멈추면 Enable Fabric App Items (preview) 테넌트 설정과 작업 영역 역할(Contributor 이상)을 확인합니다.
- 공유받은 사람이 앱을 열 수 없으면 App 항목에서 그 사람에게 앱 실행 권한(Run and interact)을 줬는지 확인합니다.
- `npm run dev`로 로컬에서 띄운 화면에서는 커넥터가 동작하지 않습니다. 화면은 배포한 App 항목에서 확인합니다.

## 실제 Fabric에서 확인하지 못한 것

아래는 이 폴더를 만들 때 실제 Fabric에서 확인하지 못했습니다. 리허설 때 한 번 배포해 확인합니다.

- 스키마를 쓰는 Lakehouse(`lh_am`)에 커넥터를 추가했을 때 `metadata.json`에 `ops` 스키마 테이블이 잡히는지
- `date`·`timestamp` 열이 날짜로 오는지 문자열로 오는지(앱은 두 경우 모두 `YYYY-MM-DD`로 맞춥니다)
- `npx rayfin up`으로 App 항목이 만들어지고 위 결과가 그대로 보이는지
- 앱 실행 권한(Run and interact)만 받은 사용자가 앱 소유자 권한으로 데이터를 보는지
- 배포 파이프라인으로 테스트·운영 작업 영역에 옮긴 App 항목의 커넥터 `limits`가 그 단계의 `lh_am`을 가리키는지

## 공식 문서

- [Fabric apps 개요](https://learn.microsoft.com/en-us/fabric/apps/overview)
- [첫 Fabric app 만들기](https://learn.microsoft.com/en-us/fabric/apps/create-app)
- [Fabric app 커넥터](https://learn.microsoft.com/en-us/fabric/apps/connectors)
- [Fabric app 공유](https://learn.microsoft.com/en-us/fabric/apps/share-app)
- [개발·운영 배포 흐름](https://learn.microsoft.com/en-us/fabric/apps/dev-prod-workflow)
- [Fabric app Git 연동](https://learn.microsoft.com/en-us/fabric/apps/source-control)
