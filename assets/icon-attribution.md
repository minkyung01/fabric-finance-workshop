# 구성도 아이콘 출처

[전체 구성](../README.md#전체-구성)

이 구성도는 [MS_WS_ChipBalance](https://github.com/SookBongnaver/MS_WS_ChipBalance)의 표현 방식(공식 제품 아이콘, 제품 경계, 정제·근거·사람 승인 흐름)을 따라 자산운용 투자 한도 업무의 Fabric 경로로 작성했습니다. [엔터프라이즈 Fabric app 배포 구조](../docs/06-fabric-app-dashboard.md#엔터프라이즈-환경에서-fabric-app을-배포하는-구조)(아래 표의 '배포 구조')도 같은 표현 방식과 아이콘 규칙을 따릅니다.

아이콘은 각 제품을 설명하는 아키텍처 문서 용도로 공식 배포 원본을 그대로 사용합니다. 색상·비율·방향을 변경하지 않았으며, 아이콘·제품 상표의 권리는 Microsoft에 있습니다. 아래 공식 페이지의 사용 조건을 따릅니다.

| 파일 (`icons/`) | 구성도 위치 | 공식 배포 원본 |
|---|---|---|
| `fabric.svg` | Microsoft Fabric · 배포 구조: 테넌트 설정 | Fabric `fabric_48_color.svg` |
| `onelake.svg` | OneLake · 배포 구조: OneLake 카탈로그 | Fabric `one_lake_48_color.svg` |
| `lakehouse.svg` | Lakehouse · 배포 구조: Fabric 데이터 | Fabric `lakehouse_64_item.svg` |
| `notebook.svg` | Notebook \| 승인 반영 | Fabric `notebook_64_item.svg` |
| `ontology.svg` | Ontology | Fabric `ontology_64_item.svg`, 공식 npm 배포본 8.2.0 |
| `graph.svg` | Graph | Fabric `graph_model_instance_64_item.svg` |
| `data-agent.svg` | Data agent | Fabric `data_agent_64_item.svg` |
| `eventhouse.svg` | Eventhouse | Fabric `event_house_64_item.svg` |
| `operations-agent.svg` | Operations agent | Fabric `operations_agent_64_item.svg` |
| `copilot.svg` | M365 Copilot | Fabric `copilot_48_color.svg` |
| `fabric-app.svg` | Fabric app \| 대시보드 · 배포 구조: 템플릿, 단계별 작업 영역, App Metrics | Fabric `fabric_apps_64_item.svg`, 공식 npm 배포본 12.0.0 |
| `workspace.svg` | 배포 구조: 작업 영역 역할 | Fabric `group_workspace_64_non-item.svg` |
| `postgresql.svg` | Azure Database for PostgreSQL | Azure `10131-icon-service-Azure-Database-PostgreSQL-Server.svg` |
| `users.svg` | 배포 구조: 개발자 | Azure `10230-icon-service-Users.svg` |
| `groups.svg` | 배포 구조: 앱 사용자 | Azure `10223-icon-service-Groups.svg` |
| `branch.svg` | 배포 구조: Git 저장소 | Azure `10782-icon-service-Branch.svg` |
| `application-insights.svg` | 배포 구조: Application Insights | Azure `00012-icon-service-Application-Insights.svg` |
| `teams.svg` | Teams | Microsoft Fluent UI `teams_48x1.svg` |

- [Microsoft Fabric icons 및 사용 조건](https://learn.microsoft.com/en-us/fabric/fundamentals/icons) · [공식 Icons.zip](https://raw.githubusercontent.com/microsoft/fabric-samples/main/docs-samples/Icons.zip) · [공식 @fabric-msft/svg-icons 배포본](https://www.npmjs.com/package/@fabric-msft/svg-icons)
- [Microsoft Azure architecture icons 및 사용 조건](https://learn.microsoft.com/en-us/azure/architecture/icons/)
- [Microsoft Teams 공식 제품 SVG](https://res-1.cdn.office.net/files/fabric-cdn-prod_20230815.002/assets/brand-icons/product/svg/teams_48x1.svg)

Ontology와 Fabric app을 제외한 Fabric 아이콘 10개는 공식 Icons.zip의 `v6.1.0/package/dist/svg/`(공식 `@fabric-msft/svg-icons` 6.1.0 배포본)와 bytes가 같습니다. Fabric app은 공식 `@fabric-msft/svg-icons` 12.0.0 배포본의 `package/svg/` 원본을 그대로 가져왔습니다. PostgreSQL은 Azure architecture icons zip의 `Icons/databases/` 원본(V24·V25 동일)과, Users·Groups·Branch·Application Insights는 같은 zip V24의 `Icons/identity/`·`Icons/general/`·`Icons/monitor/` 원본과, Teams는 위 공식 CDN 원본과 bytes가 같습니다. Ontology는 원본 출처를 기록한 MS_WS_ChipBalance의 `assets/icons/`에서 동일 bytes를 가져왔습니다. Fabric 배포 파이프라인 아이콘은 위 공식 Fabric 아이콘 배포본(6.1.0·12.0.0)에서 찾지 못해 배포 구조에서는 글자로만 표시합니다.

## 라이선스

`@fabric-msft/svg-icons` 배포본에 포함된 라이선스 고지입니다. 12.0.0 배포본에는 별도 LICENSE 파일이 없고 `package.json`에 같은 MIT 라이선스가 명시되어 있습니다.

``` text
MIT License

Copyright (c) 2025 Microsoft Corporation

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

## 편집·재생성

`tools/build_architecture.py`는 구성도마다 한 장면에서 SVG·Excalidraw·scene JSON을 함께 생성합니다(전체 구성 `architecture.*`, 배포 구조 `fabric-app-deploy.*`). 공식 SVG 아이콘은 data URL로 내장되어 외부 다운로드 없이 표시됩니다. `tools/render_architecture.ps1`은 그 SVG를 Microsoft Edge의 격리된 로컬 세션으로 PNG에 렌더링합니다(전체 구성 1600×1300, 배포 구조 1600×1080). 그림자·그라데이션·보조 글자색은 SVG·PNG에만 적용되며, Excalidraw에는 같은 도형과 배치가 단색 채움·검은 글자로 보존됩니다.

``` powershell
python .\tools\build_architecture.py
.\tools\render_architecture.ps1
.\tools\render_architecture.ps1 -Name fabric-app-deploy
```

Excalidraw는 <https://aka.ms/excalidraw>에서 편집할 수 있습니다. 구성도는 개념도이며 실제 실행 화면이 아닙니다.
