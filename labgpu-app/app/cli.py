"""관리 CLI.

  python -m app.cli add-user --username alice --display-name "앨리스" [--alias alice]
      비밀번호는 프롬프트로 입력(또는 환경변수 SEED_PASSWORD). 이미 있으면 갱신.
  python -m app.cli add-server --id lab-server-01 --name "연구실 GPU 서버" --source real
  python -m app.cli list
  python -m app.cli send-test-mail --to 받는주소   (SMTP 설정 확인)
"""
import argparse
import getpass
import os
import sys

from sqlalchemy import select

from app.db import get_sessionmaker
from app.models import Gpu, GpuServer, User
from app.security import hash_password


def add_user(a: argparse.Namespace) -> None:
    password = os.environ.get("SEED_PASSWORD") or getpass.getpass(f"{a.username} 비밀번호: ")
    if not password:
        sys.exit("비밀번호를 입력해 주세요.")
    with get_sessionmaker()() as db:
        user = db.execute(select(User).where(User.username == a.username)).scalar_one_or_none()
        if user is None:
            user = User(username=a.username, display_name=a.display_name or a.username, password_hash="")
            db.add(user)
        if a.display_name:
            user.display_name = a.display_name
        if a.alias is not None:
            user.gpu_account_alias = a.alias or None
        user.password_hash = hash_password(password)
        db.commit()
        print(f"user saved: {user.username}")


def add_server(a: argparse.Namespace) -> None:
    with get_sessionmaker()() as db:
        server = db.get(GpuServer, a.id) or GpuServer(id=a.id)
        server.display_name = a.name
        server.source = a.source
        db.merge(server)
        db.commit()
        print(f"server saved: {a.id} ({a.source})")


def list_all(_: argparse.Namespace) -> None:
    with get_sessionmaker()() as db:
        print("servers:")
        for s in db.execute(select(GpuServer).order_by(GpuServer.id)).scalars():
            print(f"  {s.id}  {s.source}  {s.display_name}")
        print("gpus:")
        for g in db.execute(select(Gpu).order_by(Gpu.server_id, Gpu.gpu_index)).scalars():
            print(f"  {g.server_id} #{g.gpu_index} {g.model}  {g.state}")
        print("users:")
        for u in db.execute(select(User).order_by(User.username)).scalars():
            print(f"  {u.username}  {u.display_name}  alias={u.gpu_account_alias or '-'}")


def send_test_mail(a: argparse.Namespace) -> None:
    from app.config import get_settings
    from app.services.mailer import send_mail

    s = get_settings()
    if not s.mail_configured:
        sys.exit("SMTP_HOST와 MAIL_FROM을 .env에 설정해 주세요.")
    send_mail(s, a.to, "[언제비어?] 테스트 메일", "메일 알림 설정이 정상입니다.")
    print(f"sent to {a.to}")


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="python -m app.cli")
    sub = p.add_subparsers(dest="cmd", required=True)

    u = sub.add_parser("add-user", help="사용자 추가/갱신")
    u.add_argument("--username", required=True)
    u.add_argument("--display-name")
    u.add_argument("--alias", help="GPU 서버에서 보이는 사용자 가명(Agent alias map 값)")
    u.set_defaults(func=add_user)

    s = sub.add_parser("add-server", help="GPU 서버 등록")
    s.add_argument("--id", required=True)
    s.add_argument("--name", required=True)
    s.add_argument("--source", choices=["real", "mock"], required=True)
    s.set_defaults(func=add_server)

    sub.add_parser("list", help="등록 현황").set_defaults(func=list_all)

    m = sub.add_parser("send-test-mail", help="SMTP 설정 확인용 테스트 메일")
    m.add_argument("--to", required=True)
    m.set_defaults(func=send_test_mail)

    args = p.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
