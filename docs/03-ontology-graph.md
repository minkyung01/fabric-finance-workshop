# 03. Ontology와 Graph

[목차](../README.md) \| 이전: [02. Notebook 검증과 파이프라인 운영](02-notebook-operations.md) \| 다음: [04. Data agent와 M365 Copilot](04-data-agent-m365.md)

02장의 Gold 테이블에는 데이터만 있습니다. “BDST01은 Tailspin건설에 실제로 얼마나 노출됐나?”에 답하려면 데이터 사이의 관계와 업무 규칙을 알아야 합니다. 펀드 → 보유 종목 → 종목 → 발행사·신용보강 제공자로 이어지는 관계, SPC Alpine제일차가 발행한 PF-ABCP의 상환을 Tailspin건설이 책임진다는 신용보강 약정(신용심사 원장), 운용시스템 코드 `A900310`과 ISIN `QZ7900310008`이 같은 종목이라는 사실, 실질 차주 한도를 판정하는 기준이 그것입니다. 이 장에서는 이것을 Ontology로 정의하고 Graph에 적재해 관계를 경로로 탐색합니다.

Ontology 만들기 → Ontology agent로 초안 만들기(Plan) → 미리 보기와 적용(Act) → 업무 규칙 추가 → 바인딩과 데이터 확인 → Graph 적재 → GQL로 실질 차주 노출 탐색 순서로 진행합니다. 실습 약 26분입니다.

이 장의 미션: BDST01의 Tailspin건설 실질 차주 합산 4.29%를 Graph 경로(펀드 → 보유 종목 → 종목 → 발행사·신용보강 제공자)로 다시 구하고, 이름이 비슷한 Alpine제이차 PF-ABCP가 왜 빠지는지와 그 경로의 엔터티·키·관계가 어느 Gold 테이블·열에 바인딩됐는지 설명합니다.

## 시작 전 확인

- 02장을 마쳐 `lh_am`의 Tables → gold에 테이블 7개가 있습니다.
- 작업 영역 Contributor 이상 권한이 필요합니다. 테넌트 설정은 관리자가 미리 켜 둡니다. + New item에 Ontology (preview)가 없거나 Ontology agent가 응답하지 않으면 관리자에게 알립니다.

Ontology는 데이터를 복사하지 않고 Lakehouse 테이블에 바인딩만 합니다. Graph는 따로 적재하는 Graph model이라서 데이터가 바뀌면 새로 고쳐야 최신 값이 보입니다.

이 장에서 만들 엔터티 타입과 관계는 아래와 같습니다. `gold.price`(일별 종가)와 판정 결과가 들어 있는 `ops` 스키마는 쓰지 않습니다. Ontology에는 업무 데이터와 규칙만 두고, 판정은 Notebook의 계산 결과와 비교합니다.

| 엔터티 타입 | Gold 테이블 | 키 | 내용 |
|---|---|---|---|
| `Fund` | `gold.fund` | `fund_code` | 펀드 3개. `fund_code`는 운용시스템 펀드코드, `std_fund_code`는 사무관리 표준코드입니다. |
| `Holding` | `gold.holding` | `holding_id` | 펀드가 가진 종목 한 건(수량·평가액·비중). `holding_id`는 `펀드코드\|종목ID`입니다. |
| `Security` | `gold.security` | `sec_id` | 주식·회사채·PF 유동화증권. ISIN(`isin`), 단축코드(`short_code`), 운용시스템 종목코드(`oms_code`), 지분·채무증권 구분(`sec_class`), 신용보강 제공자(`guarantor_id`)를 함께 가집니다. |
| `Issuer` | `gold.issuer` | `issuer_id` | 발행사 10곳(SPC 3곳 포함). 신용보강 제공자도 이 엔터티입니다. 채무증권의 실질 차주인 회사는 기준일 장기 신용등급(`long_rating`)과 실질 차주 한도(`obligor_limit_pct`)를 가집니다. |
| `LimitRule` | `gold.limit_rule` | `rule_id` | 컴플라이언스 시스템의 한도 규칙 데이터 |
| `RebalanceOption` | `gold.rebalance_option` | `option_id` | 리밸런싱 후보안 |

| 관계 타입 | 방향 | 연결 열 |
|---|---|---|
| `Fund_has_Holding` | Fund → Holding | `fund_code` = `fund_code` |
| `Holding_of_Security` | Holding → Security | `sec_id` = `sec_id` |
| `Security_issuedBy_Issuer` | Security → Issuer | `issuer_id` = `issuer_id` |
| `Security_guaranteedBy_Issuer` | Security → Issuer | `guarantor_id` = `issuer_id` |
| `RebalanceOption_for_Fund` | RebalanceOption → Fund | `fund_code` = `fund_code` |
| `RebalanceOption_sells_Security` | RebalanceOption → Security | `sec_id` = `sec_id` |

연결 열은 왼쪽이 출발 엔터티의 열, 오른쪽이 도착 엔터티의 열입니다. `Security`에서 `Issuer`로 가는 관계는 두 개입니다. `Security_issuedBy_Issuer`는 증권을 발행한 회사로 가고, `Security_guaranteedBy_Issuer`는 신용보강 약정(채무인수·자금보충)으로 상환을 책임지는 회사로 갑니다. `guarantor_id`는 PF 유동화증권 3종목에만 값이 있으므로 이 관계의 에지는 3개입니다. `LimitRule`은 키로 연결되는 열이 없어 관계를 만들지 않습니다.

초안은 Ontology agent가 만들므로 엔터티·관계·속성 이름, 설명, 동의어가 위 표와 다르게 나올 수 있습니다(예: 대소문자, 밑줄 위치, 관계 이름의 동사). 키·연결 열·방향이 같으면 그대로 진행해도 됩니다. 이후 GQL 쿼리와 04장 지침에 나오는 이름은 본인 화면에 보이는 이름으로 바꿔 씁니다. 표의 이름으로 맞추고 싶으면 3단계에서 적용하기 전에 Plan 대화로 바꿔 달라고 요청합니다.

## 1. Ontology 만들기

1.  본인 작업 영역에서 + New item을 누르고 오른쪽 위 검색 칸에 `Ontology`를 입력한 뒤 Ontology (preview) 카드를 누릅니다.
2.  Name에 `ont_am`을 입력하고 Location이 본인 작업 영역인지 확인한 뒤 Create를 누릅니다.
3.  준비 화면이 1분 넘게 계속되면 브라우저를 새로 고칩니다. 안내 창이 나오면 오른쪽 위 X로 닫습니다.

확인할 결과: 가운데에 Get started와 카드 3개(Start with Ontology agent, Import ontology, Learn more)가 보이고, 왼쪽 Explorer의 Entity Types에 No entity types available이 보입니다.

## 2. Ontology agent로 초안 만들기

엔터티와 관계를 하나씩 직접 만들지 않습니다. 업무 목적과 이름 기준을 Ontology agent에 알려 주면 에이전트가 Lakehouse의 열과 샘플 행을 살펴보고 초안을 만듭니다. 참가자는 초안의 키·관계·바인딩이 위 표와 실제 데이터에 맞는지 검토합니다.

1.  Start with Ontology agent 카드를 누릅니다. 오른쪽에 Ontology Agent 창이 열립니다. 입력 칸 아래 Plan | Act 스위치가 Plan인지 확인합니다(처음 열면 Plan이고, 고른 쪽이 흰색으로 보입니다). Plan은 조사·초안·검증·미리 보기만 하고 아무것도 바꾸지 않는 모드이고, Act는 변경을 실제로 적용하는 모드입니다.
2.  Say something 칸에 아래 프롬프트를 붙여 넣고 보냅니다.

    ``` text
    lh_am Lakehouse의 gold 스키마로 Contoso 자산운용의 투자 한도 관리 온톨로지를 설계해줘.
    목적은 운용시스템·사무관리·시세·신용심사·기준정보에서 서로 다른 코드로 부르는 펀드와 종목을 하나로 연결하고, 펀드 → 보유 종목 → 종목 → 발행사·신용보강 제공자 경로로 동일종목 비중과 실질 차주별 합산 비중을 근거와 함께 확인하는 거야.
    엔터티 이름은 대소문자까지 다음과 같이 쓰고(괄호는 gold 원본 테이블과 고유 키), 한 테이블은 엔터티 하나에만 바인딩해줘: Fund(gold.fund, fund_code), Holding(gold.holding, holding_id), Security(gold.security, sec_id), Issuer(gold.issuer, issuer_id), LimitRule(gold.limit_rule, rule_id), RebalanceOption(gold.rebalance_option, option_id).
    관계 이름과 방향, 연결 열(출발 엔터티의 열 = 도착 엔터티의 열)은 다음과 같이 해줘: Fund_has_Holding(Fund → Holding, fund_code = fund_code), Holding_of_Security(Holding → Security, sec_id = sec_id), Security_issuedBy_Issuer(Security → Issuer, issuer_id = issuer_id), Security_guaranteedBy_Issuer(Security → Issuer, guarantor_id = issuer_id), RebalanceOption_for_Fund(RebalanceOption → Fund, fund_code = fund_code), RebalanceOption_sells_Security(RebalanceOption → Security, sec_id = sec_id). LimitRule은 키로 연결되는 열이 없으니 관계를 만들지 마.
    Security에서 Issuer로 가는 두 관계는 뜻이 달라. issuedBy는 증권을 발행한 회사(PF 유동화증권은 SPC)이고, guaranteedBy는 신용보강 약정(채무인수·자금보충)으로 상환을 책임지는 회사야. 두 관계를 하나로 합치거나 빼지 마. guarantor_id는 PF 유동화증권 3종목에만 값이 있고 나머지 행은 비어 있는 게 정상이야. 비어 있는 행은 관계가 없는 것으로 두고, 이 관계를 issuer_id 같은 다른 열로 바꾸지 마.
    원본 테이블의 모든 열을 속성으로 바인딩하고 속성 이름은 원본 열 이름을 그대로 써줘. 엔터티 이름은 영어로 두고 설명과 동의어는 한국어로 써줘. 설명에는 다음 내용을 넣어줘. Fund의 fund_code는 운용시스템 펀드코드, std_fund_code는 사무관리 표준코드야. Security의 sec_id는 종목 ID, isin은 시세·신용심사 시스템이 쓰는 ISIN, short_code는 단축코드, oms_code는 운용시스템 종목코드(주식은 A+단축코드, 채무증권은 ISIN), sec_class는 지분증권·채무증권 구분, support_type과 project_name은 신용보강 약정의 종류와 개발사업이야. Issuer의 long_rating은 기준일 현재 장기 신용등급, obligor_limit_pct는 그 회사가 실질 차주일 때 적용하는 한도(%)야.
    gold.price, ops·dbo 스키마와 Files는 쓰지 마. 지정한 키와 연결 열을 실제 원본에서 확인하고, 매핑할 수 없으면 이름만 맞춘 가짜 연결을 만들지 말고 문제를 보고하고 멈춰. 샘플만 읽었다면 전체 키 유일성을 단정하지 마.
    원본 데이터와 다른 Fabric 항목은 바꾸지 마. 먼저 Plan에서 설계 근거, 검증 결과와 미리 보기를 보여줘. 적용은 내가 검토하고 Act로 바꾼 다음에 해.
    ```

3.  에이전트가 작업 영역을 조사하고(Discover) 초안을 만들어(Draft) 검증할(Validate) 때까지 기다립니다. 보통 3–6분 걸립니다. 기다리는 동안 4단계의 규칙 문구를 미리 읽어 둡니다.

확인할 결과: Plan 미리보기 요약에 엔터티 6개(원본 테이블)와 관계 6개(방향)가 나옵니다. 근거 요약, 모델링 결정, 검증 결과, 남은 점은 접혀 있으니 눌러서 키·연결 열과 경고를 봅니다.

<img src="../assets/screenshots/d03-plan-summary.png" width="605" alt="Ontology Agent 창의 Plan 미리보기 요약. 엔터티 6개(Fund, Holding, Security, Issuer, LimitRule, RebalanceOption)와 원본 gold 테이블, 관계 6개와 방향이 나오고, 아래에 접힌 근거 요약·모델링 결정·검증 결과·남은 점과 빨간 상자로 표시한 Preview ontology 버튼이 있습니다." />

위 두 표와 키·연결 열·방향이 같은지 대조합니다. 이름은 조금 다를 수 있습니다. 특히 `Security_guaranteedBy_Issuer`의 출발 열이 `issuer_id`가 아니라 `guarantor_id`인지 봅니다. `guarantor_id`에 빈 값이 많다는 경고가 나와도, 신용보강 약정은 PF 유동화증권 3종목에만 있으므로 정상입니다. 샘플 행에서 값이 맞는 것과 전체 데이터의 키 유일성이 확인된 것은 다릅니다. 에이전트가 미실행이라고 표시한 검증을 성공으로 바꿔 읽지 않습니다.

## 3. 미리 보기와 적용

1.  답 아래의 Preview ontology를 누릅니다. 위쪽에 You are viewing a proposed ontology from the agent 안내가 보이고, 가운데 캔버스에 초안이 읽기 전용으로 열립니다. Explorer의 AI Proposal 아래에 제안된 엔터티가 보입니다. `Fund`에서 `Holding` → `Security` → `Issuer`로 관계가 이어지는지 확인합니다. `Security`와 `Issuer` 사이에는 관계 이름 하나와 +1만 보이므로 +1을 눌러 `Security_issuedBy_Issuer`와 `Security_guaranteedBy_Issuer`가 모두 있는지 봅니다. 미리 보기는 고칠 수 없으므로, 바꿀 것이 있으면 Plan 대화에서 요청해 새 초안을 받습니다. 예를 들어 신용보강 관계가 빠졌거나 두 관계가 하나로 합쳐졌으면 아래처럼 요청합니다.

    ``` text
    Security_guaranteedBy_Issuer(Security → Issuer, guarantor_id = issuer_id) 관계를 Security_issuedBy_Issuer와 따로 만드는 변경안을 보여줘. guarantor_id가 비어 있는 행은 관계가 없는 것이 정상이야. 다른 항목은 바꾸지 마.
    ```

    <img src="../assets/screenshots/d03-proposal-preview.png" width="1000" alt="Ontology 미리 보기 화면. 위쪽에 빨간 상자로 표시한 You are viewing a proposed ontology from the agent. Approve to keep this ontology. This is a read-only view. 안내가 있고, 왼쪽 Explorer에 빨간 상자로 표시한 AI Proposal 아래 엔터티 6개가 있습니다. 캔버스에서 Security와 Issuer 사이의 +1을 눌러 빨간 상자로 표시한 Security_issuedBy_Issuer와 Security_guaranteedBy_Issuer 두 관계를 펼쳤고, 오른쪽 에이전트 창 아래에 빨간 상자로 표시한 Switch to 'Act' + approve 버튼이 있습니다." />

2.  초안에 문제가 없으면 답 아래의 Switch to 'Act' + approve를 누릅니다. 이 버튼이 보이지 않으면 입력 칸 아래 스위치를 Act로 바꾸고 아래 요청을 보냅니다.

    ``` text
    검토한 초안을 그대로 적용해줘. 엔터티·키·속성·관계·바인딩 이름을 바꾸지 마.
    ```

3.  적용이 끝나고 결과 답이 나올 때까지 기다립니다. 보통 1–3분 걸립니다.

확인할 결과: 답에 적용했습니다와 엔터티 6개·관계 6개 생성 완료가 표시되고, 왼쪽 Explorer의 Entity Types에 6개, Relationship Types에 6개가 보입니다. Relationship Types에는 `Security_issuedBy_Issuer`와 `Security_guaranteedBy_Issuer`가 둘 다 있어야 합니다. 가운데 캔버스(Full ontology)에 엔터티와 관계가 그려집니다. 이 캔버스는 타입과 관계의 설계도이며 실제 인스턴스를 담은 Graph는 아직 없습니다. 에이전트 대화에는 되돌리기가 없습니다. 잘못 적용했으면 오른쪽 위 Version history에서 이전 버전으로 복원합니다.

<img src="../assets/screenshots/d03-applied.png" width="1000" alt="적용 뒤 Ontology 화면. 왼쪽 Explorer에서 빨간 상자로 표시한 Entity Types에 엔터티 6개, Relationship Types에 관계 6개가 있고, 오른쪽 에이전트 창에서 빨간 상자로 표시한 답에 적용했습니다와 엔터티 6개·관계 6개 생성 완료가 나옵니다. 가운데 캔버스에 Fund, Holding, Security, Issuer, LimitRule이 관계로 이어져 그려져 있습니다." />

6단계의 Graph 적재에서 `Security_guaranteedBy_Issuer`만 오류가 나면 Troubleshooting을 봅니다.

## 4. 업무 규칙 추가

구조만으로는 “4.29%면 위반인가?”, “SPC가 발행한 PF-ABCP는 발행사와 신용보강 제공자 가운데 누구의 한도에 넣나?”, “같은 회사의 주식도 합쳐야 하나?”에 답할 수 없습니다. 판정에 필요한 업무 규칙을 Ontology의 규칙(Rule)으로 기록하고 관련 엔터티에 연결합니다. 규칙은 자연어 설명이며 Ontology가 실행하지 않습니다. 계산은 02장의 Notebook이 하고, 규칙은 사람과 에이전트가 같은 기준을 읽도록 공유하는 업무 지식입니다. `LimitRule` 엔터티는 컴플라이언스 시스템의 한도 수치(데이터)이고, 여기서 만드는 규칙은 그 수치를 어떻게 적용하는지에 대한 설명입니다. 규칙의 한도와 기한은 교육용 가정이며 실제 규정 해석을 대신하지 않습니다.

1.  에이전트 창을 닫고, 왼쪽 Explorer의 Overview → Rules를 누릅니다. 가운데 Business rules 화면에서 Create rule을 누릅니다.

    <img src="../assets/screenshots/d03-rules-empty.png" width="1000" alt="Ontology 화면. 왼쪽 Explorer의 Overview 아래 빨간 상자로 표시한 Rules가 선택되어 있고, 가운데 Business rules 화면에 Start creating your first rule과 빨간 상자로 표시한 Create rule 버튼이 있습니다. Explorer에는 엔터티 타입 6개와 관계 타입 6개가 보입니다." />

2.  Rules > New rule 화면의 Rule details에 아래 Name과 Definition을 입력합니다.

    | Name | Definition |
    |---|---|
    | `동일종목 투자 한도` | 펀드별로 한 종목(Security)의 평가액(Holding.market_value_krw)은 펀드 자산총액(Fund.total_asset_krw)의 10% 이하여야 한다. 비중은 Holding.weight_pct다. 같은 발행사라도 지분증권(주식)과 채무증권(사채·PF 유동화증권)은 별개 종목이므로 합치지 않는다. 한도의 90% 이상이면 주의, 한도를 넘으면 초과다. 초과는 초과가 시작된 날로부터 10일 안에 해소한다. 교육용으로 단순화한 기준이다. |

3.  Linked ontology elements의 + Add를 누르고 Add elements 창의 Entity types 탭에서 `Fund`, `Holding`, `Security`, `LimitRule`을 고른 뒤 Save를 누릅니다.
4.  Metadata의 Additional metadata에서 + Add를 누르고, 나타난 두 칸에 Key `category`와 Value `투자한도`를 입력한 뒤 오른쪽 +를 누릅니다. `category : 투자한도`가 보이면 왼쪽 아래 Create를 누릅니다.

    <img src="../assets/screenshots/d03-rule-form.png" width="1000" alt="Rules > New rule 화면. 빨간 상자로 표시한 Name에 동일종목 투자 한도, Definition에 규칙 문구가 입력되어 있고, Linked ontology elements의 Entity types에 빨간 상자로 표시한 Fund, Holding, Security, LimitRule이 연결되어 있습니다. Additional metadata에 빨간 상자로 표시한 category : 투자한도가 추가되어 있고, 왼쪽 아래에 빨간 상자로 표시한 Create 버튼이 있습니다." />

5.  Explorer의 Rules를 다시 누르고 Business rules 화면 오른쪽 위의 New rule을 눌러 같은 방법으로 규칙 두 개를 더 만듭니다. 시간이 부족하면 연결 요소와 메타데이터는 건너뛰고 Name과 Definition만 입력합니다.

    | Name | Definition | 연결할 엔터티 타입 | Additional metadata |
    |---|---|---|---|
    | `실질 차주 합산 한도` | 실질 차주는 채무증권의 상환을 실제로 책임지는 회사다. 신용보강 약정(채무인수·자금보충, Security_guaranteedBy_Issuer)이 있으면 보강 제공자, 없으면 발행사(Security_issuedBy_Issuer)다. 펀드별로 같은 실질 차주의 채무증권(Security.sec_class가 채무증권인 회사채·PF-ABCP·PF-ABSTB) 평가액(Holding.market_value_krw)을 합쳐 펀드 자산총액(Fund.total_asset_krw)으로 나눈 비중을 본다. 지분증권(주식)은 합치지 않는다. 한도는 실질 차주의 기준일 현재 가장 최근 장기 신용등급(Issuer.long_rating)으로 정하며 Issuer.obligor_limit_pct에 있다. AA- 이상 10%, A- ~ A+ 5%, BBB+ 이하·무등급 3%다. 한도의 90% 이상이면 주의, 한도를 넘으면 초과다. 초과는 초과가 시작된 날로부터 10일 안에 해소한다. Contoso 내부 신용 한도(가상)다. | `Fund`, `Holding`, `Security`, `Issuer`, `LimitRule` | `category` : `투자한도` |
    | `리밸런싱안 선택` | 한도를 넘은 펀드의 리밸런싱안(RebalanceOption) 가운데 하나만 실행해도 그 펀드의 모든 초과 한도를 해소하고, prepared_date + days_to_complete일이 해소 기한 이내인 안만 후보로 본다. 후보 가운데 est_cost_krw가 가장 낮은 안을 추천한다. 최종 실행은 담당자가 승인한다. | `RebalanceOption`, `Fund` | `category` : `리밸런싱` |

확인할 결과: Explorer의 Rules를 누르면 Business rules 목록에 규칙 3개와 연결한 엔터티 타입이 보입니다. 규칙 이름을 누르면 Definition과 메타데이터를 볼 수 있습니다.

<img src="../assets/screenshots/d03-rules-list.png" width="1000" alt="Business rules 목록. 빨간 상자로 표시한 규칙 3개(동일종목 투자 한도, 리밸런싱안 선택, 실질 차주 합산 한도)와 각 규칙의 Linked ontology elements가 보이고, 오른쪽 위에 빨간 상자로 표시한 New rule 버튼이 있습니다." />

 규칙은 지우면 되돌릴 수 없으므로 고칠 때는 규칙을 열어 수정한 뒤 Save를 누릅니다.

## 5. 바인딩과 데이터 확인

적용이 끝났다고 바로 넘어가지 말고, 엔터티가 실제 데이터와 연결됐는지 확인합니다.

1.  Explorer의 Entity Types에서 `Holding`을 누르고 리본의 View Entity Type details를 누릅니다. Configure 탭의 Entity type key가 `holding_id`이고, 속성의 Data source가 `holding` 테이블의 열(`fund_code`, `sec_id`, `oms_sec_code`, `quantity`, `market_value_krw`, `weight_pct` 등)인지 확인합니다.

    <img src="../assets/screenshots/d03-holding-config.png" width="1000" alt="Holding 엔터티 타입의 Configure 화면. 빨간 상자로 표시한 Configure 탭과 Entity type key holding_id가 있고, Properties 표의 Data source 열에 빨간 상자로 표시한 holding.base_date, holding.fund_code, holding.sec_id 같은 테이블.열 바인딩이 보입니다. 오른쪽에는 Security와 Fund로 이어진 관계 그림이 있습니다." />

    같은 방법으로 `Security`를 열어 Entity type key가 `sec_id`인지, 속성 목록을 내려 보며 `sec_class`, `guarantor_id`, `support_type` 속성이 있는지 봅니다.

    <img src="../assets/screenshots/d03-security-config.png" width="1000" alt="Security 엔터티 타입의 Configure 화면. 빨간 상자로 표시한 Entity type key sec_id와, Properties 표에서 빨간 상자로 표시한 guarantor_id 속성(String, security.guarantor_id)이 보입니다." />

    Relationship types에서 `Security_guaranteedBy_Issuer`를 눌러 `Security`의 `guarantor_id`가 `Issuer`의 `issuer_id`에 연결되어 있는지도 봅니다. 아무것도 바꾸지 않고 닫습니다.
2.  리본의 Ontology agent를 눌러 에이전트 창을 엽니다. 스위치를 Plan으로 두고 아래 질문을 보냅니다. Plan에서는 데이터를 조회만 하고 바꾸지 않습니다.

    ``` text
    적용한 온톨로지의 데이터로 아래를 조회하고, 실행한 쿼리도 보여줘.
    1. Fund, Holding, Security 인스턴스 수
    2. 운용시스템 종목코드 A900310과 ISIN QZ7900310008이 같은 Security인지, 그 Security의 sec_id와 sec_name
    3. guarantor_id가 있는 Security의 sec_id, sec_name, 발행사 이름, 신용보강 제공자 이름, support_type
    4. 펀드 BDST01이 가진 ISIN QZ6700811017 종목 Holding의 holding_id, quantity, weight_pct
    ```

확인할 결과: 에이전트가 Reasoning 단계를 거쳐 Lakehouse에 쿼리를 실행하고 결과와 실행한 쿼리를 보여 줍니다. 쿼리는 `evaluate sql_request(...)`로 SQL을 감싼 KQL 형태로 나올 수 있습니다. 값은 에이전트가 지어낸 것이 아니라 바인딩된 원본 테이블에서 읽은 데이터입니다. 답의 형식은 매번 다를 수 있지만 값은 아래와 같아야 합니다.

<img src="../assets/screenshots/d03-agent-query-result.png" width="1000" alt="Ontology Agent 창의 답. 빨간 상자로 표시한 결과에 인스턴스 수 Fund 3, Holding 21, Security 12, A900310과 QZ7900310008이 같은 Security SEC-3011 Tailspin건설 보통주, guarantor_id가 있는 Security 3건, BDST01의 SEC-8011 Holding(quantity 76300, weight_pct 1.9012)이 보이고, 아래에 빨간 상자로 표시한 실행한 쿼리는 아래와 같습니다 문구와 쿼리가 있습니다." />

``` text
1. Fund 3개, Holding 21개, Security 12개
2. 둘 다 SEC-3011 Tailspin건설 보통주
3. SEC-8011 Alpine제일차 PF-ABCP: 발행사 Alpine제일차, 신용보강 제공자 Tailspin건설, 채무인수 약정
   SEC-8021 Alpine제이차 PF-ABCP: 발행사 Alpine제이차, 신용보강 제공자 Wingtip건설, 채무인수 약정
   SEC-8031 Alpine제삼차 PF-ABSTB: 발행사 Alpine제삼차, 신용보강 제공자 Tailspin건설, 자금보충 약정
4. BDST01|SEC-8011, 76,300(액면 1만 원 단위), 1.9012(%)
```

이름이 비슷한 Alpine제일차 PF-ABCP와 Alpine제이차 PF-ABCP는 신용보강 제공자가 다릅니다. 나머지 9종목은 `guarantor_id`가 비어 있어 신용보강 관계가 없고, 그 가운데 회사채는 발행사가 곧 실질 차주입니다. BDST01의 운용시스템은 채무증권을 ISIN으로 부르지만, Holding은 `sec_id`로 같은 Security에 연결됩니다.

위 질문은 테이블 몇 개를 조인하면 SQL로도 답할 수 있습니다. 이번에는 관계를 여러 번 건너고 업무 규칙까지 적용해야 하는 질문을 합니다. Ontology agent는 Graph가 아니라 바인딩된 Lakehouse 테이블에 쿼리하므로, 6단계의 Graph 적재 전에 물어도 됩니다.

3.  같은 대화에서 아래 질문을 보냅니다. 종목 하나에서 출발해 신용보강 관계로 실질 차주를 찾고, 다시 그 회사로 이어지는 다른 종목과 그 종목을 가진 펀드까지 거꾸로 따라가야 하는 질문입니다.

    ``` text
    ISIN QZ6700821016 종목의 실질 차주는 누구야? 실질 차주 합산 한도 규칙을 적용해서,
    그 회사가 실질 차주인 채무증권을 가진 펀드를 모두 찾고 펀드별 종목, 합산 비중, 그 회사의 현재 등급과 한도, 판정(정상·주의·초과)을 보여줘.
    ```

    확인할 결과:

    ``` text
    QZ6700821016 = SEC-8021 Alpine제이차 PF-ABCP. 발행사는 Alpine제이차(SPC)지만 채무인수 약정이 있어 실질 차주는 Wingtip건설
    Wingtip건설: 현재 등급 A, 한도 5%(주의 4.5% 이상)
    BDST01: SEC-8021 2.4035 + SEC-3021 Wingtip건설 제12회 무보증사채 2.2489 = 4.6524% → 주의
    BDCP01: SEC-3021 2.9992% → 정상
    ```

    <img src="../assets/screenshots/d03-agent-multihop.png" width="1000" alt="Ontology Agent의 답. 빨간 상자 안에 ISIN QZ6700821016의 실질 차주는 Wingtip건설, 현재 등급 A, 한도 5%라는 문장과 실질 차주 합산 한도 적용 결과 표가 있습니다. 표에는 BDCP01 SEC-3021 2.999194% A/5% 정상, BDST01 SEC-8021과 SEC-3021 4.652400% A/5% 주의가 보입니다." />

    발행 관계(`Security_issuedBy_Issuer`)만 따라가면 이 종목의 실질 차주를 Alpine제이차로 보고, BDST01의 Wingtip건설 노출을 사채 2.25%로 적게 봅니다. 에이전트가 Alpine제이차를 실질 차주로 답하거나 MXBL01을 넣으면 신용보강 관계와 규칙을 쓰지 않은 것입니다.

4.  같은 대화에서 아래 what-if 질문을 보냅니다. 데이터는 그대로 두고 등급만 바뀌었다고 가정해 다시 판정하게 합니다.

    ``` text
    만약 Wingtip건설의 장기 신용등급이 오늘 BBB+로 내려간다면 위 판정은 어떻게 바뀌어?
    데이터와 온톨로지는 바꾸지 말고 계산만 해줘.
    ```

    확인할 결과:

    ``` text
    한도 5% → 3%(주의 2.7% 이상)
    BDST01: 4.6524% → 초과(주의에서 초과로)
    BDCP01: 2.9992% → 주의(정상에서 주의로). 3%를 넘지 않으므로 초과가 아님
    MXBL01: Wingtip건설이 실질 차주인 채무증권이 없어 영향 없음
    ```

    <img src="../assets/screenshots/d03-agent-whatif.png" width="1000" alt="what-if 질문에 대한 Ontology Agent의 답. 빨간 상자 안에 Wingtip건설 등급이 BBB+로 내려가면 한도는 3%로 바뀌고, BDCP01은 합산 비중 2.999194%로 주의, BDST01은 4.652400%로 초과가 되며, 이전의 BDCP01 정상, BDST01 주의에서 바뀐다는 설명이 있습니다." />

    BDCP01은 한도 3%에 아주 가깝지만 넘지 않으므로 주의입니다. 에이전트가 반올림한 3.00%로 초과라고 답하면, 규칙의 “한도를 넘으면 초과”를 다시 알려 주고 소수점 넷째 자리까지 비교하게 합니다. 에이전트의 답은 대화마다 표현과 순서가 다르고, 비중을 2.999194%처럼 더 긴 자릿수로 보여 줄 수 있습니다. 값이 다르면 실행한 쿼리를 보여 달라고 해 어느 관계를 따라갔는지 확인합니다.

## 6. Graph에 적재

Graph는 Ontology의 인스턴스를 노드로, 인스턴스 사이의 연결을 에지로 적재합니다. 여러 단계에 걸친 관계를 경로로 따라가려면 Graph가 필요합니다.

1.  리본의 Manage graph를 누릅니다. Configure Graph의 Choose what to project가 열리고, Materialization status에 Graph not materialized가 보입니다.
2.  Entities에서 엔터티 6개가 모두 선택되어 있고 Status가 Eligible인지 확인합니다. Ineligible이 있으면 아래 Troubleshooting을 참고합니다.
3.  엔터티 이름 왼쪽의 >를 눌러 펼치고 관계가 모두 선택되어 있는지 확인합니다. 특히 `Fund`를 펼쳐 `Fund_has_Holding`이 선택되어 있는지 봅니다. 오른쪽 Preview에서 Fund → Holding 화살표가 다른 화살표처럼 파란색이어야 합니다. 회색이거나 없으면 이 관계는 Graph에 적재되지 않으므로 아래 Troubleshooting을 따릅니다. 확인했으면 Continue를 누릅니다.

    <img src="../assets/screenshots/d03-graph-project.png" width="1000" alt="Configure Graph의 Choose what to project 화면. 빨간 상자로 표시한 Materialization status의 Graph not materialized, 엔터티 6개의 Status Eligible, 오른쪽 아래 Continue 버튼이 있고, 오른쪽 Preview에 엔터티와 관계가 그려져 있습니다." />

4.  Projection summary에서 엔터티 6개와 Preview의 관계를 확인하고 Materialize를 누릅니다.

    <img src="../assets/screenshots/d03-graph-summary.png" width="1000" alt="Projection summary 화면. 빨간 상자로 표시한 엔터티 6개 목록(모두 Eligible)과 오른쪽 아래 Materialize 버튼이 있고, 오른쪽 Preview에 노드와 관계가 그려져 있습니다." />

5.  오른쪽 위 알림에 Creating graph model(몇 분 걸릴 수 있음)이 뜹니다. 끝날 때까지 기다립니다. 이 실습 데이터는 노드 55개·에지 67개로 작지만, Graph model을 처음 만들고 적재하므로 10분 넘게 걸릴 수도 있습니다.

확인할 결과: 작업 영역 목록에서 `ont_am` 아래에 `ont_am_graph_`로 시작하는 Graph model이 보입니다. 열면 Data load completed와 The graph is successfully backed by the ontology. Data load complete.가 표시되고, 왼쪽 Components 창에 Nodes (6), Edges (6)이 보입니다. Edges에 `Fund_has_Holding`이 없고 5개뿐이면 7단계의 쿼리가 빈 결과를 내므로 먼저 아래 Troubleshooting을 따릅니다. Graph model은 Ontology가 관리하는 항목이므로 직접 이름을 바꾸거나 지우지 않습니다. 02장 Notebook의 마지막 단계는 이 이름으로 Graph model을 찾아 새로 고침을 요청합니다.

노드 55개는 인스턴스 수(Fund 3, Holding 21, Security 12, Issuer 10, LimitRule 4, RebalanceOption 5)의 합입니다. 에지 67개 가운데 3개가 신용보강 관계(`Security_guaranteedBy_Issuer`)입니다.

## 7. GQL로 실질 차주 노출 탐색

1.  `ont_am_graph_`로 시작하는 Graph model에서 리본의 Query ▾ → Query now를 누릅니다. 새 쿼리셋(Untitled queryset 1)이 열립니다. 쿼리에 쓸 노드·에지 이름은 Graph model의 Components 창에서 확인합니다.

    <img src="../assets/screenshots/d03-graph-model.png" width="1000" alt="Graph model 화면 위쪽. 빨간 상자로 표시한 Query 메뉴의 Query now와 The graph is successfully backed by the ontology. Data load complete. 알림이 있습니다." />

2.  쿼리셋 리본의 Query builder ▾ → Code editor를 누릅니다.

    <img src="../assets/screenshots/d03-gql-code-editor.png" width="600" alt="쿼리셋 리본의 Query builder 메뉴. 빨간 상자로 표시한 Code editor가 있습니다." />

3.  아래 GQL을 붙여 넣고 Run query를 누릅니다. BDST01의 보유 종목 가운데 발행 관계나 신용보강 관계로 Tailspin건설에 이어지는 채무증권을 찾습니다.

    ``` text
    MATCH (f:Fund)-[:Fund_has_Holding]->(h:Holding)-[:Holding_of_Security]->(s:Security)
          -[:Security_issuedBy_Issuer|Security_guaranteedBy_Issuer]->(i:Issuer)
    FILTER f.fund_code = 'BDST01' AND i.issuer_name = 'Tailspin건설' AND s.sec_class = '채무증권'
    RETURN s.sec_id, s.sec_name, h.weight_pct
    ORDER BY h.weight_pct DESC
    ```

    확인할 결과: 3행이 나옵니다.

    | sec_id | sec_name | weight_pct |
    |---|---|---|
    | SEC-8011 | Alpine제일차 PF-ABCP | 1.9012 |
    | SEC-8031 | Alpine제삼차 PF-ABSTB | 1.45 |
    | SEC-3012 | Tailspin건설 제7회 무보증사채 | 0.9347 |

    위 두 PF 유동화증권은 발행사가 SPC이고, 신용보강 관계(`Security_guaranteedBy_Issuer`)로 Tailspin건설에 이어집니다. 사채는 발행 관계(`Security_issuedBy_Issuer`)로 이어집니다. BDST01이 가진 Alpine제이차 PF-ABCP(2.40%)는 이름이 비슷하지만 발행사는 Alpine제이차, 신용보강 제공자는 Wingtip건설이라 나오지 않습니다. 발행 관계만 따라가면 사채 0.93%만 보입니다. 운용시스템처럼 발행사 기준으로만 보면 한도 안으로 보이는 이유입니다. `sec_class` 조건은 주식을 뺍니다. BDST01에는 주식이 없지만, MXBL01은 Tailspin건설 보통주를 갖고 있어 다음 쿼리에서 차이가 납니다.

4.  아래 GQL로 바꿔 Run query를 누릅니다. 펀드마다 Tailspin건설이 실질 차주인 채무증권의 비중을 합칩니다.

    ``` text
    MATCH (f:Fund)-[:Fund_has_Holding]->(h:Holding)-[:Holding_of_Security]->(s:Security)
          -[:Security_issuedBy_Issuer|Security_guaranteedBy_Issuer]->(i:Issuer)
    FILTER i.issuer_name = 'Tailspin건설' AND s.sec_class = '채무증권'
    LET fund = f.fund_code
    RETURN fund, sum(h.weight_pct) AS obligor_weight_pct
    GROUP BY fund
    ORDER BY obligor_weight_pct DESC
    ```

    확인할 결과: 3행이 나옵니다.

    | fund | obligor_weight_pct |
    |---|---|
    | BDST01 | 4.2859 |
    | MXBL01 | 2.8603 |
    | BDCP01 | 2.1674 |

    BDST01 약 4.29만 한도 3%를 넘습니다. MXBL01 약 2.86은 한도의 90%(2.7%) 이상이라 주의이고, BDCP01 약 2.17은 정상입니다. 02장 `ops.limit_check`의 Tailspin건설 실질 차주 합산을 Graph 경로로 다시 구한 것입니다. Gold에 소수점 넷째 자리로 반올림해 저장한 `weight_pct`를 더한 값이라, 평가액을 먼저 합쳐 계산하는 `ops.limit_check`와 소수점 둘째 자리가 조금 다를 수 있습니다. 이 데이터에서는 반올림하면 4.29, 2.86, 2.17로 같습니다. 화면에 따라 소수점 아래 자리가 더 길게 표시될 수도 있습니다.

    `sec_class` 조건을 빼면 MXBL01에 Tailspin건설 보통주가 더해져 3%를 넘는 것처럼 보입니다. 주식은 실질 차주 합산에 넣지 않으므로 잘못된 계산입니다.

두 쿼리는 발행 관계와 신용보강 관계를 한 번에 따라갑니다. 이 데이터에는 Tailspin건설이 발행하고 다른 회사가 신용보강한 증권이 없어서, 이렇게 해도 실질 차주 규칙과 결과가 같습니다. 그런 증권이 있거나 발행사와 신용보강 제공자가 같은 증권이 있으면, 증권을 실질 차주가 아닌 회사에 더하거나 두 번 더하게 됩니다. 정확한 규칙(신용보강 제공자가 있으면 그 회사만 실질 차주)은 02장의 Notebook이 적용하고, Graph 쿼리는 경로를 확인하고 결과를 대조하는 데 씁니다.

관계 이름을 `|`로 묶어 둘 중 하나를 따라가게 하는 레이블 식은 GQL 문서에 있는 문법이지만, Ontology Graph에서 쓰는 것은 실제 Fabric에서 아직 확인하지 못했습니다. 오류가 나면 Troubleshooting처럼 관계마다 따로 실행해 더합니다.

Graph는 적재한 시점의 데이터를 보여 줍니다. 02장의 파이프라인이 Gold를 다시 만들면 Notebook의 마지막 단계가 이 Graph의 새로 고침을 요청하므로, 실습에서는 별도 일정을 걸지 않습니다. 직접 새로 고치려면 `ont_am`의 Manage → Graph 화면에서 Last refresh 카드의 새로 고침 아이콘을 누르거나, 작업 영역에서 Graph model의 … → Schedule → Refresh now를 누릅니다.

## 이 장의 완료 기준

- `ont_am`에 엔터티 타입 6개와 관계 타입 6개가 적용되어 있고, 키와 연결 열이 위 표와 같으며 `gold` 테이블에 바인딩되어 있습니다. `Security`에서 `Issuer`로 가는 `Security_issuedBy_Issuer`와 `Security_guaranteedBy_Issuer`가 따로 있습니다.
- 규칙 `동일종목 투자 한도`, `실질 차주 합산 한도`, `리밸런싱안 선택`이 있습니다.
- `A900310`과 `QZ7900310008`이 같은 종목 `SEC-3011`이고, Alpine제일차 PF-ABCP의 신용보강 제공자는 Tailspin건설, Alpine제이차 PF-ABCP의 신용보강 제공자는 Wingtip건설이라는 것을 바인딩된 데이터로 확인했습니다.
- Ontology agent에게 Alpine제이차 PF-ABCP의 실질 차주(Wingtip건설)와 그 회사의 펀드별 합산 노출(BDST01 4.65% 주의, BDCP01 3.00% 정상)을 묻고, Wingtip건설 등급이 BBB+로 내려가면 BDST01은 초과, BDCP01은 주의가 된다는 what-if 답을 확인했습니다.
- Graph가 적재(Graph materialized)되었고, GQL로 BDST01에서 Tailspin건설로 이어지는 채무증권 3개와 BDST01의 Tailspin건설 실질 차주 합산 약 4.29%를 확인했습니다.

## Troubleshooting

- 초안에 지정한 이름·키·관계가 빠졌거나 다르면 Act로 바꾸지 말고 같은 Plan 대화에서 `<엔터티 이름>의 키를 <열>로 지정하고, <관계 이름>(<방향>, <연결 열>)을 실제 원본 열로 바인딩하는 변경안을 보여줘. 다른 항목은 바꾸지 마.`처럼 요청합니다.
- 적용을 요청했는데 변화가 없으면 입력 칸 아래 스위치가 Act인지 확인합니다.
- 브라우저를 새로 고치면 에이전트 대화는 사라지지만 이미 적용한 엔터티 타입과 관계는 남아 있습니다. 리본의 Ontology agent로 새 대화를 시작합니다.
- 에이전트가 "Something went wrong"을 내거나 "capacity is currently paused"가 보이면 Fabric 용량이 일시 중지된 것입니다. 관리자에게 알리고, 재개 후 페이지를 새로 고칩니다.
- Ontology agent가 보이지 않거나 사용할 수 없다고 나오면 관리자에게 Copilot·Azure OpenAI 테넌트 설정(용량 지역 밖 처리 허용 포함)을 확인해 달라고 합니다.
- Choose what to project에서 Ineligible이면 대개 엔터티 키가 없거나, 바인딩이 없거나, 한 엔터티가 테이블 여러 개에 바인딩된 경우입니다. 에이전트에게 Plan에서 해당 엔터티의 키·바인딩을 고치는 변경안을 요청하고 Act로 적용한 뒤 다시 Manage graph를 누릅니다.
- Graph model의 Edges가 5개이고 `Fund_has_Holding`이 없으면(Preview에서 Fund → Holding 화살표가 회색) 이 관계가 Graph에 적재되지 않은 것입니다. Graph model 리본의 Manage in Ontology로 `ont_am`에 돌아가 Relationship types의 `Fund_has_Holding`을 열고 바인딩을 봅니다. 원본 테이블이 `gold.holding`이고, `Fund` 쪽 키가 `fund_code`, `Holding` 쪽 키가 `holding_id`여야 합니다. 원본이 `gold.fund`이거나 키 열이 비어 있으면 Plan에서 `Fund_has_Holding을 gold.holding 테이블로 바인딩해서 Fund는 fund_code, Holding은 holding_id로 연결하는 변경안을 보여줘. 다른 항목은 바꾸지 마.`라고 요청하고 Act로 적용합니다. 그다음 Manage graph를 다시 눌러 `Fund`를 펼쳐 `Fund_has_Holding`을 선택하고 Materialize합니다. 바인딩이 맞는데도 선택할 수 없으면 강사에게 알립니다.
- Graph 적재에서 `Security_guaranteedBy_Issuer`만 오류가 나면 강사에게 알립니다. 값이 대부분 비어 있는 열로 바인딩한 관계가 Graph에 적재되는지는 실제 Fabric에서 아직 확인하지 못했습니다. 대안(이것도 아직 확인하지 못함)은 `gold.security`에서 `guarantor_id`가 있는 3행의 `sec_id`, `guarantor_id`만 담은 Lakehouse 테이블을 만들고, 관계 타입 설정의 Use mapping table로 이 관계를 그 테이블에 바인딩하는 것입니다. 이 테이블은 02장의 파이프라인이 다시 만들지 않으므로 강사의 안내에 따라 진행합니다. 확인하지 못한 항목 전체는 [관리자 준비 가이드](../admin/README.md)에 있습니다.
- GQL 쿼리 1에 `SEC-3012`만 나오면 `Security_guaranteedBy_Issuer`가 빠졌거나 Graph에 적재되지 않은 것입니다. `SEC-3012`가 두 번 나오고 PF 유동화증권이 없으면 이 관계가 `guarantor_id`가 아니라 `issuer_id`에 바인딩된 것입니다. Plan에서 이 관계를 `guarantor_id` = `issuer_id`로 바인딩하는 변경안을 받아 Act로 적용하고, 다시 Manage → Graph에서 적재합니다. 적재 뒤 `MATCH (s:Security)-[:Security_guaranteedBy_Issuer]->(i:Issuer) RETURN s.sec_id, i.issuer_name`을 실행하면 3행(SEC-8011·SEC-8031은 Tailspin건설, SEC-8021은 Wingtip건설)이 나와야 합니다.
- GQL이 `[:Security_issuedBy_Issuer|Security_guaranteedBy_Issuer]`를 받아들이지 않으면 쿼리를 관계마다 한 번씩 실행해 결과를 더합니다. 쿼리 2를 `[:Security_issuedBy_Issuer]`로 바꾸면 BDST01 0.9347, BDCP01 2.1674가 나오고, `[:Security_guaranteedBy_Issuer]`로 바꾸면 BDST01 3.3512, MXBL01 2.8603이 나옵니다. 펀드별로 더하면 BDST01 4.2859, MXBL01 2.8603, BDCP01 2.1674입니다.
- GQL에서 레이블이나 속성을 찾지 못한다는 오류가 나면 Components 창의 노드·에지 이름과 속성 이름을 확인하고 쿼리의 이름을 맞춥니다. 네임스페이스를 만들었다면 레이블 앞에 네임스페이스가 붙습니다.
- GQL 결과가 비어 있으면 Materialization status가 Graph materialized이고 Last refresh가 Complete인지 확인합니다.
- 5단계에서 인스턴스가 없으면 본인 `lh_am`에 `gold` 테이블이 있는지(02장), 엔터티가 그 테이블에 바인딩됐는지 확인합니다.
- 시간 안에 에이전트로 설계를 끝내지 못했으면 강사에게 요청합니다. 강사가 검토된 Ontology를 본인 작업 영역에 복사해 줄 수 있습니다([관리자 준비 가이드](../admin/README.md)). 복사한 뒤 6단계부터 진행합니다.

## 공식 문서

- [Ontology 개요와 새 환경](https://learn.microsoft.com/en-us/fabric/iq/ontology/overview)·[테넌트 설정](https://learn.microsoft.com/en-us/fabric/iq/ontology/overview-tenant-settings)
- [Ontology agent 사용·Plan/Act 모드](https://learn.microsoft.com/en-us/fabric/iq/ontology/how-to-use-ontology-agent)
- [Ontology 관계 타입과 매핑 테이블](https://learn.microsoft.com/en-us/fabric/iq/ontology/how-to-create-relationship-types)
- [Ontology 규칙](https://learn.microsoft.com/en-us/fabric/iq/ontology/how-to-use-rules)
- [Ontology Graph 적재와 새로 고침](https://learn.microsoft.com/en-us/fabric/iq/ontology/how-to-use-ontology-graph)
- [GQL 코드 편집기](https://learn.microsoft.com/en-us/fabric/graph/tutorial-query-code-editor)·[GQL 언어 가이드](https://learn.microsoft.com/en-us/fabric/graph/gql-language-guide)·[GQL 그래프 패턴과 레이블 식](https://learn.microsoft.com/en-us/fabric/graph/gql-graph-patterns)

## 다음 단계

[04. Data agent와 M365 Copilot](04-data-agent-m365.md)
