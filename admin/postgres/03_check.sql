-- admin/postgres/build_sql.py가 만든 파일입니다. 직접 고치지 말고 build_sql.py를 고친 뒤 다시 만듭니다.
-- Contoso 자산운용 실습용 원천 DB(가상). 모든 회사·펀드·종목·코드·등급·수치는 가상입니다.
SET client_encoding = 'UTF8';
-- 참가자 로그인(pNNN)으로 접속해 실행합니다. 10개 테이블 모두 OK이고 can_write가 false여야 합니다.
SELECT table_name, actual_rows, expected_rows,
       CASE WHEN actual_rows = expected_rows THEN 'OK' ELSE '확인 필요' END AS result
FROM (VALUES
    ('ref_issuer', (SELECT count(*) FROM am.ref_issuer), 10),
    ('ref_security', (SELECT count(*) FROM am.ref_security), 12),
    ('ref_fund', (SELECT count(*) FROM am.ref_fund), 3),
    ('fa_fund_cash', (SELECT count(*) FROM am.fa_fund_cash), 3),
    ('oms_holding', (SELECT count(*) FROM am.oms_holding), 21),
    ('mkt_price', (SELECT count(*) FROM am.mkt_price), 120),
    ('cmp_limit_rule', (SELECT count(*) FROM am.cmp_limit_rule), 4),
    ('crd_issuer_rating', (SELECT count(*) FROM am.crd_issuer_rating), 8),
    ('crd_credit_support', (SELECT count(*) FROM am.crd_credit_support), 3),
    ('oms_rebalance_option', (SELECT count(*) FROM am.oms_rebalance_option), 5)
) AS t(table_name, actual_rows, expected_rows);

SELECT current_user AS login, has_table_privilege('am.ref_fund', 'INSERT') AS can_write;
