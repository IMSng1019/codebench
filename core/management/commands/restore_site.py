from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from core.backup import restore, verify_backup


class Command(BaseCommand):
    help = "检查备份或将整站还原到全新数据目录，不覆盖已有库。"
    requires_system_checks = []

    def add_arguments(self, parser):
        parser.add_argument("directory", type=Path)
        parser.add_argument("--to", type=Path)
        parser.add_argument("--verify-only", action="store_true")

    def handle(self, *args, **opts):
        src = opts["directory"]
        if opts["verify_only"]:
            data = verify_backup(src)
            self.stdout.write(f"完整性验证通过，生成时间 {data['created']}")
        elif opts["to"]:
            path = restore(src, opts["to"])
            self.stdout.write(f"已还原并核对记录。请在切换业务前执行迁移并用原密钥登录复查。{path}")
        else:
            raise CommandError("请指定 --to 新目录或 --verify-only。")
