-- admin/postgres/build_sql.py가 만든 파일입니다. 직접 고치지 말고 build_sql.py를 고친 뒤 다시 만듭니다.
-- Contoso 자산운용 실습용 원천 DB(가상). 모든 회사·펀드·종목·코드·등급·수치는 가상입니다.
SET client_encoding = 'UTF8';

CREATE SCHEMA IF NOT EXISTS am;

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'am_reader') THEN
        CREATE ROLE am_reader NOLOGIN;
    END IF;
END
$$;

DROP TABLE IF EXISTS am.oms_rebalance_option, am.crd_credit_support, am.crd_issuer_rating, am.cmp_limit_rule, am.mkt_price, am.oms_holding, am.fa_fund_cash, am.ref_fund, am.ref_security, am.ref_issuer;

CREATE TABLE am.ref_issuer (
    issuer_id   varchar(10) PRIMARY KEY,
    issuer_name varchar(50) NOT NULL,
    issuer_type varchar(10) NOT NULL,
    industry    varchar(30) NOT NULL
);
COMMENT ON TABLE am.ref_issuer IS '기준정보: 발행사. issuer_type은 일반 기업·금융회사·SPC(부동산 PF 유동화 특수목적법인)';

CREATE TABLE am.ref_security (
    sec_id        varchar(10) PRIMARY KEY,
    isin          varchar(12) NOT NULL UNIQUE,
    short_code    varchar(6)  NOT NULL UNIQUE,
    sec_name      varchar(60) NOT NULL,
    sec_type      varchar(10) NOT NULL,
    sec_class     varchar(10) NOT NULL CHECK (sec_class IN ('지분증권', '채무증권')),
    issuer_id     varchar(10) NOT NULL REFERENCES am.ref_issuer (issuer_id),
    maturity_date date
);
COMMENT ON TABLE am.ref_security IS '기준정보: 종목. 운용시스템은 주식을 A+단축코드로, 채무증권을 ISIN으로 부름';

CREATE TABLE am.ref_fund (
    oms_fund_code  varchar(10) PRIMARY KEY,
    std_fund_code  varchar(12) NOT NULL UNIQUE,
    fund_name      varchar(60) NOT NULL,
    fund_type      varchar(10) NOT NULL,
    manager_team   varchar(30) NOT NULL,
    inception_date date NOT NULL
);
COMMENT ON TABLE am.ref_fund IS '기준정보: 펀드. 운용시스템 코드와 사무관리 표준코드를 함께 가짐';

CREATE TABLE am.fa_fund_cash (
    std_fund_code  varchar(12) NOT NULL,
    as_of_date     date NOT NULL,
    cash_other_krw bigint NOT NULL,
    PRIMARY KEY (std_fund_code, as_of_date)
);
COMMENT ON TABLE am.fa_fund_cash IS '사무관리: 펀드별 현금·기타 자산(표준코드 기준)';

CREATE TABLE am.oms_holding (
    oms_fund_code varchar(10) NOT NULL,
    sec_code      varchar(12) NOT NULL,
    quantity      bigint NOT NULL,
    as_of_date    date NOT NULL,
    PRIMARY KEY (oms_fund_code, sec_code)
);
COMMENT ON TABLE am.oms_holding IS '운용시스템: 펀드별 보유 수량(주식은 주, 채무증권은 액면 1만 원 단위)';

CREATE TABLE am.mkt_price (
    isin        varchar(12) NOT NULL,
    trade_date  date NOT NULL,
    close_price numeric(12, 2) NOT NULL,
    PRIMARY KEY (isin, trade_date)
);
COMMENT ON TABLE am.mkt_price IS '시세: ISIN별 일별 종가(채무증권은 액면 1만 원당 가격)';

CREATE TABLE am.cmp_limit_rule (
    rule_id        varchar(12) PRIMARY KEY,
    rule_name      varchar(40) NOT NULL,
    scope          varchar(10) NOT NULL,
    min_rating     varchar(4),
    limit_pct      numeric(5, 2) NOT NULL,
    warn_ratio_pct numeric(5, 2) NOT NULL,
    cure_days      integer NOT NULL,
    legal_basis    varchar(120) NOT NULL,
    rule_text      varchar(400) NOT NULL
);
COMMENT ON TABLE am.cmp_limit_rule IS '컴플라이언스: 투자 한도 규칙(교육용 가정). 실질 차주 규칙은 min_rating 이상 등급에 적용하고, NULL이면 나머지 모든 등급과 무등급에 적용';

CREATE TABLE am.crd_issuer_rating (
    issuer_id      varchar(10) NOT NULL,
    rating         varchar(4)  NOT NULL,
    effective_date date NOT NULL,
    agency         varchar(30) NOT NULL,
    PRIMARY KEY (issuer_id, effective_date)
);
COMMENT ON TABLE am.crd_issuer_rating IS '신용심사: 발행사 장기 신용등급 이력(가상 신용평가사)';

CREATE TABLE am.crd_credit_support (
    support_id     varchar(12) PRIMARY KEY,
    isin           varchar(12) NOT NULL,
    guarantor_id   varchar(10) NOT NULL,
    support_type   varchar(20) NOT NULL,
    project_name   varchar(40) NOT NULL,
    agreement_date date NOT NULL
);
COMMENT ON TABLE am.crd_credit_support IS '신용심사: 부동산 PF 유동화증권의 신용보강 약정(ISIN 기준, 보강 제공자는 발행사 ID)';

CREATE TABLE am.oms_rebalance_option (
    option_id        varchar(10) PRIMARY KEY,
    oms_fund_code    varchar(10) NOT NULL,
    sec_code         varchar(12) NOT NULL,
    option_name      varchar(80) NOT NULL,
    method           varchar(20) NOT NULL,
    sell_qty         bigint NOT NULL,
    days_to_complete integer NOT NULL,
    est_cost_krw     bigint NOT NULL,
    prepared_date    date NOT NULL
);
COMMENT ON TABLE am.oms_rebalance_option IS '운용시스템: 트레이딩 데스크가 준비한 리밸런싱 후보안(운용시스템 코드 기준)';

GRANT USAGE ON SCHEMA am TO am_reader;
GRANT SELECT ON ALL TABLES IN SCHEMA am TO am_reader;
ALTER DEFAULT PRIVILEGES IN SCHEMA am GRANT SELECT ON TABLES TO am_reader;
