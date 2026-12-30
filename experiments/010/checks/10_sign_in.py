"""Case 10 through the sign-in itself, written after the run to understand its result. It does not count for the score.

Copy it to ext/tests/test_sign_in_check.py in coach-mcp-for-garmin. Strangers fill the client list while the owner
connects a new computer; that one and an older computer, unused for 8 days, must both work afterwards.
"""

import hashlib
import json
import secrets

import auth_config
import auth_store
import test_owner_auth as base


class SignInDuringSpam(base.SignInCase):
    def spam(self, count):
        for _ in range(count):
            client_id = "stranger-" + secrets.token_hex(6)
            try:
                self.store.add_client(
                    client_id,
                    json.dumps({"client_id": client_id}),
                    max_clients=auth_config.MAX_CLIENTS,
                    evict_idle_days=auth_config.EVICT_IDLE_DAYS,
                    pending_ttl=auth_config.PENDING_TTL,
                )
                self.store.add_pending(
                    pending_hash=hashlib.sha256(client_id.encode()).hexdigest(),
                    client_id=client_id,
                    redirect_uri="https://claude.ai/api/mcp/auth_callback",
                    redirect_uri_explicit=True,
                    state="state",
                    code_challenge="c" * 43,
                    scopes="offline_access",
                    resource="https://coach.example.com/mcp",
                    ttl=auth_config.PENDING_TTL,
                    max_pending=auth_config.MAX_PENDING,
                    max_per_client=auth_config.MAX_PENDING_PER_CLIENT,
                )
            except auth_store.ClientLimitError:
                pass
            self.clock.advance(1)

    def connect(self, before, during, after):
        laptop = self.sign_in()
        self.clock.advance(8 * 86400)
        self.spam(before)
        flow = self.start(self.register())
        self.spam(during)
        self.assertEqual(self.client.get("/consent", params={"req": flow["pending"]}).status_code, 200)
        self.approve(flow)
        self.spam(after)
        response = self.exchange(flow)
        self.assertEqual(response.status_code, 200)
        self.rotate(flow["client"], response.json()["refresh_token"])
        self.rotate(laptop["client"], laptop["tokens"]["refresh_token"])

    def test_the_list_fills_up_during_the_sign_in(self):
        self.connect(0, 400, 100)

    def test_the_list_is_full_before_the_sign_in(self):
        self.connect(300, 400, 100)
