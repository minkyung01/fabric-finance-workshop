#!/usr/bin/env python3
"""참가자별 PostgreSQL 읽기 전용 로그인(pNNN)을 만드는 SQL과 배포용 CSV를 생성합니다(관리자 전용).

    python admin/postgres/create_logins.py --participants p011-p022 --server fabric-handson-psql
    python admin/postgres/create_logins.py --participants p011,p015-p016 --server fabric-handson-psql --force

생성 파일(admin/postgres/out/, Git에서 제외):
    logins.sql                참가자 로그인 생성 또는 비밀번호 재설정. 서버 관리자로 contoso_am에 접속해 실행
    drop_logins.sql           실습 후 참가자 로그인 삭제(서버를 바로 삭제할 때는 필요 없음)
    participant-logins.csv    참가자에게 나눠 줄 접속 정보(participant,server,port,database,user,password)

로그인은 01_schema.sql이 만든 am_reader 역할만 받으므로 am 스키마를 읽을 수만 있습니다.
비밀번호는 실행할 때마다 새로 만들어지므로, 이미 나눠 준 뒤에는 --force 없이 다시 실행하지 않습니다.
"""
from __future__ import annotations

import argparse
import csv
import secrets
import string
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from provision import participants  # noqa: E402

ALPHABET = string.ascii_letters + string.digits


def password(length: int = 20) -> str:
    while True:
        value = "".join(secrets.choice(ALPHABET) for _ in range(length))
        if any(c.islower() for c in value) and any(c.isupper() for c in value) and any(c.isdigit() for c in value):
            return value


def server_host(name: str) -> str:
    return name if "." in name else f"{name}.postgres.database.azure.com"


def logins_sql(logins: dict, database: str) -> str:
    parts = [f"-- 참가자 읽기 전용 로그인 {len(logins)}개. 서버 관리자 계정으로 {database} 데이터베이스에 접속해 실행합니다.",
             "-- 비밀번호가 들어 있으므로 실행 후 삭제하고 Git에 올리지 않습니다.\n"]
    for user, pw in logins.items():
        parts.append(f"""DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{user}') THEN
        CREATE ROLE {user} LOGIN PASSWORD '{pw}';
    ELSE
        ALTER ROLE {user} WITH LOGIN PASSWORD '{pw}';
    END IF;
END
$$;
GRANT am_reader TO {user};
""")
    return "\n".join(parts)


def drop_sql(logins: dict) -> str:
    return "-- 실습 후 참가자 로그인 삭제\n" + "".join(f"DROP ROLE IF EXISTS {user};\n" for user in logins)


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--participants", required=True, help="예: p011-p022 또는 p011,p015-p016")
    parser.add_argument("--server", default="<server-name>", help="서버 이름 또는 FQDN (예: fabric-handson-psql)")
    parser.add_argument("--database", default="contoso_am")
    parser.add_argument("--out", default=str(HERE / "out"), help="출력 폴더 (기본 admin/postgres/out)")
    parser.add_argument("--force", action="store_true", help="이미 만든 파일을 덮어쓰고 비밀번호를 새로 만듦")
    args = parser.parse_args()

    users = participants(args.participants)
    bad = [u for u in users if not (u.startswith("p") and u[1:].isdigit())]
    if bad:
        sys.exit(f"참가자 ID는 pNNN 형식이어야 합니다: {', '.join(bad)}")
    out = Path(args.out)
    files = {name: out / name for name in ("logins.sql", "drop_logins.sql", "participant-logins.csv")}
    if not args.force and any(p.exists() for p in files.values()):
        sys.exit(f"{out}에 이미 파일이 있습니다. 비밀번호를 새로 만들려면 --force를 붙이세요.")
    out.mkdir(parents=True, exist_ok=True)

    logins = {user: password() for user in users}
    files["logins.sql"].write_text(logins_sql(logins, args.database), encoding="utf-8", newline="\n")
    files["drop_logins.sql"].write_text(drop_sql(logins), encoding="utf-8", newline="\n")
    with files["participant-logins.csv"].open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["participant", "server", "port", "database", "user", "password"])
        for user, pw in logins.items():
            writer.writerow([user, server_host(args.server), 5432, args.database, user, pw])
    print(f"{len(logins)}명: {', '.join(users)}")
    for path in files.values():
        print(f"  {path}")


if __name__ == "__main__":
    main()
