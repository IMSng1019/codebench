from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from django.contrib.auth.models import User
from django.db import connections
from django.test import Client, TransactionTestCase

from core.models import Credential

from .test_auth import PW, send


def race(function, workers=2):
    ready = Barrier(workers)

    def run(i):
        try:
            ready.wait(timeout=10)
            return function(i)
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=workers) as pool:
        return list(pool.map(run, range(workers)))


class RedeemRace(TransactionTestCase):
    def test_one_redemption_only(self):
        owner = User.objects.create_user("owner", is_staff=True)
        self.client.force_login(owner)
        token = send(self.client, "admin/manage", action="invite").json()["token"]

        def join(index):
            response = send(
                Client(), "auth/redeem", token=token, username=f"student{index}", password=PW
            )
            return response.status_code

        self.assertEqual(sorted(race(join)), [200, 400])
        self.assertEqual(User.objects.filter(is_staff=False).count(), 1)
        self.assertIsNotNone(Credential.objects.get().used_at)
