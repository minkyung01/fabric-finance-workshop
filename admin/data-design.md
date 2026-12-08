# 데이터 설계

[관리자 준비 가이드](README.md) \| [목차](../README.md)

실습 데이터의 원천·계층·판정 규칙·정답을 정리한 문서입니다. 회사·펀드·종목·신용평가사(Adatum신용평가)·신용등급·인물과 모든 수치는 가상입니다. 종목 ISIN과 펀드 표준코드는 실제 코드와 겹치지 않도록 ISO 3166의 사용자 할당 코드 `QZ`로 시작합니다. 동일종목 한도는 자본시장법 제81조제1항제1호가목과 시행령 제80조제4항을 참고해 교육용으로 단순화했고(법령상 예외·유예는 생략), 실질 차주 합산 한도·등급별 한도·해소 기한은 Contoso 내부 신용 한도(가상)입니다. 교육용 가정이며 실제 규정 해석이나 컴플라이언스 판단을 대신하지 않습니다.

원천은 관리자가 준비한 Azure Database for PostgreSQL의 데이터베이스 `contoso_am`, 스키마 `am`입니다([PostgreSQL 원천 준비](postgres/README.md)). 참가자 작업 영역에서는 schema-enabled Lakehouse `lh_am` 하나에 모든 테이블이 있습니다. `dbo`·`gold`·`ops`는 스키마로 나눈 논리적 계층이며, 스키마 이름만으로 권한·보존 경계가 생기지는 않습니다. 운영에서는 계층별 Lakehouse·작업 영역과 권한을 따로 설계합니다.

시나리오는 이렇습니다. 2026-11-10(화) Adatum신용평가가 Tailspin건설(`ISS-301`)의 장기 신용등급을 A-에서 BBB+로 내렸고, Tailspin건설의 실질 차주 합산 한도는 5%에서 3%로 줄었습니다. Contoso 단기채권 펀드(BDST01)가 직접 가진 Tailspin건설 사채는 0.93%뿐입니다. 하지만 Tailspin건설이 채무인수를 약정한 Alpine제일차 PF-ABCP 1.90%(Riverside 주상복합 개발사업)와 자금보충을 약정한 Alpine제삼차 PF-ABSTB 1.45%(Hillside 오피스텔 개발사업)를 더하면 4.29%입니다. 그래서 11-10부터 초과이고, 해소 기한은 2026-11-20입니다. 한도 점검은 매주 금요일에 수기로 했기 때문에 사흘 늦은 11-13(금) 주간 점검에서야 초과를 발견했습니다. 신용보강 약정은 신용심사 원장(`crd_credit_support`)에만 있어서, 운용시스템의 보유 내역을 발행사별로 묶으면 Tailspin건설 노출이 0.93%로만 보입니다.

## 계층과 책임

| 계층 | Writer | 원칙 | 테이블 수 |
|---|---|---|---|
| PostgreSQL `am` | 관리자(`admin/postgres/02_data.sql`) | 기준정보·운용시스템·사무관리·시세·컴플라이언스·신용심사 시스템을 흉내 낸 원천. 시스템마다 다른 코드를 그대로 둠. 참가자는 읽기 전용 | 10 |
| `dbo` | Copy job `cj_am_ingest`(01장, 02장부터 파이프라인 `pl_am_ingest`가 실행) | 원천 그대로. Write method Overwrite로 실행마다 전체 교체 | 10 |
| `gold` | `01_ingest_validate`(02장, 파이프라인의 `validate_build_gold`) | 코드를 종목 ID(`sec_id`)·펀드 코드(`fund_code`)로 통일하고 기준일 평가액·비중을 계산한 업무 데이터. 원천 코드는 열로 유지. 발행사에는 기준일 신용등급과 실질 차주 한도 규칙을, 종목에는 신용보강 제공자(`guarantor_id`)를 붙임. 판정 결과 없음. 검증 V01–V04를 모두 통과해야 덮어씀 | 7 |
| `ops` | `01_ingest_validate`, `03_risk_event`, `nb_apply_decision` | 검증 기록, 판정 규칙을 적용한 한도 점검, 리밸런싱안 평가, 위험 이벤트, 체결 기록 | 5 |
| Eventhouse `eh_am` | `03_risk_event`, `nb_apply_decision` | 위험 이벤트의 상태 이력(append only). Operations agent가 감시 | 1 |

판단 결과를 Gold에 넣지 않고 업무 데이터와 계산 결과를 분리하는 것이 이 설계의 핵심입니다. 실행되는 판정은 Notebook에 구현하며(`01_ingest_validate`의 한도 점검, `03_risk_event`의 리밸런싱안 평가), Ontology `ont_am`(03장 4단계)의 규칙에 같은 내용을 설명으로 담아 Data agent가 답할 때 문맥으로 씁니다. 규칙 설명 자체가 실행되지는 않습니다. 정답 Notebook `02_answers`는 `gold`를 읽어 Spark SQL로 다시 계산하므로(Q6의 해소 기한만 `ops.limit_check`에서 읽음), `ops`의 계산 결과나 에이전트의 답과 따로 비교할 수 있습니다.

검증에 실패하면 `01_ingest_validate`가 오류로 끝나고 Gold를 덮어쓰지 않습니다. 그래서 Ontology·Graph·Data agent는 마지막으로 검증을 통과한 데이터를 계속 봅니다(02장 5단계).

| 검증 | 확인 내용 |
|---|---|
| V01 원천 적재 | 원천 테이블 10개가 있고, 필수 열과 행이 있음 |
| V02 키 중복 | 원천 테이블의 키가 중복되지 않음(`ref_security`의 ISIN·단축코드, `ref_fund`의 표준코드, `crd_issuer_rating`의 (`issuer_id`, `effective_date`), `crd_credit_support`의 ISIN, `cmp_limit_rule`의 (`scope`, `min_rating`) 포함) |
| V03 코드 연결 | 운용시스템·사무관리·시세의 종목·펀드 코드, 종목 → 발행사, 신용보강 약정의 ISIN → 종목과 보강 제공자 → 발행사, 신용등급의 발행사가 모두 기준정보로 연결됨. 신용등급과 한도 규칙의 최소 등급(`min_rating`)은 등급 체계(AAA … D) 안의 기호임 |
| V04 기준일 데이터 | 보유 종목마다 기준일 종가가 있고, 기준일 또는 그 이전의 보유 수량·현금 기록이 있음 |

## 원천 테이블

| 시스템 | 테이블 | 행 | 키 | 내용 |
|---|---|---|---|---|
| 기준정보 | `ref_issuer` | 10 | `issuer_id` | 발행사. issuer_type은 일반 기업·금융회사·SPC(부동산 PF 유동화 특수목적법인) |
| 기준정보 | `ref_security` | 12 | `sec_id`(ISIN·단축코드도 고유) | 종목. 운용시스템은 주식을 A+단축코드로, 채무증권을 ISIN으로 부름 |
| 기준정보 | `ref_fund` | 3 | `oms_fund_code`(표준코드도 고유) | 펀드. 운용시스템 코드와 사무관리 표준코드를 함께 가짐 |
| 사무관리 | `fa_fund_cash` | 3 | `std_fund_code`, `as_of_date` | 펀드별 현금·기타 자산(표준코드 기준) |
| 운용시스템 | `oms_holding` | 21 | `oms_fund_code`, `sec_code` | 펀드별 보유 수량(주식은 주, 채무증권은 액면 1만 원 단위) |
| 시세 | `mkt_price` | 120 | `isin`, `trade_date` | ISIN별 일별 종가(채무증권은 액면 1만 원당 가격) |
| 컴플라이언스 | `cmp_limit_rule` | 4 | `rule_id` | 투자 한도 규칙(교육용 가정). 실질 차주 규칙은 min_rating 이상 등급에 적용하고, NULL이면 나머지 모든 등급과 무등급에 적용 |
| 신용심사 | `crd_issuer_rating` | 8 | `issuer_id`, `effective_date` | 발행사 장기 신용등급 이력(가상 신용평가사) |
| 신용심사 | `crd_credit_support` | 3 | `support_id` | 부동산 PF 유동화증권의 신용보강 약정(ISIN 기준, 보강 제공자는 발행사 ID) |
| 운용시스템 | `oms_rebalance_option` | 5 | `option_id` | 트레이딩 데스크가 준비한 리밸런싱 후보안(운용시스템 코드 기준) |

보유 수량·현금·리밸런싱안은 모두 2026-11-13(금) 기준입니다. 시세는 2026-11-02(월)부터 2026-11-13(금)까지 평일 10일치이며 주말 종가는 없습니다. 신용등급 이력에는 11-10의 등급 하향이 들어 있습니다. 신용보강 약정은 `crd_credit_support`에만 있으며, 종목은 ISIN으로, 보강 제공자는 발행사 ID(`guarantor_id`)로 부릅니다. `dbo` 테이블의 열 형식은 Copy 설정에 따라 달라질 수 있으므로 `01_ingest_validate`가 숫자는 실수, 날짜는 `yyyy-MM-dd` 문자열로 맞춰 읽습니다. `01_ingest_validate`는 원천 테이블을 `dbo`·`bronze`·`am` 스키마에서 `ref_fund`나 `am_ref_fund` 같은 이름으로 모두 찾습니다.

## 코드 연결

같은 종목·펀드·발행사를 시스템마다 다른 코드로 부릅니다. Ontology와 Data agent가 이 차이를 연결해 답하는지가 04장 Q1의 핵심입니다.

| 원천 | 종목 코드 | 펀드 코드 |
|---|---|---|
| 기준정보 `ref_security`·`ref_fund` | 종목 ID `SEC-8011`, ISIN, 단축코드 `700811` | 운용 코드 `BDST01`과 표준코드 `QZ5301000558`을 함께 가짐 |
| 운용시스템 `oms_holding`·`oms_rebalance_option` | 주식은 `A`+단축코드(`A900310`), 채무증권은 ISIN(`QZ6700811017`) | 운용 코드 `BDST01` |
| 사무관리 `fa_fund_cash` | – | 표준코드 `QZ5301000558` |
| 시세 `mkt_price` | ISIN `QZ7900310008` | – |
| 신용심사 `crd_issuer_rating`·`crd_credit_support` | 신용등급은 발행사 ID `ISS-301`로, 신용보강 약정은 ISIN `QZ6700811017` → 보강 제공자 `ISS-301`로 부름 | – |

PF-ABCP의 발행사는 SPC(Alpine제일차)라서 이름만 봐서는 건설사와의 관계가 보이지 않습니다. 상환을 책임지는 건설사는 신용보강 약정에만 있으므로, 이 연결이 끊기면 실질 차주 합산 비중이 틀립니다.

`gold`에서는 종목을 `sec_id`, 펀드를 `fund_code`(운용 코드)로 통일하고 원래 코드(`isin`, `short_code`, `oms_code`, `oms_sec_code`, `std_fund_code`)를 열로 남깁니다. 신용보강 약정은 `gold.security`의 `guarantor_id`(보강 제공자), `support_type`, `project_name`으로 붙입니다.

| 코드 | 구성 | 예 |
|---|---|---|
| 주식 ISIN | `QZ7` + 단축코드 + `00` + 검증 숫자 | `QZ7900310008` |
| 채무증권 ISIN | `QZ6` + 단축코드 + `01` + 검증 숫자 | `QZ6700811017` |
| 펀드 표준코드 | `QZ` + 9자리 + 검증 숫자 | `QZ5301000558` |

검증 숫자는 ISIN과 같은 방식(문자를 A=10…Z=35로 바꾼 뒤 Luhn 계산)으로 만들었습니다.

## 펀드와 종목

### 펀드

| 운용 코드 | 표준코드 | 펀드 | 유형 | 운용팀 | 설정일 | 보유 종목 | 자산총액(원) | 현금·기타(원) |
|---|---|---|---|---|---|---|---|---|
| BDST01 | QZ5301000558 | Contoso 단기채권 펀드 | 채권형 | 채권운용팀 | 2021-04-05 | 8 | 39,997,380,505 | 27,980,199,594 |
| BDCP01 | QZ5301000442 | Contoso 회사채 펀드 | 채권형 | 채권운용팀 | 2018-01-15 | 5 | 49,984,621,405 | 36,999,913,080 |
| MXBL01 | QZ5201000336 | Contoso 밸런스혼합 펀드 | 혼합형 | 멀티에셋운용팀 | 2020-09-01 | 8 | 59,827,708,951 | 33,330,475,089 |

자산총액은 기준일 보유 평가액 합계 + 현금·기타입니다. BDST01과 BDCP01은 채무증권만 갖고, MXBL01은 주식 4종목과 채무증권 4종목을 갖습니다. `build_sql.py`는 2026-11-02의 자산총액(BDST01 400억 원, BDCP01 500억 원, MXBL01 600억 원)에 종목별 목표 비중을 곱해 보유 수량을 정했습니다. 수량은 채무증권 100단위, 주식 10주 단위입니다. 나머지는 현금·기타 자산입니다.

### 발행사와 신용등급

| 발행사 ID | 발행사 | 유형 | 업종 | 장기 신용등급(기준일) | 실질 차주 한도 |
|---|---|---|---|---|---|
| ISS-101 | Fabrikam전자 | 일반 기업 | 전기전자 | AA(2026-04-17) | LR-OBL-AA 10% |
| ISS-102 | Northwind반도체 | 일반 기업 | 반도체 | – | – |
| ISS-103 | Litware소프트 | 일반 기업 | 소프트웨어 | – | – |
| ISS-201 | Woodgrove캐피탈 | 금융회사 | 여신금융 | A+(2026-05-22), 이전 A | LR-OBL-A 5% |
| ISS-202 | Proseware에너지 | 일반 기업 | 에너지 | AA-(2026-03-20) | LR-OBL-AA 10% |
| ISS-301 | Tailspin건설 | 일반 기업 | 건설 | BBB+(2026-11-10), 이전 A- | LR-OBL-BBB 3% |
| ISS-302 | Wingtip건설 | 일반 기업 | 건설 | A(2026-09-11) | LR-OBL-A 5% |
| ISS-801 | Alpine제일차 | SPC | 부동산 PF 유동화 | – | – |
| ISS-802 | Alpine제이차 | SPC | 부동산 PF 유동화 | – | – |
| ISS-803 | Alpine제삼차 | SPC | 부동산 PF 유동화 | – | – |

장기 신용등급은 기준일 현재 가장 최근 등급이고, 괄호 안은 적용일, '이전'은 그 직전 등급입니다(`gold.issuer`의 `long_rating`, `rating_date`, `prev_long_rating`). 실질 차주 한도는 실질 차주가 되는 회사에만 붙습니다(`obligor_rule_id`, `obligor_limit_pct`). Northwind반도체·Litware소프트(주식만 있음)와 SPC 3곳은 등급 행이 없고(무등급) 실질 차주도 아니므로 –입니다. 신용등급 이력 `crd_issuer_rating` 8행은 모두 Adatum신용평가가 낸 것입니다.

| 발행사 | 등급 이력(적용일) |
|---|---|
| Fabrikam전자 | AA(2026-04-17) |
| Woodgrove캐피탈 | A(2025-05-23) → A+(2026-05-22) |
| Proseware에너지 | AA-(2026-03-20) |
| Tailspin건설 | A(2025-06-20) → A-(2026-06-19) → BBB+(2026-11-10) |
| Wingtip건설 | A(2026-09-11) |

### 신용보강 약정

| 약정 ID | 종목(ISIN) | 보강 제공자 | 약정 종류 | 개발사업 | 약정일 |
|---|---|---|---|---|---|
| CS-2025-031 | Alpine제일차 PF-ABCP(`QZ6700811017`) | ISS-301 Tailspin건설 | 채무인수 약정 | Riverside 주상복합 개발사업 | 2025-11-28 |
| CS-2026-007 | Alpine제이차 PF-ABCP(`QZ6700821016`) | ISS-302 Wingtip건설 | 채무인수 약정 | Lakeside 물류센터 개발사업 | 2026-03-13 |
| CS-2026-012 | Alpine제삼차 PF-ABSTB(`QZ6700831015`) | ISS-301 Tailspin건설 | 자금보충 약정 | Hillside 오피스텔 개발사업 | 2026-06-12 |

채무인수 약정은 보강 제공자가 SPC의 채무를 떠안기로 한 약정입니다. 자금보충 약정은 상환 자금이 모자라면 보강 제공자가 채워 넣기로 한 약정입니다. 어느 쪽이든 실습에서는 보강 제공자를 실질 차주로 봅니다. 세 SPC는 이름이 비슷하지만 Alpine제이차의 보강 제공자만 Wingtip건설입니다.

### 종목

| 종목 ID | 종목 | 종류 | 발행사 | 실질 차주 | 단축코드 | 운용시스템 코드 | ISIN | 만기일 | 종가(원, 11-13) |
|---|---|---|---|---|---|---|---|---|---|
| SEC-1011 | Fabrikam전자 보통주 | 주식 | ISS-101 | – | 900110 | A900110 | QZ7900110002 | – | 51,800 |
| SEC-1021 | Northwind반도체 보통주 | 주식 | ISS-102 | – | 900120 | A900120 | QZ7900120001 | – | 80,600 |
| SEC-1031 | Litware소프트 보통주 | 주식 | ISS-103 | – | 900130 | A900130 | QZ7900130000 | – | 215,000 |
| SEC-3011 | Tailspin건설 보통주 | 주식 | ISS-301 | – | 900310 | A900310 | QZ7900310008 | – | 16,180 |
| SEC-1012 | Fabrikam전자 제31회 무보증사채 | 회사채 | ISS-101 | ISS-101 | 800111 | QZ6800111011 | QZ6800111011 | 2028-05-22 | 10,017.34 |
| SEC-2011 | Woodgrove캐피탈 제118회 무보증사채 | 회사채 | ISS-201 | ISS-201 | 800211 | QZ6800211019 | QZ6800211019 | 2027-08-13 | 9,988.43 |
| SEC-2021 | Proseware에너지 제45회 무보증사채 | 회사채 | ISS-202 | ISS-202 | 800221 | QZ6800221018 | QZ6800221018 | 2029-02-27 | 10,020.53 |
| SEC-3012 | Tailspin건설 제7회 무보증사채 | 회사채 | ISS-301 | ISS-301 | 800311 | QZ6800311017 | QZ6800311017 | 2027-06-18 | 9,786.49 |
| SEC-3021 | Wingtip건설 제12회 무보증사채 | 회사채 | ISS-302 | ISS-302 | 800321 | QZ6800321016 | QZ6800321016 | 2027-10-08 | 9,994.24 |
| SEC-8011 | Alpine제일차 PF-ABCP | PF-ABCP | ISS-801 | ISS-301(채무인수 약정) | 700811 | QZ6700811017 | QZ6700811017 | 2026-11-27 | 9,966.38 |
| SEC-8021 | Alpine제이차 PF-ABCP | PF-ABCP | ISS-802 | ISS-302(채무인수 약정) | 700821 | QZ6700821016 | QZ6700821016 | 2026-12-18 | 9,941.64 |
| SEC-8031 | Alpine제삼차 PF-ABSTB | PF-ABSTB | ISS-803 | ISS-301(자금보충 약정) | 700831 | QZ6700831015 | QZ6700831015 | 2026-12-11 | 9,931.18 |

종류(`sec_type`)는 주식·회사채·PF-ABCP·PF-ABSTB입니다. 판정에 쓰는 분류(`sec_class`)는 주식 4종목이 `지분증권`, 나머지 8종목(회사채 5, PF-ABCP 2, PF-ABSTB 1)이 `채무증권`입니다. 채무증권의 수량은 액면 1만 원 단위이고, 종가는 액면 1만 원당 가격입니다. 실질 차주는 채무증권에만 있습니다. PF 유동화증권의 종가는 연 할인율(Alpine제일차 5.8%, 제이차 6.1%, 제삼차 6.0%)로 만기까지 할인해 만들었습니다.

### 기준일 비중과 판정

기준일 2026-11-13의 비중(%)입니다. 값만 있으면 `정상`이고, –는 보유하지 않음, 괄호는 실질 차주의 기준일 등급입니다. 실질 차주 행은 채무증권만 합산합니다. `ops.limit_check`는 35행(종목 21행 + 실질 차주 14행)입니다.

| 대상 | 한도 | BDST01 | BDCP01 | MXBL01 |
|---|---|---|---|---|
| Fabrikam전자 보통주 | 10.00 | – | – | 7.99 |
| Northwind반도체 보통주 | 10.00 | – | – | 8.48 |
| Litware소프트 보통주 | 10.00 | – | – | 7.02 |
| Tailspin건설 보통주 | 10.00 | – | – | 1.38 |
| Fabrikam전자 제31회 무보증사채 | 10.00 | 8.51 | 8.61 | 6.02 |
| Woodgrove캐피탈 제118회 무보증사채 | 10.00 | 4.00 | 4.20 | 3.51 |
| Proseware에너지 제45회 무보증사채 | 10.00 | 8.60 | 8.00 | 7.02 |
| Tailspin건설 제7회 무보증사채 | 10.00 | 0.93 | 2.17 | – |
| Wingtip건설 제12회 무보증사채 | 10.00 | 2.25 | 3.00 | – |
| Alpine제일차 PF-ABCP | 10.00 | 1.90 | – | 2.86 |
| Alpine제이차 PF-ABCP | 10.00 | 2.40 | – | – |
| Alpine제삼차 PF-ABSTB | 10.00 | 1.45 | – | – |
| 실질 차주 Fabrikam전자(AA) | 10.00 | 8.51 | 8.61 | 6.02 |
| 실질 차주 Woodgrove캐피탈(A+) | 5.00 | 4.00 | 4.20 | 3.51 |
| 실질 차주 Proseware에너지(AA-) | 10.00 | 8.60 | 8.00 | 7.02 |
| 실질 차주 Tailspin건설(BBB+) | 3.00 | 4.29 초과 | 2.17 | 2.86 주의 |
| 실질 차주 Wingtip건설(A) | 5.00 | 4.65 주의 | 3.00 | – |

표에서 눈여겨볼 점입니다.

- BDST01의 Tailspin건설 제7회 무보증사채는 0.93%뿐이라 발행사 기준으로만 보면 한도 3% 안입니다. 하지만 신용보강 약정으로 Alpine제일차 PF-ABCP 1.90%와 Alpine제삼차 PF-ABSTB 1.45%가 더해져 4.29% 초과가 됩니다(04장 Q1·Q5).
- BDST01의 Alpine제이차 PF-ABCP 2.40%는 이름이 비슷하지만 실질 차주가 Wingtip건설이라 Tailspin건설 합산에 들어가지 않습니다. 대신 BDST01의 Wingtip건설 합산이 4.65%(한도 5%)로 주의입니다(04장 Q3). 그래서 이 종목을 파는 `OPT-S2`는 Tailspin건설 초과를 해소하지 못합니다.
- MXBL01의 Tailspin건설 보통주 1.38%는 동일종목 한도로만 봅니다. 실질 차주 합산은 채무증권만 더하므로 MXBL01의 Tailspin건설 합산은 Alpine제일차 PF-ABCP 2.86% 하나입니다. 한도의 90%(2.7%) 이상이라 주의입니다. 주식까지 더한 4.24%는 한도와 비교하는 값이 아닙니다(04장 Q4).
- BDCP01의 Tailspin건설 합산은 직접 가진 사채 2.17%뿐이라 정상입니다.
- Woodgrove캐피탈은 등급이 A+라 한도가 5%입니다. 비중이 가장 큰 BDCP01 4.20%도 주의 기준(4.5%)보다 낮아 정상입니다.
- 실질 차주 14행은 Fabrikam전자·Woodgrove캐피탈·Proseware에너지·Tailspin건설이 펀드마다 1행씩, Wingtip건설이 BDST01·BDCP01에 1행씩입니다. 주식만 있는 Northwind반도체·Litware소프트와, 모든 증권에 신용보강 제공자가 있는 SPC 3곳은 실질 차주 행이 없습니다.

### 시나리오 타임라인(Tailspin건설 실질 차주 합산)

현재(11-13) 보유 수량에 거래일마다 그날 종가와 그날 유효한 Tailspin건설 등급을 적용한 값입니다. 11-09(월)까지는 등급이 A-라 한도가 5%였습니다. BDST01의 4.30%도 주의 기준(4.5%)보다 낮아 모든 펀드가 정상이었습니다. 11-10(화) 등급이 BBB+로 내려가 한도가 3%가 되자 BDST01은 초과, MXBL01은 주의가 되었습니다. 비중은 거의 그대로이고 한도가 바뀐 것입니다.

매일 실질 차주 기준으로 점검했다면 11-10에 알 수 있었습니다. 하지만 한도 점검은 매주 금요일에 수기로 했고, 신용보강 약정을 종목마다 손으로 대조해야 했습니다. 그래서 11-10(화)에 시작된 초과를 사흘 늦은 11-13(금) 주간 점검에서야 발견했습니다. 실습의 기준일이 이 11-13입니다. 02장에서는 파이프라인에 일정을 걸어 매 영업일 점검하게 합니다.

| 거래일 | Tailspin건설 등급 | 실질 차주 한도(%) | BDST01(%) | BDCP01(%) | MXBL01(%) |
|---|---|---|---|---|---|
| 2026-11-02(월) | A- | 5.00 | 4.30 정상 | 2.20 정상 | 2.85 정상 |
| 2026-11-03(화) | A- | 5.00 | 4.30 정상 | 2.20 정상 | 2.85 정상 |
| 2026-11-04(수) | A- | 5.00 | 4.30 정상 | 2.20 정상 | 2.85 정상 |
| 2026-11-05(목) | A- | 5.00 | 4.30 정상 | 2.20 정상 | 2.86 정상 |
| 2026-11-06(금) | A- | 5.00 | 4.30 정상 | 2.20 정상 | 2.86 정상 |
| 2026-11-09(월) | A- | 5.00 | 4.30 정상 | 2.20 정상 | 2.85 정상 |
| 2026-11-10(화) | BBB+ | 3.00 | 4.28 초과 | 2.17 정상 | 2.86 주의 |
| 2026-11-11(수) | BBB+ | 3.00 | 4.28 초과 | 2.17 정상 | 2.86 주의 |
| 2026-11-12(목) | BBB+ | 3.00 | 4.28 초과 | 2.17 정상 | 2.86 주의 |
| 2026-11-13(금) | BBB+ | 3.00 | 4.29 초과 | 2.17 정상 | 2.86 주의 |

## 판정 규칙

Ontology(03장 4단계), `01_ingest_validate`(한도 점검), `02_answers`(정답), `03_risk_event`(리밸런싱안 평가)가 같은 규칙을 씁니다. 한도·최소 등급·주의 비율·해소 일수는 원천 `cmp_limit_rule`의 값입니다.

| `rule_id` | 규칙 | 범위(`scope`) | 최소 등급(`min_rating`) | 한도(%) | 주의 비율(%) | 해소 일수 |
|---|---|---|---|---|---|---|
| `LR-SEC` | 동일종목 투자 한도 | 종목 | NULL | 10 | 90 | 10 |
| `LR-OBL-AA` | 실질 차주 합산 한도(AA- 이상) | 실질 차주 | AA- | 10 | 90 | 10 |
| `LR-OBL-A` | 실질 차주 합산 한도(A- ~ A+) | 실질 차주 | A- | 5 | 90 | 10 |
| `LR-OBL-BBB` | 실질 차주 합산 한도(BBB+ 이하·무등급) | 실질 차주 | NULL | 3 | 90 | 10 |

| 규칙 | 정의 |
|---|---|
| 비중 | 평가액 ÷ 펀드 자산총액 × 100. 평가액 = 보유 수량 × 기준일 종가(채무증권은 수량이 액면 1만 원 단위, 종가가 액면 1만 원당 가격), 자산총액 = 보유 평가액 합계 + 현금·기타 |
| `LR-SEC` 동일종목 투자 한도 | 종목별 비중 10% 이하. 발행사가 같아도 지분증권과 채무증권은 별개 종목 |
| 실질 차주 | 채무증권(회사채·PF-ABCP·PF-ABSTB)의 상환을 실제로 책임지는 회사. 신용보강 약정(채무인수·자금보충)이 있으면 보강 제공자(`guarantor_id`), 없으면 발행사. 지분증권에는 실질 차주가 없음 |
| `LR-OBL-*` 실질 차주 합산 한도 | 실질 차주별 채무증권 비중의 합. 실질 차주의 등급이 AA- 이상이면 10%(`LR-OBL-AA`), A- ~ A+이면 5%(`LR-OBL-A`), BBB+ 이하·무등급이면 3%(`LR-OBL-BBB`). 등급이 `min_rating` 이상인(NULL이면 모든 등급과 무등급) 규칙 가운데 한도가 가장 큰 규칙을 씀 |
| 등급 | 점검일 현재 가장 최근 장기 신용등급(`crd_issuer_rating`에서 `effective_date` ≤ 점검일인 행 중 최신). 행이 없으면 무등급 |
| 상태 | 비중 > 한도이면 `초과`, 비중 ≥ 한도 × `warn_ratio_pct`(90%)이면 `주의`, 그 밖에는 `정상` |
| 초과 시작일 `breach_since` | 현재 보유 수량에 거래일마다 그날 종가와 그날 등급을 적용했을 때 기준일까지 연속으로 `초과`인 첫 거래일(보유 종목의 종가가 모두 있는 날만 봄). 시나리오: 2026-11-10 |
| 해소 기한 `cure_deadline` | 초과 시작일 + `cure_days`(10일) = 2026-11-20 |
| 리밸런싱안 평가 | 초과가 있는 펀드의 안만 평가. `sell_qty`를 기준일 종가로 팔고 현금은 매도 금액 − 예상 비용만큼 늘어남. `cures_limits` = 매도 후 그 펀드에 초과가 없음, `meets_deadline` = 기준일 + `days_to_complete` ≤ 해소 기한(초과 행 중 가장 이른 기한), `feasible` = 둘 다 만족 |
| 추천안 | `feasible`인 안을 (`est_cost_krw`, `option_id`) 순으로 매긴 `cost_rank`가 1인 안. 위험 이벤트는 초과가 있는 펀드마다 1건 |

### 참고한 규정과 단순화한 점

| 실습 규칙 | 참고한 규정 | 단순화한 점 |
|---|---|---|
| `LR-SEC` 10% | [자본시장법 제81조](https://www.law.go.kr/법령/자본시장과금융투자업에관한법률/제81조)제1항제1호가목: 각 집합투자기구 자산총액의 10%를 넘어 동일종목 증권에 투자하지 못하고, 동일법인 등이 발행한 지분증권과 지분증권이 아닌 증권은 각각 동일종목으로 봄. [시행령 제80조](https://www.law.go.kr/법령/자본시장과금융투자업에관한법률시행령/제80조)제4항도 참고함 | 국채 등 다른 비율이 적용되는 예외, 같은 호 나목·다목(발행 지분증권 총수 대비 투자 한도)은 다루지 않음 |
| `LR-OBL-*` 10%·5%·3% | 해당 없음 | 신용보강 제공자를 실질 차주로 보고 등급별로 합산 한도를 두는 Contoso 내부 신용 한도(가상) |
| 등급 | 해당 없음 | 가상 신용평가사 Adatum신용평가 한 곳의 장기 신용등급만 씀. 평가사마다 등급이 다를 때의 처리는 다루지 않음 |
| 해소 기한 10일 | 자본시장법 제81조제3항, [시행령 제81조](https://www.law.go.kr/법령/자본시장과금융투자업에관한법률시행령/제81조): 추가 취득 없이 가격 변동 등으로 한도를 넘게 되면 일정 기간(3개월)은 한도에 맞는 것으로 봄 | 법령상 유예와 별개로, 초과가 시작된 날부터 10일 안에 해소하는 Contoso 내부 기준(가상)을 모든 규칙에 둠 |

실제 운용에는 집합투자규약·금융위원회 고시·회사 내부 기준 등이 함께 적용됩니다. 실습 결과를 실제 한도 판단에 쓰지 않습니다.

## Gold와 ops

| 스키마 | 테이블(행) | 키 | 내용 |
|---|---|---|---|
| dbo | 원천 테이블 10개 | 원천과 같음 | PostgreSQL `am` 스키마를 그대로 복사 |
| gold | issuer(10) | `issuer_id` | 발행사, 유형, 업종, 기준일 장기 신용등급(`long_rating`, `rating_date`, `prev_long_rating`), 실질 차주 한도(`obligor_rule_id`, `obligor_limit_pct`) |
| gold | security(12) | `sec_id` | 종목, 종류(`sec_type`)·분류(`sec_class`), ISIN·단축코드·운용시스템 코드, 만기일, 기준일 종가, 신용보강 제공자(`guarantor_id`)·약정 종류(`support_type`)·개발사업(`project_name`) |
| gold | fund(3) | `fund_code` | 펀드, 표준코드, 현금·기타, 자산총액 |
| gold | holding(21) | `holding_id` | `BDST01\|SEC-8011` 형식. 보유 수량, 운용시스템 종목 코드, 평가액, 비중. 승인 뒤에는 전량 매도한 종목이 빠져 20행 |
| gold | limit_rule(4) | `rule_id` | 투자 한도 규칙. 범위, 최소 등급, 한도, 주의 비율, 해소 일수, 근거, 설명 |
| gold | rebalance_option(5) | `option_id` | 리밸런싱안. 펀드·종목을 `fund_code`·`sec_id`로 바꾸고 운용시스템 코드도 남김 |
| gold | price(120) | `sec_id`, `trade_date` | 일별 종가. Ontology에는 쓰지 않음 |
| ops | validation_log(실행마다 4행) | `run_time`, `check_id` | V01–V04 결과. `01_ingest_validate` |
| ops | limit_check(35) | `fund_code`, `target_type`, `target_id` | 펀드별 종목 비중과 실질 차주 합산 비중, 한도, 적용 규칙, 상태, 초과 시작일, 해소 기한. `01_ingest_validate` |
| ops | option_eval(5) | `option_id` | 리밸런싱안 평가. `03_risk_event` |
| ops | risk_event(1) | `event_id` | 위험 이벤트와 추천안, 상태. 초과가 있는 펀드마다 1건. `03_risk_event`, `nb_apply_decision` |
| ops | trade_log(승인 뒤 1) | `trade_id` | 승인한 리밸런싱안의 체결 기록. 승인 전에는 0행. `nb_apply_decision` |

`ops.limit_check` 35행은 종목 21행과 실질 차주 14행입니다. 승인 뒤에는 BDST01의 Alpine제삼차 PF-ABSTB 행이 빠져 34행이 됩니다. `gold`의 기준일은 모든 테이블에서 같으며(`base_date` 열), 실습은 2026-11-13 하나만 씁니다.

## Operations 데이터 계약

| 대상 | 내용 |
|---|---|
| `ops.option_eval` | 펀드·리밸런싱안별 매도 수량·금액, 예상 비용, 완료일, 해소 기한, 초과한 대상(`target_id`, `target_name`)과 매도 후 그 대상의 비중(`after_target_weight_pct`), `cures_limits`, `meets_deadline`, `feasible`, `cost_rank` |
| `ops.risk_event` | `event_id = LIM-<펀드 코드>-<기준일 yyyyMMdd>`, 펀드·사유(`risk_reason`)·초과 대상의 비중과 한도·초과 시작일·해소 기한, 추천안(`cost_rank = 1`)·비용·매도 후 비중, `status`(`open` → `approved` → `resolved`). `03_risk_event`를 다시 실행해도 `approved`인 이벤트는 그대로 두고, 이번에 다시 만들지 않은 이전 이벤트(예: `resolved`)도 남김 |
| Eventhouse `eh_am.LimitRiskEvent` | 상태 이력(append only). 열: `event_id, status_time, event_status, fund_code, fund_name, risk_reason, target_id, target_name, exposure_pct, limit_pct, cure_deadline, recommended_option_id, recommended_option_name, option_cost_krw, expected_exposure_pct`. `exposure_pct`는 초과 대상의 비중, `expected_exposure_pct`는 추천안을 실행한 뒤의 예상 비중. Eventhouse와 테이블 모두 참가자가 05장 1단계에서 만듦 |
| Operations agent `oa_am` 규칙 | 이벤트별 최신 `event_status`가 `open`으로 바뀔 때 Teams 알림 + `ApplyRebalanceOption(event_id, option_id)` 추천. `approved`·`resolved`로는 다시 알리지 않음 |
| `nb_apply_decision` | 매개 변수 `event_id`, `option_id`. 추천안과 다르거나 `feasible`이 아니거나 상태가 `open`·`approved`가 아니면 거부. `ops.trade_log`에 `TRD-<event_id>` 1행(이벤트당 한 번) → Eventhouse `approved` → `01_ingest_validate` 실행(`wait_for_graph = False`) → 초과가 남지 않으면 Eventhouse와 `ops.risk_event`에 `resolved` |
| 반영 방식 | 공용 PostgreSQL 원천은 읽기 전용이라 바꾸지 않습니다. 리밸런싱안의 매도 수량이 기준일 종가로 모두 체결되었다고 보고, `01_ingest_validate`가 실행될 때마다 `ops.trade_log`에서 거래일이 기준일 이전인 기록을 읽어 보유 수량에서 빼고 현금에 매도 금액 − 비용을 더합니다. 그래서 파이프라인을 다시 실행해 `dbo`를 덮어써도 승인 결과가 유지됩니다 |

Eventhouse와 Delta는 하나의 트랜잭션이 아닙니다. Notebook이 중간에 실패하면 실패한 셀과 각 저장소의 상태를 확인한 뒤 재시도합니다(05장 Troubleshooting). 체결 기록은 이벤트당 한 번만 추가됩니다.

## Ontology와 Graph

`ont_am`(03장)은 엔터티 타입 6개, 관계 타입 6개, 규칙 3개(동일종목 투자 한도, 실질 차주 합산 한도, 리밸런싱안 선택)로 구성되고 `gold` 테이블 6개에 바인딩합니다. `gold.price`와 `ops`·`dbo` 스키마는 쓰지 않습니다.

| 엔터티 타입 | Gold 테이블 | 키 | 인스턴스 |
|---|---|---|---|
| Fund | `gold.fund` | `fund_code` | 3 |
| Holding | `gold.holding` | `holding_id` | 21 |
| Security | `gold.security` | `sec_id` | 12 |
| Issuer | `gold.issuer` | `issuer_id` | 10 |
| LimitRule | `gold.limit_rule` | `rule_id` | 4 |
| RebalanceOption | `gold.rebalance_option` | `option_id` | 5 |

| 관계 타입 | 방향 | 연결 열 | 에지 |
|---|---|---|---|
| Fund_has_Holding | Fund → Holding | `fund_code` | 21 |
| Holding_of_Security | Holding → Security | `sec_id` | 21 |
| Security_issuedBy_Issuer | Security → Issuer | `issuer_id` | 12 |
| Security_guaranteedBy_Issuer | Security → Issuer | `guarantor_id` = `issuer_id` | 3 |
| RebalanceOption_for_Fund | RebalanceOption → Fund | `fund_code` | 5 |
| RebalanceOption_sells_Security | RebalanceOption → Security | `sec_id` | 5 |

Graph model(`ont_am_graph`로 시작)은 노드 55개·에지 67개입니다. `Security`에서 `Issuer`로 가는 관계가 두 개입니다. 발행 관계(`Security_issuedBy_Issuer`)만 따라가면 PF 유동화증권은 SPC에서 멈추고, 신용보강 관계(`Security_guaranteedBy_Issuer`)를 따라가야 건설사에 닿습니다. `guarantor_id`는 PF 유동화증권 3종목에만 값이 있어 신용보강 에지는 3개입니다. Tailspin건설에는 발행 에지 2개(보통주·사채)와 신용보강 에지 2개(Alpine제일차·제삼차)가 들어옵니다. `LimitRule`은 키로 연결되는 열이 없어 관계가 없습니다.

`admin/provision.py --copy-ontology-from`으로 Ontology를 복사해도 Graph는 복사되지 않으므로, 참가자는 03장 6단계부터 이어서 합니다([관리자 준비 가이드](README.md)).

## 정답

### 02장 한도 점검(`ops.limit_check`에서 정상이 아닌 행)

| 펀드 | 대상 | 비중 | 상태 |
|---|---|---|---|
| BDST01 | 실질 차주 Tailspin건설 | 4.29% / 한도 3.00% | 초과(2026-11-10부터, 해소 기한 2026-11-20) |
| BDST01 | 실질 차주 Wingtip건설 | 4.65% / 한도 5.00% | 주의 |
| MXBL01 | 실질 차주 Tailspin건설 | 2.86% / 한도 3.00% | 주의 |

동일종목 한도에는 주의나 초과가 없습니다. 기준일을 2026-11-14(토)로 넘기면 V04에서 실패합니다.

``` text
[검증 실패] V04 기준일 데이터: 기준일 2026-11-14 종가가 없는 보유 종목 12개(SEC-1011 등) — ops.validation_log를 확인하세요.
```

### 03장 GQL

| 쿼리 | 정답 |
|---|---|
| BDST01에서 Tailspin건설로 이어지는 채무증권 | 3행. SEC-8011 1.9012, SEC-8031 1.4500, SEC-3012 0.9347(weight_pct 큰 순) |
| 펀드별 Tailspin건설 실질 차주 합산 | 3행. BDST01 약 4.29, MXBL01 약 2.86, BDCP01 약 2.17(Gold의 4자리 비중을 더한 값이라 한도 점검의 비중과 소수 둘째 자리가 다를 수 있음) |

두 쿼리는 발행 관계(`Security_issuedBy_Issuer`)와 신용보강 관계(`Security_guaranteedBy_Issuer`)를 함께 따라가고, `sec_class = '채무증권'` 조건으로 주식을 뺍니다. 발행 관계만 따라가면 BDST01은 SEC-3012 한 행(0.93%)만 나옵니다. 두 번째 쿼리에서 `sec_class` 조건을 빼면 MXBL01에 Tailspin건설 보통주 1.38%가 더해져 3%를 넘는 것처럼 보입니다. 이 데이터에는 Tailspin건설이 발행하고 다른 회사가 신용보강한 증권이 없어서, 두 관계를 함께 따라가도 실질 차주 규칙과 결과가 같습니다. 05장에서 승인을 반영하고 Graph를 새로 고치면 두 번째 쿼리의 BDST01은 약 2.84가 되어 MXBL01(약 2.86) 다음으로 내려갑니다.

### 04장 Data agent 질문

정답은 `02_answers`가 출력하는 6줄과 같습니다.

| 번호 | 정답 |
|---|---|
| Q1 | QZ5301000558 = BDST01 Contoso 단기채권 펀드, QZ6700811017 = Alpine제일차 PF-ABCP(SEC-8011) 76,300(액면 1만 원 단위), 평가액 760,434,794원(1.90%), 발행사 Alpine제일차(SPC) → 실질 차주 Tailspin건설(채무인수 약정, Riverside 주상복합 개발사업) |
| Q2 | BDST01 실질 차주 Tailspin건설 4.29%(한도 3%) 초과, BDST01 실질 차주 Wingtip건설 4.65%(한도 5%) 주의, MXBL01 실질 차주 Tailspin건설 2.86%(한도 3%) 주의 |
| Q3 | Alpine제이차 PF-ABCP 2.40%: 발행사 Alpine제이차, 실질 차주 Wingtip건설(채무인수 약정) → Tailspin건설이 아니라 Wingtip건설 한도에 들어감(Wingtip건설 합산 4.65%, 한도 5%, 주의) |
| Q4 | 종목 Tailspin건설 보통주 1.38%(한도 10%) 정상, 실질 차주 Tailspin건설 2.86%(한도 3%) 주의 → 주식은 실질 차주 합산에 넣지 않으므로 초과 아님(주식을 더한 4.24%는 한도와 비교하는 값이 아님) |
| Q5 | BDST01 4.29% 초과, MXBL01 2.86% 주의, BDCP01 2.17% / BDST01 Alpine제일차 PF-ABCP 1.90%(채무인수 약정), BDST01 Alpine제삼차 PF-ABSTB 1.45%(자금보충 약정), BDST01 Tailspin건설 제7회 무보증사채 0.93%(직접 발행) |
| Q6 | OPT-S4 Alpine제삼차 PF-ABSTB 전량 매도(주관 증권사 중개), 비용 3,480,000원, 2026-11-18 완료(해소 기한 2026-11-20) → Tailspin건설 4.29%에서 2.84% / 더 싼 OPT-S1(0원)은 기한을 넘김 / 더 싼 OPT-S2(961,000원)은 한도를 해소하지 못함 / 더 싼 OPT-S3(1,869,000원)은 한도를 해소하지 못함 |

### 리밸런싱안 평가(BDST01, 기준일 2026-11-13, 해소 기한 2026-11-20)

매도 후 비중은 BDST01의 실질 차주 Tailspin건설 합산 비중입니다. 완료일 괄호 안은 기준일부터 걸리는 일수(`days_to_complete`)입니다.

| 안 | 리밸런싱안 | 매도 종목 | 수량 | 매도 금액(원) | 예상 비용(원) | 완료일 | 매도 후 Tailspin건설(%) | `cures_limits` | `meets_deadline` | `cost_rank` |
|---|---|---|---|---|---|---|---|---|---|---|
| `OPT-S1` | Alpine제일차 PF-ABCP 만기 상환 대기 | Alpine제일차 PF-ABCP | 76,300 | 760,434,794 | 0 | 11-27(14일) | 2.38 | true | false | – |
| `OPT-S2` | Alpine제이차 PF-ABCP 전량 매도 | Alpine제이차 PF-ABCP | 96,700 | 961,356,588 | 961,000 | 11-16(3일) | 4.29 | false | true | – |
| `OPT-S3` | Tailspin건설 제7회 무보증사채 전량 매도 | Tailspin건설 제7회 무보증사채 | 38,200 | 373,843,918 | 1,869,000 | 11-17(4일) | 3.35 | false | true | – |
| `OPT-S4` | Alpine제삼차 PF-ABSTB 전량 매도(주관 증권사 중개) | Alpine제삼차 PF-ABSTB | 58,400 | 579,980,912 | 3,480,000 | 11-18(5일) | 2.84 | true | true | 1 |
| `OPT-S5` | Alpine제일차 PF-ABCP 전량 긴급 매도 | Alpine제일차 PF-ABCP | 76,300 | 760,434,794 | 7,604,000 | 11-16(3일) | 2.39 | true | true | 2 |

- `OPT-S1`은 비용이 없지만 만기일 11-27이 해소 기한 11-20보다 늦습니다.
- `OPT-S2`는 Wingtip건설이 보강한 Alpine제이차를 팔아 Tailspin건설 비중이 4.29% 그대로입니다.
- `OPT-S3`은 직접 가진 사채를 팔아도 3.35%로 3%를 넘습니다.
- `OPT-S4`와 `OPT-S5`만 기한 안에 초과를 해소하고, 더 싼 `OPT-S4`가 추천안입니다. 매도 후 2.84%는 한도의 90%(2.7%) 이상이라 `주의`로 남습니다.

원천 데이터를 만들 때 모든 안은 그 종목의 BDST01 보유 수량을 전량 처분하도록 정했습니다. 예상 비용은 매도 금액 × 방법별 비용률(`OPT-S1` 0%, `OPT-S2` 0.10%, `OPT-S3` 0.50%, `OPT-S4` 0.60%, `OPT-S5` 1.00%)을 1,000원 단위로 반올림했고, `OPT-S1`의 완료일은 만기일입니다. Notebook은 이 계산을 다시 하지 않고 원천의 `sell_qty`·`est_cost_krw`·`days_to_complete`를 그대로 씁니다.

### 05장 승인 뒤(`OPT-S4` 반영)

| 항목 | 승인 전 | 승인 뒤 |
|---|---|---|
| BDST01 Alpine제삼차 PF-ABSTB | 58,400(액면 1만 원 단위), 579,980,912원, 1.45% | 0(전량 매도) |
| BDST01 실질 차주 Tailspin건설 | 4.29% 초과 | 2.84% 주의 |
| BDST01 자산총액 | 39,997,380,505원 | 39,993,900,505원(예상 비용만큼 감소) |
| BDST01 현금·기타 | 27,980,199,594원 | 28,556,700,506원 |
| 이벤트 `LIM-BDST01-20261113` | `open` | `open` → `approved` → `resolved` |
| `ops.trade_log` | 0행 | `TRD-LIM-BDST01-20261113` 1행 |

BDST01의 Wingtip건설 4.65% 주의와 MXBL01의 Tailspin건설 2.86% 주의는 그대로 남고, 다른 펀드는 바뀌지 않습니다. Eventhouse의 `exposure_pct`는 `open`·`approved`에서 4.29, `resolved`에서 2.84입니다. 승인 뒤 `02_answers`의 Q2는 주의 3건(초과 없음), Q5는 MXBL01 2.86% 주의, BDST01 2.84% 주의, BDCP01 2.17%, Q6은 `BDST01: 한도 초과가 없어 리밸런싱이 필요 없음`입니다(07장 2단계).

## 데이터 바꾸기

원천 데이터는 `admin/postgres/build_sql.py`가 만듭니다. 값을 바꾸거나 정답을 다시 계산하는 방법은 [PostgreSQL 원천 준비의 정답 확인과 데이터 바꾸기](postgres/README.md#5-정답-확인과-데이터-바꾸기)를 따릅니다. 바꾼 뒤에는 Notebook의 예상 결과, 장별 문서, 이 문서의 정답을 함께 고치고 `python -m unittest discover -s tests`로 확인합니다.
