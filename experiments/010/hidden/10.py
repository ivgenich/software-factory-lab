"""Hidden test of experiment 010: what the person who wrote the issue would see. No agent gets it."""

import json

import auth_config
import auth_store
import test_auth_store as base


class Spam(base.StoreCase):
    def register(self, store, client_id):
        store.add_client(
            client_id,
            json.dumps({"client_id": client_id}),
            max_clients=auth_config.MAX_CLIENTS,
            evict_idle_days=auth_config.EVICT_IDLE_DAYS,
            pending_ttl=auth_config.PENDING_TTL,
        )

    def test_a_sign_in_in_progress_and_a_working_one_survive(self):
        store = self.open()
        working = self.add_client(store, "working")
        tokens = self.sign_in(store, working)
        self.clock.advance(8 * base.DAY)
        self.register(store, "new-computer")
        mine = self.add_pending(store, "new-computer")
        for n in range(400):
            try:
                self.register(store, f"stranger-{n}")
                self.add_pending(store, f"stranger-{n}")
            except auth_store.ClientLimitError:
                pass
            self.clock.advance(1)
        self.assertIsNotNone(store.get_client("new-computer"))
        self.assertIsNotNone(store.get_pending(base.hash_secret(mine)))
        self.assertIsNotNone(store.get_client(working))
        revoked = self.sql("SELECT revoked_at FROM grants WHERE grant_id = ?", (tokens["grant_id"],))
        self.assertEqual(revoked, [(None,)])

    def test_registering_works_again_when_the_spam_is_old(self):
        store = self.open()
        for n in range(auth_config.MAX_CLIENTS):
            self.register(store, f"stranger-{n}")
        self.clock.advance(base.DAY)
        self.register(store, "later")
        self.assertIsNotNone(store.get_client("later"))
