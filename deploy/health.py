"""Health check from inside the isolated app network. No secrets or account data."""

import http.client
import os
import sys

http = http.client.HTTPConnection("127.0.0.1", 8000, timeout=5)
try:
    http.request(
        "GET",
        "/healthz",
        headers={"Host": os.environ["CB_HOSTS"].split(",")[0], "X-Forwarded-Proto": "https"},
    )
    response = http.getresponse()
    sys.exit(0 if response.status == 200 else 1)
finally:
    http.close()
