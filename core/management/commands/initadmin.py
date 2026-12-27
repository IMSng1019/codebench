import getpass
import sys

from django.contrib.auth.models import User
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from core.auth import set_password, username_of
from core.http import Error, audit


class Command(BaseCommand):
    help = "在空数据库创建首位站点管理员。仅接受交互式密码或标准输入。"

    def add_arguments(self, parser):
        parser.add_argument("username")
        parser.add_argument("--password-stdin", action="store_true")

    def handle(self, *args, **options):
        if User.objects.exists():
            raise CommandError("站点已经初始化。")
        try:
            admin = User(username=username_of(options["username"]), is_staff=True)
            if options["password_stdin"]:
                password = sys.stdin.readline().rstrip("\r\n")
            else:
                password = getpass.getpass("管理员密码（至少 12 字符） ")
                if password != getpass.getpass("再输入一次 "):
                    raise CommandError("两次输入不同。")
            set_password(admin, password)
        except Error as err:
            raise CommandError(str(err)) from err
        with transaction.atomic():
            if User.objects.exists():
                raise CommandError("站点已经初始化。")
            admin.save()
            audit(admin, "admin.bootstrap")
        self.stdout.write("管理员已初始化。")
