# PostgreSQL 원천 DB 준비

[관리자 준비 가이드](../README.md) \| [목차](../../README.md)

01장의 외부 원천은 관리자가 준비한 Azure Database for PostgreSQL 유연한 서버(Flexible Server) 1대입니다. 관리자가 서버와 데이터베이스 `contoso_am`을 만들고 가상 운용 데이터를 적재한 뒤, 참가자마다 읽기 전용 로그인(실습자 ID와 같은 pNNN)을 나눠 줍니다. 참가자는 각자 Fabric에서 Connection을 만들고 파이프라인 Copy로 같은 데이터베이스를 읽어 본인 Lakehouse에 적재합니다.

모든 회사·펀드·종목·코드·신용등급·수치는 가상입니다. 표준코드의 국가 자리에는 ISO 3166 사용자 지정 코드 `QZ`를 써서 실제 코드와 겹치지 않게 했습니다. 한도 규칙은 교육용으로 단순화했고 실질 차주 합산 한도는 Contoso 내부 신용 한도(가상)이며, 실제 규정 해석을 대신하지 않습니다. 데이터 구조와 정답은 [데이터 설계](../data-design.md)를 봅니다.

## 미러링이 아니라 파이프라인으로 하는 이유

| 방식 | 이 실습에서 | 근거 |
|---|---|---|
| 미러링 | 쓰지 않음. 서버 하나는 Fabric에 한 번만 미러링할 수 있어 참가자마다 서버가 필요하고, Burstable 등급은 미러링을 지원하지 않습니다. | [미러링 FAQ](https://learn.microsoft.com/en-us/fabric/mirroring/azure-database-postgresql-mirroring-faq), [미러링 제한](https://learn.microsoft.com/en-us/fabric/mirroring/azure-database-postgresql-limitations) |
| OneLake 바로가기 | 쓰지 않음. 바로가기는 스토리지 계열 원본을 가리키며 PostgreSQL을 직접 대상으로 하지 않습니다. | [OneLake 바로가기](https://learn.microsoft.com/en-us/fabric/onelake/onelake-shortcuts) |
| 파이프라인 Copy | 사용. 연결 수만 충분하면 같은 데이터베이스에 여러 명이 붙을 수 있고 Burstable 서버도 쓸 수 있습니다. 인증은 Basic(사용자 이름·비밀번호)입니다. | [PostgreSQL 커넥터 개요](https://learn.microsoft.com/en-us/fabric/data-factory/connector-azure-database-for-postgresql-overview), [Copy 작업 설정](https://learn.microsoft.com/en-us/fabric/data-factory/connector-azure-database-for-postgresql-copy-activity) |

미러링·바로가기·Snowflake 연결과 인증 방식 비교는 01장의 이론 정리에서 다룹니다.

## 준비할 리소스

| 항목 | 값 |
|---|---|
| 서버 | Azure Database for PostgreSQL 유연한 서버, PostgreSQL 18, Burstable 등급, Premium SSD(`Premium_LRS`) 32 GiB, 고가용성 끔 |
| 크기 | 참가자 3명 이하는 `Standard_B1ms`(1 vCore, 2 GiB, 사용자 연결 35개), 4명 이상은 `Standard_B2s`(2 vCore, 4 GiB, 사용자 연결 414개). 참가자 한 명이 테이블 10개를 동시에 복사할 수 있으므로 연결 수를 기준으로 고릅니다([연결 한도](https://learn.microsoft.com/en-us/azure/postgresql/configure-maintain/concepts-limits)). |
| 지역 | 가능하면 Fabric 용량과 같은 지역(예: Korea Central) |
| 데이터베이스 | `contoso_am`, 스키마 `am`, 테이블 10개 |
| 역할 | `am_reader`(로그인 불가, `am` 스키마 읽기만), 참가자 로그인 pNNN(`am_reader`만 받음) |
| 네트워크 | 공용 액세스. 방화벽 규칙은 Azure 서비스 허용(`0.0.0.0`)과 관리자 IP. 아래 4단계에서 Fabric 접속을 리허설합니다. |
| 비용 | 서버가 실행 중인 동안 과금됩니다. 실습이 끝나면 6단계대로 삭제합니다. |

필요한 도구는 Azure CLI(`az`)와 `psql`입니다. 로컬에 `psql`이 없으면 Azure Cloud Shell을 써도 됩니다. Cloud Shell은 Azure 안에서 접속하므로 Azure 서비스 허용 규칙으로 들어갑니다. 이때 이 폴더의 SQL 파일을 Cloud Shell에 올려서 실행합니다.

## 1. 서버와 데이터베이스 만들기

서버 이름은 전 세계에서 고유해야 합니다. 아래 `fabric-psql-server`(리소스 그룹 `MAFabricHandsOn`)는 예시이므로 다른 환경에서는 겹치지 않는 이름으로 바꿉니다. 관리자 비밀번호는 참가자에게 알려 주지 않습니다.

``` text
az login --tenant <tenant-id>
az group create --name MAFabricHandsOn --location koreacentral
az postgres flexible-server create --resource-group MAFabricHandsOn --name fabric-psql-server --location koreacentral --admin-user amadmin --admin-password "<관리자 비밀번호>" --tier Burstable --sku-name Standard_B1ms --storage-type Premium_LRS --storage-size 32 --version 18 --public-access 0.0.0.0
az postgres flexible-server db create --resource-group MAFabricHandsOn --server-name fabric-psql-server --name contoso_am
az postgres flexible-server firewall-rule create --resource-group MAFabricHandsOn --server-name fabric-psql-server --name allowadmin --start-ip-address <관리자 공인 IP>
```

참가자가 4명 이상이면 `--sku-name Standard_B2s`로 만듭니다. Azure Portal에서 만들 때 Compute + storage의 Burstable이 비활성화되어 있으면 Storage type을 Premium SSD v2에서 Premium SSD로 바꾸고 High availability를 끈 뒤 다시 고릅니다. Premium SSD v2로는 Burstable 서버를 새로 만들 수 없고, 고가용성은 General Purpose와 Memory Optimized에서만 지원됩니다([Premium SSD v2 제한](https://learn.microsoft.com/en-us/azure/postgresql/compute-storage/concepts-storage-premium-ssd-v2)). 배포가 `SkuNotAvailable`(Specified SKU is not supported in this region)로 실패하면 그 구독은 해당 지역에서 그 SKU를 쓸 수 없는 상태입니다. 실패한 서버를 지우고 `az postgres flexible-server list-skus --location koreacentral -o table`로 쓸 수 있는 SKU를 확인한 뒤 다른 Burstable SKU(예: `Standard_B2ms`)나 다른 지역(예: `japaneast`)으로 다시 만듭니다. 서버를 다른 지역에 만들어도 Fabric 파이프라인은 그대로 붙습니다. `--public-access 0.0.0.0`은 Azure 안의 서비스에서 들어오는 접속을 허용하는 규칙입니다. 다른 테넌트의 Azure 서비스도 포함되므로 실습용 가상 데이터와 읽기 전용 로그인에만 씁니다.

확인할 결과: Azure Portal에서 서버의 상태가 Ready(사용 가능)이고, Databases에 `contoso_am`, Networking에 방화벽 규칙 두 개가 보입니다.

## 2. 스키마와 가상 데이터 적재

서버 관리자 계정으로 `contoso_am`에 접속해 두 파일을 순서대로 실행합니다. Azure PostgreSQL은 기본적으로 암호화 연결만 받으므로 `sslmode=require`를 붙입니다.

``` text
psql "host=fabric-psql-server.postgres.database.azure.com port=5432 dbname=contoso_am user=amadmin sslmode=require" -f admin/postgres/01_schema.sql
psql "host=fabric-psql-server.postgres.database.azure.com port=5432 dbname=contoso_am user=amadmin sslmode=require" -f admin/postgres/02_data.sql
```

`01_schema.sql`은 `am` 스키마와 테이블 10개, `am_reader` 역할과 읽기 권한을 만듭니다. 테이블을 지우고 다시 만들기 때문에 여러 번 실행해도 됩니다. `02_data.sql`은 가상 데이터를 넣습니다.

| 테이블 | 원천 시스템(가상) | 행 수 |
|---|---|---|
| `am.ref_issuer` | 기준정보: 발행사(일반 기업·금융회사·SPC) | 10 |
| `am.ref_security` | 기준정보: 종목(ISIN·단축코드. 운용시스템은 주식을 A+단축코드로, 채무증권을 ISIN으로 부름) | 12 |
| `am.ref_fund` | 기준정보: 펀드(운용시스템 코드·표준코드) | 3 |
| `am.fa_fund_cash` | 사무관리: 펀드별 현금·기타 자산(표준코드 기준) | 3 |
| `am.oms_holding` | 운용시스템: 펀드별 보유 수량(주식은 주, 채무증권은 액면 1만 원 단위) | 21 |
| `am.mkt_price` | 시세: ISIN별 일별 종가(채무증권은 액면 1만 원당 가격) | 120 |
| `am.cmp_limit_rule` | 컴플라이언스: 투자 한도 규칙(동일종목 1개, 등급별 실질 차주 3개) | 4 |
| `am.crd_issuer_rating` | 신용심사: 발행사 장기 신용등급 이력(가상 신용평가사) | 8 |
| `am.crd_credit_support` | 신용심사: 부동산 PF 유동화증권의 신용보강 약정(ISIN 기준, 보강 제공자는 발행사 ID) | 3 |
| `am.oms_rebalance_option` | 운용시스템: 리밸런싱 후보안(운용시스템 코드 기준) | 5 |

## 3. 참가자 로그인 만들기

참가자 ID와 같은 이름의 읽기 전용 로그인을 만듭니다. 서버 이름을 넣으면 배포용 CSV에 접속 주소가 함께 들어갑니다.

``` text
python admin/postgres/create_logins.py --participants p011-p022 --server fabric-psql-server
psql "host=fabric-psql-server.postgres.database.azure.com port=5432 dbname=contoso_am user=amadmin sslmode=require" -f admin/postgres/out/logins.sql
```

`admin/postgres/out/`에 세 파일이 생깁니다. 이 폴더는 Git에서 제외되어 있습니다.

| 파일 | 용도 |
|---|---|
| `logins.sql` | 참가자 로그인 생성 또는 비밀번호 재설정. 실행한 뒤 삭제합니다. |
| `drop_logins.sql` | 서버를 남겨 둘 때 실습 후 로그인 삭제 |
| `participant-logins.csv` | 참가자에게 나눠 줄 접속 정보(서버, 포트, 데이터베이스, 사용자, 비밀번호) |

접속 정보는 참가자에게 각자 따로 전달하고, 화면 공유나 단체 채팅에 올리지 않습니다. 비밀번호는 실행할 때마다 새로 만들어지므로, 이미 나눠 준 뒤에 다시 만들려면 `--force`를 붙여 실행하고 `logins.sql`을 다시 실행한 다음 새 정보를 전달합니다.

## 4. 참가자 권한과 Fabric 접속 확인

1.  참가자 로그인 하나(예: `p011`)로 접속해 확인 쿼리를 실행합니다.

    ``` text
    psql "host=fabric-psql-server.postgres.database.azure.com port=5432 dbname=contoso_am user=p011 sslmode=require" -f admin/postgres/03_check.sql
    ```

    확인할 결과: 첫 결과에 10개 테이블이 나오고 `result`가 모두 `OK`(`actual_rows`와 `expected_rows`가 같음)입니다. 마지막 결과의 `login`은 접속한 참가자 로그인이고 `can_write`는 `f`(false)입니다.

2.  관리자 작업 영역에서 01장 2–4단계(Lakehouse, 파이프라인과 Connection, Copy 실행)를 참가자 로그인으로 그대로 진행합니다. Connection 생성과 Copy 실행이 성공하면 Fabric에서 서버에 접속할 수 있는 것입니다.

Fabric 파이프라인이 Azure 서비스 허용 규칙으로 접속되는지는 이 교재에서 아직 검증하지 못했습니다. 행사 전에 반드시 2번으로 리허설합니다. 접속 오류가 나면 아래 순서로 판단합니다.

- 실습 시간에만 전체 허용 임시 규칙을 만들고, 끝나면 바로 지웁니다. 가상 데이터와 읽기 전용 로그인이라서 위험은 작지만 비밀번호가 유출되지 않게 관리합니다.

    ``` text
    az postgres flexible-server firewall-rule create --resource-group MAFabricHandsOn --server-name fabric-psql-server --name allowall-temp --start-ip-address 0.0.0.0 --end-ip-address 255.255.255.255
    az postgres flexible-server firewall-rule delete --resource-group MAFabricHandsOn --server-name fabric-psql-server --name allowall-temp --yes
    ```

- 공용 접속을 열 수 없는 환경이면 VNet 데이터 게이트웨이나 온프레미스 데이터 게이트웨이로 접속합니다. 이 구성은 이 교재 범위 밖이며 01장 이론 정리에서 선택지로만 소개합니다.

## 5. 정답 확인과 데이터 바꾸기

Notebook이 계산해야 할 기준일 한도 점검과 리밸런싱안 정답은 클라우드 접속 없이 확인할 수 있습니다.

``` text
python admin/postgres/build_sql.py --expected
```

데이터를 바꿀 때는 SQL 파일을 직접 고치지 않습니다. `build_sql.py`의 값을 고친 뒤 SQL을 다시 만들고, 2단계 두 파일을 다시 실행합니다. 이미 만든 로그인은 그대로 남고 권한도 다시 부여됩니다.

``` text
python admin/postgres/build_sql.py
python admin/postgres/build_sql.py --check
```

데이터를 바꾸면 [데이터 설계](../data-design.md)의 정답, Notebook `02_answers`의 정답표와 교재의 확인할 결과도 함께 맞춥니다. `python -m unittest discover -s tests`가 정답표와 SQL이 어긋나지 않았는지 확인합니다.

## 6. 종료 후 정리

실습이 끝나면 서버를 삭제합니다. 리소스 그룹을 실습 전용으로 만들었다면 그룹째 지웁니다.

``` text
az postgres flexible-server delete --resource-group MAFabricHandsOn --name fabric-psql-server --yes
az group delete --name MAFabricHandsOn --yes
```

다음 실습까지 서버를 남겨 둘 때는 `out/drop_logins.sql`로 참가자 로그인을 지우고, 임시 방화벽 규칙을 지운 뒤 서버를 중지합니다. 중지한 서버는 7일이 지나면 자동으로 다시 시작되어 과금되므로, 오래 쓰지 않을 서버는 삭제합니다.

``` text
psql "host=fabric-psql-server.postgres.database.azure.com port=5432 dbname=contoso_am user=amadmin sslmode=require" -f admin/postgres/out/drop_logins.sql
az postgres flexible-server stop --resource-group MAFabricHandsOn --name fabric-psql-server
```

배포한 `participant-logins.csv`와 `logins.sql`은 실습 후 삭제합니다.
