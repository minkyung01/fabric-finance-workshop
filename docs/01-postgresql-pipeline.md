# 01. PostgreSQL 원천과 파이프라인 적재

[목차](../README.md) \| 이전: [00. 시나리오와 실습 순서](00-scenario.md) \| 다음: [02. Notebook 검증과 파이프라인 운영](02-notebook-operations.md)

관리자가 준비한 원천 DB(Azure Database for PostgreSQL)에 본인 계정으로 Connection을 만들고, 파이프라인의 Copy job 작업으로 원천 테이블 10개를 본인 Lakehouse에 적재합니다. 마지막에 같은 원천을 미러링이나 바로가기로 연결하는 방법, Snowflake 연결, 인증 방식(비밀번호·키 쌍·Entra)을 이론으로 비교합니다.

작업 영역 확인 → Lakehouse 만들기 → 파이프라인과 Connection 만들기 → Copy 실행·결과 확인 → 이론 정리 순서로 진행합니다. 실습 약 18분, 이론 약 7분입니다.

이 장의 미션: 원천 DB의 무엇을 어떤 계정과 인증으로 읽어 어디에 썼는지 설명합니다. 이 실습에서 미러링이나 바로가기 대신 파이프라인을 쓴 이유도 설명할 수 있어야 합니다.

## 시작 전 확인

- 관리자에게 받은 실습 계정과 참가자 번호(pNNN)
- 관리자에게 따로 받은 원천 DB 접속 정보: 서버 주소(`<서버 이름>.postgres.database.azure.com`), 데이터베이스 `contoso_am`, 사용자 이름(참가자 번호와 같음), 비밀번호. 접속 정보는 화면 공유나 단체 채팅에 올리지 않습니다.

| 구성 | 준비하는 사람 | 이 장에서 |
|---|---|---|
| 원천 DB `contoso_am`(Azure Database for PostgreSQL), 참가자별 읽기 전용 로그인 | 관리자 | 본인 로그인으로 읽기만 합니다. |
| 본인 작업 영역 `ws-pNNN`, Notebook 4개 | 관리자 | 있는지 확인만 합니다. |
| Lakehouse `lh_am`, 파이프라인 `pl_am_ingest`, 원천 Connection | 참가자 | 직접 만듭니다. |

다른 참가자의 작업 영역에서는 아무것도 실행하지 않습니다. 원천 DB는 모든 참가자가 함께 쓰지만 읽기 전용이라 서로 영향을 주지 않습니다.

## 1. Fabric 접속과 작업 영역 확인

1.  브라우저에서 <https://app.fabric.microsoft.com>을 열고 실습 계정으로 로그인합니다.
2.  왼쪽 Workspaces / 작업 영역을 누르고 본인 작업 영역 `ws-pNNN`을 엽니다.
3.  오른쪽 위 Workspace settings / 작업 영역 설정을 누르고 왼쪽 목록에서 Workspace type / 작업 영역 유형을 누릅니다.

    예상 결과: Current workspace type이 Fabric이고, Details에 관리자가 안내한 용량 이름과 SKU가 보입니다. Trial이나 Pro로 표시되면 Ontology·Data agent·Operations agent 단계를 진행할 수 없으니 관리자에게 알립니다. 확인했으면 X로 설정 창을 닫습니다.

4.  작업 영역 목록에 관리자가 미리 넣어 둔 아래 항목이 있는지 확인합니다.

| 항목 | 종류 | 쓰는 장 |
|---|---|---|
| `01_ingest_validate` | Notebook | 02 (파이프라인이 실행) |
| `02_answers` | Notebook | 04 |
| `03_risk_event` | Notebook | 05 |
| `nb_apply_decision` | Notebook | 05 (Operations agent가 실행하므로 직접 실행하지 않음) |

예상 결과: Notebook 4개가 있습니다. 없다면 관리자에게 준비를 요청합니다. Eventhouse `eh_am`은 05장에서 직접 만듭니다. Notebook 이름은 바꾸지 않습니다. `nb_apply_decision`이 `01_ingest_validate`를 이름으로 찾아 실행하기 때문입니다.

## 2. Lakehouse 만들기

1.  본인 작업 영역에서 + New item을 누르고 `Lakehouse`로 검색해 Lakehouse를 선택합니다.
2.  Name에 `lh_am`을 입력하고 Location이 본인 작업 영역인지 확인합니다.
3.  Lakehouse schemas / 스키마 사용을 켠 뒤 Create를 누릅니다. 기본으로 켜져 있으면 그대로 둡니다.

    <img src="../assets/screenshots/d01-new-lakehouse.png" width="546" alt="New Lakehouse 창. Name에 lh_am이 입력되어 있고, 빨간 상자로 표시한 Lakehouse schemas가 선택되어 있습니다." />

4.  생성된 `lh_am`의 왼쪽 Explorer에서 Tables 아래에 `dbo` 스키마가 있는지 확인합니다.

예상 결과: 본인 작업 영역에 Lakehouse `lh_am`과 같은 이름의 SQL analytics endpoint가 생깁니다. Tables에는 아직 데이터가 없습니다. `gold`·`ops` 스키마는 02장의 Notebook이 만듭니다.

## 3. 파이프라인과 원천 Connection 만들기

복사는 Copy assistant(복사 도우미)로 만듭니다. 원천 연결 → 테이블 선택 → 대상 Lakehouse 지정 → 검토 순서의 마법사입니다. 마법사를 마치면 작업 영역에 복사 설정을 담은 Copy job 항목이 생기고, 파이프라인에는 그 Copy job을 실행하는 Copy job 작업이 놓입니다. 복사만 할 거면 Copy job 하나로도 되지만, 02장에서 이 파이프라인에 검증 Notebook을 이어 붙이고 일정과 실패 진단을 걸기 위해 파이프라인으로 감쌉니다.

1.  본인 작업 영역에서 + New item을 누르고 `Pipeline`으로 검색해 Pipeline(한국어 UI: 파이프라인)을 선택합니다. Name에 `pl_am_ingest`를 입력하고 Create를 누릅니다.

2.  빈 캔버스의 Start with guidance에서 Copy data assistant를 누릅니다. 보이지 않으면 위쪽 Home 탭의 Copy data ▾ → Use copy assistant를 누릅니다. 왼쪽에 Choose data source → Choose data → Choose data destination → Settings → Map to destination → Review + save 단계가 있는 창이 열립니다(창 제목은 Copy job으로 보입니다).

    <img src="../assets/screenshots/d01-pipeline-start.png" width="820" alt="새 파이프라인의 빈 캔버스. Start with guidance 아래 빨간 상자로 표시한 Copy data assistant 카드가 있습니다." />

3.  Choose data source에서 `PostgreSQL`로 검색하고 Azure Database for PostgreSQL을 선택합니다. 이름이 비슷한 PostgreSQL database(일반)가 아닙니다.

    <img src="../assets/screenshots/d01-copy-source.png" width="1000" alt="Choose data source 단계. 검색어 post로 PostgreSQL database와 Azure Database for PostgreSQL이 보이고, 빨간 상자로 표시한 Azure Database for PostgreSQL을 고릅니다." />

4.  Create new connection을 선택하고 아래처럼 입력한 뒤 Connect(또는 Next)를 누릅니다.

    | 항목 | 입력 |
    |---|---|
    | Server | 관리자에게 받은 서버 주소(`<서버 이름>.postgres.database.azure.com`) |
    | Database | `contoso_am` |
    | Connection name | 다른 참가자와 구분되게 `pg_contoso_am_pNNN`(pNNN은 본인 번호) |
    | Data gateway | (none). 원천이 공용 접속을 허용하므로 게이트웨이가 필요 없습니다. |
    | Authentication kind | Basic |
    | Username / Password | 본인 번호(pNNN) / 관리자에게 받은 비밀번호 |
    | Privacy Level | None(기본값 그대로) |

    Use encrypted connection은 선택된 상태로 둡니다. Azure Database for PostgreSQL은 기본적으로 암호화 연결만 받습니다. Version을 고르는 항목이 보이면 2.0을 고릅니다. 맨 아래 on-premises·VNet 게이트웨이 확인란은 선택하지 않습니다.

    <img src="../assets/screenshots/d01-copy-connection.png" width="1000" alt="Connect to data source 화면. 서버 주소 일부는 가렸습니다. Database contoso_am, Connection name pg_contoso_am_pNNN 형식, Data gateway (none)이 입력되어 있고, 빨간 상자로 표시한 Authentication kind Basic, Username, Password와 Use encrypted connection이 보입니다." />

5.  Choose data에서 `am` 스키마의 테이블 10개를 모두 선택하고 Next를 누릅니다. 아래에 이어지는 `information_schema` 등 다른 스키마는 선택하지 않습니다. 신용등급 이력과 신용보강 약정은 신용심사 원장의 `am.crd_issuer_rating`·`am.crd_credit_support`에 있습니다.

    `am.ref_issuer`, `am.ref_security`, `am.ref_fund`, `am.fa_fund_cash`, `am.oms_holding`, `am.mkt_price`, `am.cmp_limit_rule`, `am.crd_issuer_rating`, `am.crd_credit_support`, `am.oms_rebalance_option`

    <img src="../assets/screenshots/d01-copy-choose-data.png" width="1000" alt="Choose data 단계. 빨간 상자로 표시한 am 스키마 테이블 10개가 선택되어 있고, 그 아래 information_schema 테이블은 선택되지 않았습니다. 오른쪽에 am.oms_holding 미리 보기가 있습니다." />

6.  Choose data destination 아래쪽 OneLake catalog / OneLake 카탈로그 목록에서 Type이 Lakehouse인 본인 `lh_am`을 선택합니다. 같은 목록의 원천 Connection(Type AzurePostgreSQL)이나 위쪽 New Fabric item의 Lakehouse(새로 만들기)를 고르지 않습니다.

    <img src="../assets/screenshots/d01-copy-destination.png" width="1000" alt="Choose data destination 단계. 아래 OneLake catalog 목록에서 빨간 상자로 표시한 Type Lakehouse의 lh_am 행을 고릅니다. 소유자와 위치는 가렸습니다." />

    Connection settings에 Lakehouse name `lh_am`과 본인 작업 영역 이름이 보이면 Connection (optional)은 (none) 그대로 두고 Next를 누릅니다. (none)이면 본인 권한으로 Lakehouse에 씁니다.

7.  Settings에서 아래처럼 설정하고 Next를 누릅니다.

    | 항목 | 설정 |
    |---|---|
    | Read method | Full copy. 기본값 Incremental copy는 처음 한 번만 전체를 복사하고 이후에는 바뀐 행만 가져오므로, 실행할 때마다 원천 전체를 다시 읽는 이 실습과 맞지 않습니다. |
    | Destination root folder | Tables |
    | Write method | Overwrite. 다른 값이면 Edit write method에서 바꿉니다. Append로 두면 다시 실행할 때마다 행이 한 번 더 쌓여 02장 검증의 V02 키 중복에서 실패합니다. |

    <img src="../assets/screenshots/d01-copy-settings.png" width="1000" alt="Copy job의 Settings 단계. 빨간 상자로 표시한 Read method Full copy가 선택되어 있고, Destination root folder는 Tables, 빨간 상자로 표시한 Write method는 Overwrite입니다." />

8.  Map to destination에서 대상 테이블 이름과 스키마는 기본값을 그대로 두고 Next를 누릅니다. 02장의 Notebook이 `dbo`·`bronze`·`am` 스키마에서 `ref_fund`나 `am_ref_fund` 같은 이름을 모두 찾습니다.
9.  Review + save에서 원천 Azure Database for PostgreSQL → 대상 `lh_am`(Lakehouse), Full copy / Overwrite destination, 테이블 10개인지 확인하고 Save를 누릅니다. Advanced settings는 바꾸지 않습니다. 실행은 4단계에서 직접 합니다.

10.  `pl_am_ingest` 캔버스에 Copy job 작업이 생깁니다. 작업을 선택하고 아래 Settings 탭의 Connection이 비어 있으면 Copy job 연결을 만듭니다. 비어 있으면 파이프라인이 저장되지 않습니다. Connection 목록에서 Browse all(또는 More)을 누르고 Copy job을 고른 뒤, Authentication kind는 Organizational account로 두고 본인 계정으로 로그인해 Connect를 누릅니다. 이 연결은 파이프라인이 작업 영역의 Copy job 항목을 실행할 때 쓰는 것으로, 앞에서 만든 PostgreSQL Connection과 다릅니다.
11.  Workspace가 본인 작업 영역이고 Copy job에 마법사가 만든 항목(예: `CopyJob_1`)이 선택되어 있는지 확인하고, 도구 모음의 저장 아이콘으로 저장합니다.

    <img src="../assets/screenshots/d01-copyjob-activity.png" width="704" alt="pl_am_ingest 캔버스에 빨간 상자로 표시한 Copy job 작업이 있고, 아래 Settings 탭에서 빨간 상자로 표시한 Connection에 Copy job 연결이 선택되어 있습니다. Workspace와 Copy job 항목도 선택되어 있고, 계정명과 작업 영역 이름은 가렸습니다." />

예상 결과: 파이프라인이 저장되고, 작업 영역 항목 목록에 Copy job 항목이 하나 생깁니다. Full copy·Overwrite 같은 복사 설정은 이 Copy job 항목에 들어 있습니다. 바꿀 일이 있으면 Settings 탭의 Copy job 옆 Open으로 열어 고칩니다.

Connection은 작업 영역이 아니라 만든 사용자에게 속합니다. 다른 사람이 이 파이프라인을 실행하거나 고치려면 Manage connections and gateways에서 그 Connection을 공유해야 합니다.

## 4. Copy 실행과 결과 확인

1.  도구 모음의 Run을 누릅니다. 저장 확인 창이 나오면 Save and run을 누릅니다.
2.  캔버스 아래 Output 탭에서 작업별 Activity status가 In progress → Succeeded로 바뀔 때까지 기다립니다. 보통 1–3분 걸립니다. Copy job 작업 이름 위에 마우스를 올리면 나오는 Details(상세) 아이콘이나, Copy job 항목을 열었을 때의 실행 기록에서 테이블별 행 수를 볼 수 있습니다.
3.  `lh_am`을 열고 Explorer의 Tables에서 …→ Refresh를 누릅니다.

예상 결과: Tables 아래에 원천 테이블 10개가 생겼습니다. 테이블을 누르면 미리 보기가 열립니다.

| 원천 테이블 | 행 | 원천 테이블 | 행 |
|---|---|---|---|
| `am.ref_issuer` | 10 | `am.ref_security` | 12 |
| `am.ref_fund` | 3 | `am.fa_fund_cash` | 3 |
| `am.oms_holding` | 21 | `am.mkt_price` | 120 |
| `am.cmp_limit_rule` | 4 | `am.crd_issuer_rating` | 8 |
| `am.crd_credit_support` | 3 | `am.oms_rebalance_option` | 5 |

이 단계까지는 데이터를 옮기기만 했습니다. 데이터가 맞는지 검증하고 업무용 테이블로 만드는 일은 02장에서 같은 파이프라인에 Notebook 작업을 이어 붙여 합니다.

## 5. 이론: 외부 원천 연결 방식과 인증

### 연결 방식 비교

| 방식 | 동작 | Azure Database for PostgreSQL | Snowflake |
|---|---|---|---|
| 미러링 | 원본의 변경을 거의 실시간으로 OneLake에 Delta 테이블로 복제합니다. Fabric에서는 읽기 전용입니다. | 유연한 서버를 지원합니다. 서버 하나는 Fabric에 한 번만 미러링할 수 있고, Burstable 등급은 지원하지 않으며, 원본 서버에 미러링용 설정이 필요합니다. | 지원합니다. |
| 바로가기 | 데이터를 복사하지 않고 다른 저장소의 테이블·파일을 가리킵니다. | 직접 지원하지 않습니다. 바로가기는 ADLS·S3 같은 저장소 계열을 대상으로 합니다. | Snowflake가 Iceberg 형식으로 저장한 테이블은 바로가기로 연결해 Fabric에서 읽을 수 있습니다. |
| 파이프라인 Copy(이 실습) | 정한 일정이나 조건에 복사하고, 이어서 검증 Notebook 같은 다음 작업을 실행합니다. | 지원합니다. 인증은 Basic입니다. | 지원합니다. |
| Copy job | 여러 테이블의 전체·증분 복사를 설정 화면만으로 구성합니다. | 지원합니다. 인증은 Basic입니다. | 지원합니다. |

이 실습이 미러링 대신 파이프라인을 쓴 이유: 참가자 여러 명이 서버 한 대를 함께 쓰기 때문입니다. 미러링은 서버당 하나만 가능합니다. 운영 환경에서는 아래 기준으로 고릅니다.

- 운영 DB의 최신 상태를 변환 없이 분석에 바로 쓰려면 미러링을 고려합니다.
- 데이터가 이미 저장소에 Delta·Iceberg 같은 열린 형식으로 있으면 복사 없이 바로가기로 연결합니다.
- 적재 → 검증 → 변환을 한 흐름으로 묶고 일정·실패 처리를 관리해야 하면 파이프라인을 씁니다. 02장에서 이 부분을 실습합니다.

### 인증 방식 비교

| 원천과 연결 | 인증 방식 | 참고 |
|---|---|---|
| Azure Database for PostgreSQL — 파이프라인·Copy job 커넥터 | Basic(사용자 이름·비밀번호) | 이 실습의 방식입니다. 게이트웨이 없음·온프레미스 데이터 게이트웨이·VNet 데이터 게이트웨이를 쓸 수 있습니다. |
| Azure Database for PostgreSQL — 미러링 | Basic(PostgreSQL 인증), Organizational account(Entra 인증) | |
| Snowflake — 커넥터(파이프라인 등) | Snowflake(사용자 이름·비밀번호), Microsoft Account, Key-pair | |
| Snowflake — 미러링 | 사용자 이름·비밀번호, Entra SSO, Key Pair | |

- 비밀번호(Basic): 설정이 가장 간단합니다. 원천 DB에 읽기 전용 계정을 따로 만들고 필요한 스키마만 권한을 줍니다. 이 실습의 참가자 로그인이 이 방식입니다.
- 키 쌍(Key-pair): Snowflake 사용자에 공개 키를 등록하고 Fabric 연결에는 개인 키(설정했다면 암호도)를 넣습니다. 비밀번호가 필요 없어 사람이 아닌 서비스 계정에 적합합니다. 개인 키의 보관 위치와 교체 절차를 정해 둡니다.
- Entra(조직 계정·SSO): 회사 계정으로 인증하므로 DB에 비밀번호를 따로 두지 않고, 계정 잠금·조건부 액세스 같은 회사 정책이 그대로 적용됩니다.
- 네트워크: 원천이 공용 접속을 막아 두었으면 VNet 데이터 게이트웨이(Azure 가상 네트워크 안의 원천)나 온프레미스 데이터 게이트웨이(사내망의 원천)를 씁니다. 인증 방식과 별개로 정합니다.

## 이 장의 완료 기준

본인 작업 영역에 스키마 사용 Lakehouse `lh_am`과 파이프라인 `pl_am_ingest`가 있고, Copy 실행이 Succeeded입니다. `lh_am`의 Tables에 원천 테이블 10개가 있고 행 수가 표와 같습니다. Copy job의 Write method가 Overwrite입니다.

## Troubleshooting

- Connection을 만들 때 접속 오류가 나면 서버 주소의 오타, 사용자 이름(본인 번호)과 비밀번호를 확인합니다. 다른 참가자도 같은 오류라면 원천의 방화벽 설정 문제이므로 관리자에게 알립니다.
- `permission denied` 오류는 `am` 스키마가 아닌 다른 테이블을 골랐거나, 관리자가 아직 로그인 권한을 주지 않은 경우입니다.
- `remaining connection slots are reserved` 같은 연결 수 초과 오류가 나면 1–2분 뒤 다시 실행합니다. 계속되면 관리자에게 알립니다.
- Tables에 테이블이 보이지 않으면 Tables의 …→ Refresh를 누릅니다. Copy가 Succeeded인데도 없으면 대상이 본인 `lh_am`인지 확인합니다.
- 행 수가 두 배이면 Write method가 Append인 상태로 두 번 실행한 것입니다. Copy job 항목을 열어 Edit write method에서 Overwrite로 바꾸고 다시 실행합니다.
- 파이프라인이 저장되지 않으면 Copy job 작업의 Settings 탭에서 Connection이 비어 있지 않은지 확인합니다(3단계 10번).
- 작업 영역을 열었는데 "Unable to complete the action because this Fabric capacity is currently paused"가 보이면 용량이 일시 중지된 상태입니다. 관리자에게 알립니다.

## 공식 문서

- [Azure Database for PostgreSQL 커넥터의 지원 기능·인증·게이트웨이](https://learn.microsoft.com/en-us/fabric/data-factory/connector-azure-database-for-postgresql-overview)
- [PostgreSQL Copy 작업 설정](https://learn.microsoft.com/en-us/fabric/data-factory/connector-azure-database-for-postgresql-copy-activity)
- [Copy assistant로 Copy 작업 만들기](https://learn.microsoft.com/en-us/fabric/data-factory/copy-data-activity)
- [파이프라인의 Copy job 작업과 Copy job 연결](https://learn.microsoft.com/en-us/fabric/data-factory/copy-job-activity)
- [Lakehouse 대상의 Table action](https://learn.microsoft.com/en-us/fabric/data-factory/connector-lakehouse-copy-activity)
- [PostgreSQL 미러링](https://learn.microsoft.com/en-us/fabric/mirroring/azure-database-postgresql)·[미러링 FAQ](https://learn.microsoft.com/en-us/fabric/mirroring/azure-database-postgresql-mirroring-faq)·[미러링 제한](https://learn.microsoft.com/en-us/fabric/mirroring/azure-database-postgresql-limitations)
- [OneLake 바로가기](https://learn.microsoft.com/en-us/fabric/onelake/onelake-shortcuts)·[Snowflake Iceberg 테이블 연결](https://learn.microsoft.com/en-us/fabric/onelake/onelake-iceberg-snowflake)
- [Snowflake 커넥터](https://learn.microsoft.com/en-us/fabric/data-factory/connector-snowflake-overview)·[Snowflake 미러링](https://learn.microsoft.com/en-us/fabric/mirroring/snowflake)
- [VNet 데이터 게이트웨이](https://learn.microsoft.com/en-us/data-integration/vnet/overview)·[온프레미스 데이터 접근](https://learn.microsoft.com/en-us/fabric/data-factory/how-to-access-on-premises-data)

## 다음 단계

[02. Notebook 검증과 파이프라인 운영](02-notebook-operations.md)
