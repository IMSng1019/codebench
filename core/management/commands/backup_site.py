from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand

from core.backup import backup, verify_backup


class Command(BaseCommand):
    help = "在线创建数据库与全部附件的一致备份，移除会话和一次性凭证。"

    def add_arguments(self, parser):
        parser.add_argument("directory", type=Path)

    def handle(self, *args, **opts):
        out = backup(Path(settings.DATABASES["default"]["NAME"]), opts["directory"])
        info = verify_backup(out)
        self.stdout.write(f"已验证 {info['bytes']} 字节，备份位置 {out}")
