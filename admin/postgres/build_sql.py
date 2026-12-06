#!/usr/bin/env python3
"""Contoso 자산운용 실습용 PostgreSQL 원천 데이터(가상)를 만듭니다.

    python admin/postgres/build_sql.py             # 01_schema.sql, 02_data.sql, 03_check.sql 다시 만들기
    python admin/postgres/build_sql.py --check     # 저장소의 SQL 파일이 최신인지 확인(클라우드 접속 없음)
    python admin/postgres/build_sql.py --expected  # Notebook이 계산할 기준일 한도 점검·리밸런싱안 정답 출력

모든 회사·펀드·종목·코드·등급·수치는 가상입니다. 표준코드의 국가 자리에는 ISO 3166 사용자 지정 코드 QZ를 써서
실제 코드와 겹치지 않게 했고, 신용평가사(Adatum신용평가)도 가상입니다. 한도 규칙은 교육용 가정이며 실제 규정
해석을 대신하지 않습니다.
"""
from __future__ import annotations

import argparse
import datetime as dt
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCHEMA_FILE = HERE / "01_schema.sql"
DATA_FILE = HERE / "02_data.sql"
CHECK_FILE = HERE / "03_check.sql"

START_DATE = dt.date(2026, 11, 2)
BASE_DATE = dt.date(2026, 11, 13)
DOWNGRADE_DATE = dt.date(2026, 11, 10)
TRADE_DATES = [d for d in (START_DATE + dt.timedelta(days=n) for n in range(12)) if d.weekday() < 5]
AGENCY = "Adatum신용평가"
RATING_SCALE = ["AAA", "AA+", "AA", "AA-", "A+", "A", "A-", "BBB+", "BBB", "BBB-",
                "BB+", "BB", "BB-", "B+", "B", "B-", "CCC", "CC", "C", "D"]

ISSUERS = [
    # issuer_id, issuer_name, issuer_type, industry
    ("ISS-101", "Fabrikam전자", "일반 기업", "전기전자"),
    ("ISS-102", "Northwind반도체", "일반 기업", "반도체"),
    ("ISS-103", "Litware소프트", "일반 기업", "소프트웨어"),
    ("ISS-201", "Woodgrove캐피탈", "금융회사", "여신금융"),
    ("ISS-202", "Proseware에너지", "일반 기업", "에너지"),
    ("ISS-301", "Tailspin건설", "일반 기업", "건설"),
    ("ISS-302", "Wingtip건설", "일반 기업", "건설"),
    ("ISS-801", "Alpine제일차", "SPC", "부동산 PF 유동화"),
    ("ISS-802", "Alpine제이차", "SPC", "부동산 PF 유동화"),
    ("ISS-803", "Alpine제삼차", "SPC", "부동산 PF 유동화"),
]

RATINGS = [
    # issuer_id, 장기 신용등급, 효력일. 주식만 보유한 발행사와 SPC는 등급 행이 없습니다(무등급).
    ("ISS-101", "AA", dt.date(2026, 4, 17)),
    ("ISS-201", "A", dt.date(2025, 5, 23)),
    ("ISS-201", "A+", dt.date(2026, 5, 22)),
    ("ISS-202", "AA-", dt.date(2026, 3, 20)),
    ("ISS-301", "A", dt.date(2025, 6, 20)),
    ("ISS-301", "A-", dt.date(2026, 6, 19)),
    ("ISS-301", "BBB+", DOWNGRADE_DATE),
    ("ISS-302", "A", dt.date(2026, 9, 11)),
]

SECURITIES = [
    # key, sec_id, short_code, sec_name, sec_type, issuer_id, 2026-11-02 종가(채무증권은 액면 1만 원당 가격,
    # PF 유동화증권은 PF_YIELD 할인율로 계산), 만기일
    ("FAB-S", "SEC-1011", "900110", "Fabrikam전자 보통주", "주식", "ISS-101", 52000, None),
    ("NWD-S", "SEC-1021", "900120", "Northwind반도체 보통주", "주식", "ISS-102", 81000, None),
    ("LTW-S", "SEC-1031", "900130", "Litware소프트 보통주", "주식", "ISS-103", 215000, None),
    ("TSP-S", "SEC-3011", "900310", "Tailspin건설 보통주", "주식", "ISS-301", 18750, None),
    ("FAB-B", "SEC-1012", "800111", "Fabrikam전자 제31회 무보증사채", "회사채", "ISS-101", 10012.30, dt.date(2028, 5, 22)),
    ("WGC-B", "SEC-2011", "800211", "Woodgrove캐피탈 제118회 무보증사채", "회사채", "ISS-201", 9985.40,
     dt.date(2027, 8, 13)),
    ("PRW-B", "SEC-2021", "800221", "Proseware에너지 제45회 무보증사채", "회사채", "ISS-202", 10021.80,
     dt.date(2029, 2, 27)),
    ("TSP-B", "SEC-3012", "800311", "Tailspin건설 제7회 무보증사채", "회사채", "ISS-301", 9940.10, dt.date(2027, 6, 18)),
    ("WTP-B", "SEC-3021", "800321", "Wingtip건설 제12회 무보증사채", "회사채", "ISS-302", 9998.70, dt.date(2027, 10, 8)),
    ("ALP1", "SEC-8011", "700811", "Alpine제일차 PF-ABCP", "PF-ABCP", "ISS-801", None, dt.date(2026, 11, 27)),
    ("ALP2", "SEC-8021", "700821", "Alpine제이차 PF-ABCP", "PF-ABCP", "ISS-802", None, dt.date(2026, 12, 18)),
    ("ALP3", "SEC-8031", "700831", "Alpine제삼차 PF-ABSTB", "PF-ABSTB", "ISS-803", None, dt.date(2026, 12, 11)),
]
PF_YIELD = {"ALP1": 0.058, "ALP2": 0.061, "ALP3": 0.060}  # 2026-11-02 할인율(연)
PRICE_SHOCK = {"TSP-S": 0.86, "TSP-B": 0.985}            # 등급 하향일부터 곱하는 가격 배수
SPREAD_SHOCK = {"ALP1": 0.030, "ALP3": 0.030}            # 등급 하향일부터 더하는 할인율

SUPPORTS = [
    # support_id, 유동화증권 key, 신용보강 제공자(guarantor_id), support_type, project_name, agreement_date
    ("CS-2025-031", "ALP1", "ISS-301", "채무인수 약정", "Riverside 주상복합 개발사업", dt.date(2025, 11, 28)),
    ("CS-2026-007", "ALP2", "ISS-302", "채무인수 약정", "Lakeside 물류센터 개발사업", dt.date(2026, 3, 13)),
    ("CS-2026-012", "ALP3", "ISS-301", "자금보충 약정", "Hillside 오피스텔 개발사업", dt.date(2026, 6, 12)),
]

FUNDS = [
    # oms_fund_code, 표준코드 본문(검사 숫자 제외), fund_name, fund_type, manager_team, inception_date, 11-02 자산총액(원)
    ("BDST01", "QZ530100055", "Contoso 단기채권 펀드", "채권형", "채권운용팀", dt.date(2021, 4, 5), 40_000_000_000),
    ("BDCP01", "QZ530100044", "Contoso 회사채 펀드", "채권형", "채권운용팀", dt.date(2018, 1, 15), 50_000_000_000),
    ("MXBL01", "QZ520100033", "Contoso 밸런스혼합 펀드", "혼합형", "멀티에셋운용팀", dt.date(2020, 9, 1), 60_000_000_000),
]

START_WEIGHTS = {  # 2026-11-02 자산총액 대비 목표 비중(%)으로 수량을 정합니다. 나머지는 현금·기타 자산입니다.
    "BDST01": {"ALP1": 1.90, "ALP2": 2.40, "ALP3": 1.45, "TSP-B": 0.95, "WTP-B": 2.25,
               "FAB-B": 8.5, "WGC-B": 4.0, "PRW-B": 8.6},
    "BDCP01": {"TSP-B": 2.2, "WTP-B": 3.0, "FAB-B": 8.6, "PRW-B": 8.0, "WGC-B": 4.2},
    "MXBL01": {"FAB-S": 8.0, "NWD-S": 8.5, "LTW-S": 7.0, "TSP-S": 1.6, "FAB-B": 6.0, "PRW-B": 7.0,
               "WGC-B": 3.5, "ALP1": 2.85},
}

OBLIGOR_TEXT = ("펀드별로 같은 실질 차주가 상환 책임을 지는 채무증권 평가액 합계는 펀드 자산총액의 {limit}% 이하"
                "(실질 차주의 장기 신용등급 {band}). 실질 차주는 신용보강 약정(채무인수·자금보충)이 있으면 보강을 "
                "제공한 회사, 없으면 발행사다. 지분증권은 합산하지 않는다. 등급은 점검일 현재 가장 최근 등급을 쓰고, "
                "초과가 시작된 날로부터 cure_days일 안에 해소한다.")
LIMIT_RULES = [
    # rule_id, rule_name, scope, min_rating(이 등급 이상에 적용, None이면 나머지 모든 등급과 무등급),
    # limit_pct, warn_ratio_pct, cure_days, legal_basis, rule_text
    ("LR-SEC", "동일종목 투자 한도", "종목", None, 10.0, 90.0, 10,
     "자본시장법 제81조제1항제1호가목, 시행령 제80조제4항(교육용 단순화)",
     "펀드별 동일종목 평가액은 펀드 자산총액의 10% 이하. 같은 발행사라도 지분증권과 채무증권은 각각 별개 종목으로 "
     "본다. 법령상 예외와 유예는 교육용으로 생략하고, Contoso 내부 기준에 따라 초과가 시작된 날로부터 cure_days일 "
     "안에 해소한다."),
    ("LR-OBL-AA", "실질 차주 합산 한도(AA- 이상)", "실질 차주", "AA-", 10.0, 90.0, 10, "Contoso 내부 신용 한도(가상)",
     OBLIGOR_TEXT.format(limit=10, band="AA- 이상")),
    ("LR-OBL-A", "실질 차주 합산 한도(A- ~ A+)", "실질 차주", "A-", 5.0, 90.0, 10, "Contoso 내부 신용 한도(가상)",
     OBLIGOR_TEXT.format(limit=5, band="A- ~ A+")),
    ("LR-OBL-BBB", "실질 차주 합산 한도(BBB+ 이하·무등급)", "실질 차주", None, 3.0, 90.0, 10,
     "Contoso 내부 신용 한도(가상)", OBLIGOR_TEXT.format(limit=3, band="BBB+ 이하 또는 무등급")),
]

OPTIONS = [
    # option_id, fund, 매도 종목 key, option_name, method, 완료까지 일수(None이면 만기일까지), 비용률(%).
    # 모든 안은 그 종목 보유 수량 전량을 처분합니다.
    ("OPT-S1", "BDST01", "ALP1", "Alpine제일차 PF-ABCP 만기 상환 대기", "만기 상환", None, 0.0),
    ("OPT-S2", "BDST01", "ALP2", "Alpine제이차 PF-ABCP 전량 매도", "장외 매도", 3, 0.10),
    ("OPT-S3", "BDST01", "TSP-B", "Tailspin건설 제7회 무보증사채 전량 매도", "장외 매도", 4, 0.50),
    ("OPT-S4", "BDST01", "ALP3", "Alpine제삼차 PF-ABSTB 전량 매도(주관 증권사 중개)", "장외 매도", 5, 0.60),
    ("OPT-S5", "BDST01", "ALP1", "Alpine제일차 PF-ABCP 전량 긴급 매도", "장외 긴급 매도", 3, 1.00),
]

ISSUER_BY_ID = {i[0]: {"issuer_id": i[0], "issuer_name": i[1], "issuer_type": i[2], "industry": i[3]}
                for i in ISSUERS}
SUPPORT_BY_KEY = {s[1]: s for s in SUPPORTS}


def isin(body: str) -> str:
    """ISO 6166 방식의 검사 숫자를 붙입니다(문자는 A=10 … Z=35로 바꾼 뒤 Luhn 계산)."""
    digits = "".join(str(int(c, 36)) for c in body)
    total = 0
    for i, d in enumerate(reversed(digits)):
        n = int(d) * (2 if i % 2 == 0 else 1)
        total += n // 10 + n % 10
    return body + str((10 - total % 10) % 10)


def tick(price: float) -> int:
    for limit, step in ((2000, 1), (5000, 5), (20000, 10), (50000, 50), (200000, 100), (500000, 500)):
        if price < limit:
            return step
    return 1000


def rating_on(issuer_id: str, day: dt.date):
    """day 현재 가장 최근 장기 신용등급. 등급 행이 없으면 None(무등급)."""
    past = [r for r in RATINGS if r[0] == issuer_id and r[2] <= day]
    return max(past, key=lambda r: r[2])[1] if past else None


def obligor_rule(rating):
    """실질 차주 규칙 가운데 등급 조건(min_rating 이상)을 만족하는 한도가 가장 큰 규칙."""
    for rule in sorted((r for r in LIMIT_RULES if r[2] == "실질 차주"), key=lambda r: -r[4]):
        if rule[3] is None or (rating is not None and RATING_SCALE.index(rating) <= RATING_SCALE.index(rule[3])):
            return rule
    raise ValueError(rating)


def build_dataset() -> dict:
    sec = {}
    for i, (key, sec_id, short, name, sec_type, issuer_id, p0, maturity) in enumerate(SECURITIES):
        bond = sec_type != "주식"
        code = isin(("QZ6" if bond else "QZ7") + short + ("01" if bond else "00"))
        prices = {}
        for k, d in enumerate(TRADE_DATES):
            wave = math.sin(1.3 * k + 0.9 * i) - math.sin(0.9 * i)
            shocked = d >= DOWNGRADE_DATE
            if key in PF_YIELD:
                y = PF_YIELD[key] + 0.0004 * wave + (SPREAD_SHOCK.get(key, 0.0) if shocked else 0.0)
                prices[d] = round(10000 / (1 + y * (maturity - d).days / 365), 2)
                continue
            m = 1 + (0.0006 if bond else 0.006) * wave
            if shocked:
                m *= PRICE_SHOCK.get(key, 1.0)
            p = p0 * m
            prices[d] = round(p, 2) if bond else int(round(p / tick(p)) * tick(p))
        support = SUPPORT_BY_KEY.get(key)
        sec[key] = {"key": key, "sec_id": sec_id, "short_code": short, "isin": code, "sec_name": name,
                    "sec_type": sec_type, "sec_class": "채무증권" if bond else "지분증권", "issuer_id": issuer_id,
                    "maturity_date": maturity, "oms_code": code if bond else "A" + short,
                    "guarantor_id": support[2] if support else None,
                    "support_type": support[3] if support else None, "prices": prices}

    funds, holdings = {}, []
    for oms, std_body, name, ftype, team, inception, total0 in FUNDS:
        invested = 0.0
        for key, w in START_WEIGHTS[oms].items():
            s = sec[key]
            unit = 100 if s["sec_class"] == "채무증권" else 10
            qty = int(round(w / 100 * total0 / s["prices"][START_DATE] / unit) * unit)
            invested += qty * s["prices"][START_DATE]
            holdings.append({"fund": oms, "key": key, "quantity": qty})
        funds[oms] = {"oms_fund_code": oms, "std_fund_code": isin(std_body), "fund_name": name, "fund_type": ftype,
                      "manager_team": team, "inception_date": inception, "cash_other_krw": int(round(total0 - invested))}

    held = {(h["fund"], h["key"]): h["quantity"] for h in holdings}
    options = []
    for option_id, fund, key, name, method, days, rate in OPTIONS:
        price = sec[key]["prices"][BASE_DATE]
        qty = held[(fund, key)]
        if days is None:
            days = (sec[key]["maturity_date"] - BASE_DATE).days
        options.append({"option_id": option_id, "fund": fund, "key": key, "option_name": name, "method": method,
                        "sell_qty": qty, "days_to_complete": days,
                        "est_cost_krw": int(round(qty * price * rate / 100, -3))})
    return {"securities": sec, "funds": funds, "holdings": holdings, "options": options}


def snapshot(sec: dict, funds: dict, holdings: list, day: dt.date, trades: list | None = None) -> dict:
    """펀드별 평가액·자산총액. trades는 (fund, key, 매도 수량, 비용) 목록이며 기준일 종가로 매도한 것으로 봅니다."""
    qty = {(h["fund"], h["key"]): h["quantity"] for h in holdings}
    cash = {f: v["cash_other_krw"] for f, v in funds.items()}
    for fund, key, sold, cost in trades or []:
        qty[(fund, key)] -= sold
        cash[fund] += sold * sec[key]["prices"][day] - cost
    out = {}
    for fund in funds:
        mv = {k: q * sec[k]["prices"][day] for (f, k), q in qty.items() if f == fund}
        out[fund] = {"mv": mv, "total": cash[fund] + sum(mv.values()),
                     "qty": {k: q for (f, k), q in qty.items() if f == fund}}
    return out


def limit_checks(sec: dict, snap: dict, day: dt.date) -> list:
    """펀드별 동일종목·실질 차주 합산 한도 점검(Notebook의 ops.limit_check와 같은 규칙). 수량 0인 보유는 뺍니다."""
    sec_rule = next(r for r in LIMIT_RULES if r[2] == "종목")
    rows = []
    for fund, f in snap.items():
        obligors = {}
        for key, mv in f["mv"].items():
            if f["qty"][key] == 0:
                continue
            s = sec[key]
            rows.append(_row(fund, "종목", s["sec_id"], s["sec_name"], mv, f["total"], sec_rule))
            if s["sec_class"] == "채무증권":
                obligor = s["guarantor_id"] or s["issuer_id"]
                obligors[obligor] = obligors.get(obligor, 0) + mv
        for obligor, mv in obligors.items():
            rating = rating_on(obligor, day)
            rows.append(_row(fund, "실질 차주", obligor, ISSUER_BY_ID[obligor]["issuer_name"], mv, f["total"],
                             obligor_rule(rating), rating))
    return rows


def _row(fund, target_type, target_id, target_name, mv, total, rule, rating=None):
    weight = mv / total * 100
    limit = rule[4]
    status = "초과" if weight > limit else ("주의" if weight >= limit * rule[5] / 100 else "정상")
    return {"fund": fund, "target_type": target_type, "target_id": target_id, "target_name": target_name,
            "mv": mv, "weight": weight, "limit": limit, "status": status, "rule_id": rule[0], "cure_days": rule[6],
            "rating": rating}


def first_breach(data: dict, fund: str, target_id: str):
    """현재 보유 수량을 그날 종가·등급에 적용했을 때 기준일까지 연속으로 초과한 첫 날짜."""
    sec, funds, holdings = data["securities"], data["funds"], data["holdings"]
    first = None
    for d in (d for d in TRADE_DATES if d <= BASE_DATE):
        row = next((r for r in limit_checks(sec, snapshot(sec, funds, holdings, d), d)
                    if r["fund"] == fund and r["target_id"] == target_id), None)
        first = (first or d) if row and row["status"] == "초과" else None
    return first


def evaluate_options(data: dict) -> list:
    """리밸런싱안별 처분 후 비중·한도 해소·기한 충족 여부와 비용 순위(Notebook의 ops.option_eval과 같은 규칙)."""
    sec, funds, holdings = data["securities"], data["funds"], data["holdings"]
    base = limit_checks(sec, snapshot(sec, funds, holdings, BASE_DATE), BASE_DATE)
    rows = []
    for o in data["options"]:
        breached = [r for r in base if r["fund"] == o["fund"] and r["status"] == "초과"]
        if not breached:
            continue
        deadline = min(first_breach(data, r["fund"], r["target_id"]) + dt.timedelta(days=r["cure_days"])
                       for r in breached)
        trade = [(o["fund"], o["key"], o["sell_qty"], o["est_cost_krw"])]
        after = [r for r in limit_checks(sec, snapshot(sec, funds, holdings, BASE_DATE, trade), BASE_DATE)
                 if r["fund"] == o["fund"]]
        by_id = {r["target_id"]: r for r in after}
        target = breached[0]
        done = BASE_DATE + dt.timedelta(days=o["days_to_complete"])
        rows.append({**o, "done_date": done, "deadline": deadline, "target_id": target["target_id"],
                     "target_name": target["target_name"],
                     "after_target_weight": by_id[target["target_id"]]["weight"] if target["target_id"] in by_id else 0.0,
                     "cures_limits": all(r["status"] != "초과" for r in after),
                     "meets_deadline": done <= deadline,
                     "sell_amount": o["sell_qty"] * sec[o["key"]]["prices"][BASE_DATE]})
    feasible = sorted((r for r in rows if r["cures_limits"] and r["meets_deadline"]),
                      key=lambda r: (r["est_cost_krw"], r["option_id"]))
    for rank, r in enumerate(feasible, 1):
        r["cost_rank"] = rank
    return rows


# ---------------------------------------------------------------- SQL

def q(v):
    if v is None:
        return "NULL"
    if isinstance(v, bool):
        raise TypeError("bool is not used")
    if isinstance(v, int):
        return str(v)
    if isinstance(v, float):
        return f"{v:.2f}"
    if isinstance(v, dt.date):
        return f"DATE '{v.isoformat()}'"
    return "'" + str(v).replace("'", "''") + "'"


HEADER = ("-- admin/postgres/build_sql.py가 만든 파일입니다. 직접 고치지 말고 build_sql.py를 고친 뒤 다시 만듭니다.\n"
          "-- Contoso 자산운용 실습용 원천 DB(가상). 모든 회사·펀드·종목·코드·등급·수치는 가상입니다.\n"
          "SET client_encoding = 'UTF8';\n")

TABLE_DDL = [
    ("ref_issuer", "기준정보: 발행사. issuer_type은 일반 기업·금융회사·SPC(부동산 PF 유동화 특수목적법인)", """
    issuer_id   varchar(10) PRIMARY KEY,
    issuer_name varchar(50) NOT NULL,
    issuer_type varchar(10) NOT NULL,
    industry    varchar(30) NOT NULL"""),
    ("ref_security", "기준정보: 종목. 운용시스템은 주식을 A+단축코드로, 채무증권을 ISIN으로 부름", """
    sec_id        varchar(10) PRIMARY KEY,
    isin          varchar(12) NOT NULL UNIQUE,
    short_code    varchar(6)  NOT NULL UNIQUE,
    sec_name      varchar(60) NOT NULL,
    sec_type      varchar(10) NOT NULL,
    sec_class     varchar(10) NOT NULL CHECK (sec_class IN ('지분증권', '채무증권')),
    issuer_id     varchar(10) NOT NULL REFERENCES am.ref_issuer (issuer_id),
    maturity_date date"""),
    ("ref_fund", "기준정보: 펀드. 운용시스템 코드와 사무관리 표준코드를 함께 가짐", """
    oms_fund_code  varchar(10) PRIMARY KEY,
    std_fund_code  varchar(12) NOT NULL UNIQUE,
    fund_name      varchar(60) NOT NULL,
    fund_type      varchar(10) NOT NULL,
    manager_team   varchar(30) NOT NULL,
    inception_date date NOT NULL"""),
    ("fa_fund_cash", "사무관리: 펀드별 현금·기타 자산(표준코드 기준)", """
    std_fund_code  varchar(12) NOT NULL,
    as_of_date     date NOT NULL,
    cash_other_krw bigint NOT NULL,
    PRIMARY KEY (std_fund_code, as_of_date)"""),
    ("oms_holding", "운용시스템: 펀드별 보유 수량(주식은 주, 채무증권은 액면 1만 원 단위)", """
    oms_fund_code varchar(10) NOT NULL,
    sec_code      varchar(12) NOT NULL,
    quantity      bigint NOT NULL,
    as_of_date    date NOT NULL,
    PRIMARY KEY (oms_fund_code, sec_code)"""),
    ("mkt_price", "시세: ISIN별 일별 종가(채무증권은 액면 1만 원당 가격)", """
    isin        varchar(12) NOT NULL,
    trade_date  date NOT NULL,
    close_price numeric(12, 2) NOT NULL,
    PRIMARY KEY (isin, trade_date)"""),
    ("cmp_limit_rule", "컴플라이언스: 투자 한도 규칙(교육용 가정). 실질 차주 규칙은 min_rating 이상 등급에 적용하고, "
                       "NULL이면 나머지 모든 등급과 무등급에 적용", """
    rule_id        varchar(12) PRIMARY KEY,
    rule_name      varchar(40) NOT NULL,
    scope          varchar(10) NOT NULL,
    min_rating     varchar(4),
    limit_pct      numeric(5, 2) NOT NULL,
    warn_ratio_pct numeric(5, 2) NOT NULL,
    cure_days      integer NOT NULL,
    legal_basis    varchar(120) NOT NULL,
    rule_text      varchar(400) NOT NULL"""),
    ("crd_issuer_rating", "신용심사: 발행사 장기 신용등급 이력(가상 신용평가사)", """
    issuer_id      varchar(10) NOT NULL,
    rating         varchar(4)  NOT NULL,
    effective_date date NOT NULL,
    agency         varchar(30) NOT NULL,
    PRIMARY KEY (issuer_id, effective_date)"""),
    ("crd_credit_support", "신용심사: 부동산 PF 유동화증권의 신용보강 약정(ISIN 기준, 보강 제공자는 발행사 ID)", """
    support_id     varchar(12) PRIMARY KEY,
    isin           varchar(12) NOT NULL,
    guarantor_id   varchar(10) NOT NULL,
    support_type   varchar(20) NOT NULL,
    project_name   varchar(40) NOT NULL,
    agreement_date date NOT NULL"""),
    ("oms_rebalance_option", "운용시스템: 트레이딩 데스크가 준비한 리밸런싱 후보안(운용시스템 코드 기준)", """
    option_id        varchar(10) PRIMARY KEY,
    oms_fund_code    varchar(10) NOT NULL,
    sec_code         varchar(12) NOT NULL,
    option_name      varchar(80) NOT NULL,
    method           varchar(20) NOT NULL,
    sell_qty         bigint NOT NULL,
    days_to_complete integer NOT NULL,
    est_cost_krw     bigint NOT NULL,
    prepared_date    date NOT NULL"""),
]
SOURCE_TABLES = [t for t, _, _ in TABLE_DDL]


def schema_sql() -> str:
    names = ", ".join(f"am.{t}" for t in reversed(SOURCE_TABLES))
    parts = [HEADER,
             "CREATE SCHEMA IF NOT EXISTS am;\n",
             "DO $$\nBEGIN\n    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'am_reader') THEN\n"
             "        CREATE ROLE am_reader NOLOGIN;\n    END IF;\nEND\n$$;\n",
             f"DROP TABLE IF EXISTS {names};\n"]
    for table, comment, body in TABLE_DDL:
        parts.append(f"CREATE TABLE am.{table} ({body}\n);\nCOMMENT ON TABLE am.{table} IS {q(comment)};\n")
    parts.append("GRANT USAGE ON SCHEMA am TO am_reader;\n"
                 "GRANT SELECT ON ALL TABLES IN SCHEMA am TO am_reader;\n"
                 "ALTER DEFAULT PRIVILEGES IN SCHEMA am GRANT SELECT ON TABLES TO am_reader;\n")
    return "\n".join(parts)


def insert(table: str, columns: list, rows: list) -> str:
    values = ",\n".join("(" + ", ".join(q(v) for v in row) + ")" for row in rows)
    return f"INSERT INTO am.{table} ({', '.join(columns)}) VALUES\n{values};\n"


def data_sql(data: dict) -> str:
    sec, funds = data["securities"], data["funds"]
    parts = [HEADER, "BEGIN;\n", f"TRUNCATE {', '.join('am.' + t for t in SOURCE_TABLES)};\n",
             insert("ref_issuer", ["issuer_id", "issuer_name", "issuer_type", "industry"], ISSUERS),
             insert("ref_security", ["sec_id", "isin", "short_code", "sec_name", "sec_type", "sec_class", "issuer_id",
                                     "maturity_date"],
                    [(s["sec_id"], s["isin"], s["short_code"], s["sec_name"], s["sec_type"], s["sec_class"],
                      s["issuer_id"], s["maturity_date"]) for s in sec.values()]),
             insert("ref_fund", ["oms_fund_code", "std_fund_code", "fund_name", "fund_type", "manager_team",
                                 "inception_date"],
                    [(f["oms_fund_code"], f["std_fund_code"], f["fund_name"], f["fund_type"], f["manager_team"],
                      f["inception_date"]) for f in funds.values()]),
             insert("fa_fund_cash", ["std_fund_code", "as_of_date", "cash_other_krw"],
                    [(f["std_fund_code"], BASE_DATE, f["cash_other_krw"]) for f in funds.values()]),
             insert("oms_holding", ["oms_fund_code", "sec_code", "quantity", "as_of_date"],
                    [(h["fund"], sec[h["key"]]["oms_code"], h["quantity"], BASE_DATE) for h in data["holdings"]]),
             insert("mkt_price", ["isin", "trade_date", "close_price"],
                    [(s["isin"], d, float(p)) for s in sec.values() for d, p in s["prices"].items()]),
             insert("cmp_limit_rule", ["rule_id", "rule_name", "scope", "min_rating", "limit_pct", "warn_ratio_pct",
                                       "cure_days", "legal_basis", "rule_text"], LIMIT_RULES),
             insert("crd_issuer_rating", ["issuer_id", "rating", "effective_date", "agency"],
                    [(i, r, d, AGENCY) for i, r, d in RATINGS]),
             insert("crd_credit_support", ["support_id", "isin", "guarantor_id", "support_type", "project_name",
                                           "agreement_date"],
                    [(sid, sec[key]["isin"], g, t, p, d) for sid, key, g, t, p, d in SUPPORTS]),
             insert("oms_rebalance_option", ["option_id", "oms_fund_code", "sec_code", "option_name", "method",
                                             "sell_qty", "days_to_complete", "est_cost_krw", "prepared_date"],
                    [(o["option_id"], o["fund"], sec[o["key"]]["oms_code"], o["option_name"], o["method"],
                      o["sell_qty"], o["days_to_complete"], o["est_cost_krw"], BASE_DATE) for o in data["options"]]),
             "COMMIT;\n"]
    return "\n".join(parts)


def expected_text(data: dict) -> str:
    sec, funds, holdings = data["securities"], data["funds"], data["holdings"]
    snap = snapshot(sec, funds, holdings, BASE_DATE)
    checks = limit_checks(sec, snap, BASE_DATE)
    lines = [f"기준일 {BASE_DATE} (등급 하향 {DOWNGRADE_DATE})"]
    for fund, f in snap.items():
        lines.append(f"{fund} {funds[fund]['fund_name']} 자산총액 {f['total']:,.0f}원, 보유 {len(f['mv'])}종목, "
                     f"현금·기타 {funds[fund]['cash_other_krw']:,}원")
    lines.append("\n[한도 점검: 정상이 아닌 대상]")
    for r in checks:
        if r["status"] != "정상":
            first = first_breach(data, r["fund"], r["target_id"]) if r["status"] == "초과" else None
            lines.append(f"{r['fund']} {r['target_type']} {r['target_name']}: {r['weight']:.2f}% / 한도 "
                         f"{r['limit']:.2f}% ({r['rule_id']}) → {r['status']}"
                         + (f" (초과 시작 {first}, 해소 기한 {first + dt.timedelta(days=r['cure_days'])})"
                            if first else ""))
    lines.append("\n[실질 차주 합산 비중]")
    for r in sorted((r for r in checks if r["target_type"] == "실질 차주"), key=lambda r: (r["target_id"], r["fund"])):
        lines.append(f"{r['target_name']}({r['rating'] or '무등급'}) {r['fund']}: {r['weight']:.2f}% / 한도 "
                     f"{r['limit']:.2f}% → {r['status']}")
    before = max(d for d in TRADE_DATES if d < DOWNGRADE_DATE)
    lines.append(f"\n[등급 하향 전 거래일 {before}의 Tailspin건설 실질 차주 합산]")
    for r in limit_checks(sec, snapshot(sec, funds, holdings, before), before):
        if r["target_id"] == "ISS-301":
            lines.append(f"{r['fund']}: {r['weight']:.2f}% / 한도 {r['limit']:.2f}% ({r['rating']}, {r['rule_id']}) "
                         f"→ {r['status']}")
    lines.append("\n[함정 확인: 신용보강 제공자, 지분증권 제외, 동일종목]")
    for key in ("ALP1", "ALP2", "ALP3"):
        s = sec[key]
        lines.append(f"{s['sec_name']} {s['isin']}: 발행사 {ISSUER_BY_ID[s['issuer_id']]['issuer_name']}, "
                     f"실질 차주 {ISSUER_BY_ID[s['guarantor_id']]['issuer_name']}({s['support_type']})")
    stock = next(r for r in checks if r["fund"] == "MXBL01" and r["target_id"] == sec["TSP-S"]["sec_id"])
    obligor = next(r for r in checks if r["fund"] == "MXBL01" and r["target_id"] == "ISS-301")
    lines.append(f"MXBL01 {stock['target_name']} {stock['weight']:.2f}% ({stock['rule_id']} {stock['status']}) — "
                 f"실질 차주 합산 {obligor['weight']:.2f}% {obligor['status']}, 주식을 잘못 넣으면 "
                 f"{obligor['weight'] + stock['weight']:.2f}%")
    top = max((r for r in checks if r["target_type"] == "종목"), key=lambda r: r["weight"])
    lines.append(f"동일종목 최고 비중: {top['fund']} {top['target_name']} {top['weight']:.2f}% → {top['status']}")
    lines.append("\n[리밸런싱안 평가]")
    rows = evaluate_options(data)
    for r in rows:
        lines.append(f"{r['option_id']} {r['option_name']}: {r['sell_qty']:,} 처분 {r['sell_amount']:,.0f}원, "
                     f"비용 {r['est_cost_krw']:,}원, {r['days_to_complete']}일 → 완료 {r['done_date']} / 기한 "
                     f"{r['deadline']}, 처분 후 {r['target_name']} {r['after_target_weight']:.2f}%, "
                     f"한도 해소 {r['cures_limits']}, 기한 충족 {r['meets_deadline']}, 비용 순위 {r.get('cost_rank')}")
    best = next(r for r in rows if r.get("cost_rank") == 1)
    after = snapshot(sec, funds, holdings, BASE_DATE, [(best["fund"], best["key"], best["sell_qty"], best["est_cost_krw"])])
    lines.append(f"\n[{best['option_id']} 반영 후 {best['fund']}]")
    for r in limit_checks(sec, after, BASE_DATE):
        if r["fund"] == best["fund"] and r["status"] != "정상":
            lines.append(f"{r['target_type']} {r['target_name']}: {r['weight']:.2f}% / 한도 {r['limit']:.2f}% → "
                         f"{r['status']}")
    lines.append(f"자산총액 {after[best['fund']]['total']:,.0f}원, {sec[best['key']]['sec_name']} "
                 f"{after[best['fund']]['qty'][best['key']]:,}")
    lines.append("\n[원천 테이블 행 수]")
    lines.append(", ".join(f"{t} {n}" for t, n in source_counts(data).items()))
    return "\n".join(lines)


def source_counts(data: dict) -> dict:
    counts = {"ref_issuer": len(ISSUERS), "ref_security": len(SECURITIES), "ref_fund": len(FUNDS),
              "fa_fund_cash": len(FUNDS), "oms_holding": len(data["holdings"]),
              "mkt_price": len(SECURITIES) * len(TRADE_DATES), "cmp_limit_rule": len(LIMIT_RULES),
              "crd_issuer_rating": len(RATINGS), "crd_credit_support": len(SUPPORTS),
              "oms_rebalance_option": len(data["options"])}
    return {t: counts[t] for t in SOURCE_TABLES}


def check_sql(data: dict) -> str:
    counts = source_counts(data)
    values = ",\n".join(f"    ({q(t)}, (SELECT count(*) FROM am.{t}), {n})" for t, n in counts.items())
    return (HEADER
            + f"-- 참가자 로그인(pNNN)으로 접속해 실행합니다. {len(counts)}개 테이블 모두 OK이고 can_write가 false여야 합니다.\n"
            + "SELECT table_name, actual_rows, expected_rows,\n"
            + "       CASE WHEN actual_rows = expected_rows THEN 'OK' ELSE '확인 필요' END AS result\n"
            + f"FROM (VALUES\n{values}\n) AS t(table_name, actual_rows, expected_rows);\n\n"
            + "SELECT current_user AS login, has_table_privilege('am.ref_fund', 'INSERT') AS can_write;\n")


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true", help="SQL 파일이 최신인지 확인")
    parser.add_argument("--expected", action="store_true", help="정답 수치 출력")
    args = parser.parse_args()
    data = build_dataset()
    if args.expected:
        print(expected_text(data))
        return
    outputs = {SCHEMA_FILE: schema_sql(), DATA_FILE: data_sql(data), CHECK_FILE: check_sql(data)}
    if args.check:
        stale = [p.name for p, text in outputs.items() if not p.exists() or p.read_text(encoding="utf-8") != text]
        if stale:
            sys.exit("Out of date (run python admin/postgres/build_sql.py): " + ", ".join(stale))
        return
    for path, text in outputs.items():
        path.write_text(text, encoding="utf-8", newline="\n")
        print(f"built {path.relative_to(HERE.parents[1])}")


if __name__ == "__main__":
    main()
