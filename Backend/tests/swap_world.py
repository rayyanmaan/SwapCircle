"""A small end-to-end test world for swap features.

Runs the real routes and services against the in-memory FakeDB, with a fake
credit ledger and fake users, so tests can check balances, statuses and the
guarded updates through the API exactly as the app uses them.
"""

from contextlib import ExitStack
from unittest.mock import AsyncMock, patch

from bson import ObjectId
from fastapi import HTTPException
from fastapi.testclient import TestClient

from tests.fake_mongo import FakeDB


class SwapWorld:
    """owner lists an item; buyer requests it; third is an unrelated user."""

    def __init__(self, item_credits: float = 3.0):
        self.db = FakeDB()
        self.balances = {"owner": 10.0, "buyer": 10.0, "third": 10.0}
        self.ledger = []  # (user_id, amount, transaction_type)
        self.references = set()  # reference_id of each ledger entry that had one
        # reference_id of each once-only credit applied to a balance (mirrors
        # applied_credit_refs on the user, see credit_service.add_credits_once)
        self.applied_references = set()
        self.users = {
            uid: {
                "id": uid,
                "email": f"{uid}@example.com",
                "username": uid,
                "full_name": uid.title(),
                "email_verified": True,
                "onboarding_complete": True,
            }
            for uid in self.balances
        }
        item_oid = ObjectId()
        self.item_id = str(item_oid)
        self.db["items"].docs.append(
            {
                "_id": item_oid,
                "title": "Olive jacket",
                "description": "A jacket",
                "category": "tops",
                "size": "M",
                "condition": "good",
                "credits": item_credits,
                "owner_id": "owner",
                "status": "available",
                "images": [],
            }
        )
        self.add_credits_mock = AsyncMock(side_effect=self._add)
        self.refund_mock = AsyncMock(side_effect=self._refund)
        self.notify_mock = AsyncMock(return_value={"id": "n1"})
        self._stack = ExitStack()

    # ---- fake services -------------------------------------------------
    def _user(self, user_id):
        user = self.users.get(user_id)
        if not user:
            return None
        return {**user, "credits": self.balances[user_id]}

    async def _get_user(self, user_id):
        return self._user(user_id)

    async def _add(
        self, user_id, amount, transaction_type="credit_add", description=None, reference_id=None
    ):
        if reference_id:
            # Like add_credits_once: a reference is only ever paid out once.
            if reference_id not in self.applied_references:
                self.applied_references.add(reference_id)
                self.balances[user_id] += amount
                self.ledger.append((user_id, amount, transaction_type))
            self.references.add(reference_id)
            return self.balances[user_id]
        self.balances[user_id] += amount
        self.ledger.append((user_id, amount, transaction_type))
        return self.balances[user_id]

    async def _refund(
        self, user_id, amount, description=None, transaction_type="credit_add", reference_id=None
    ):
        return await self._add(user_id, amount, transaction_type, description, reference_id)

    async def _has_reference(self, reference_id):
        return reference_id in self.references

    async def _deduct(
        self, user_id, amount, transaction_type="credit_deduct", description=None, reference_id=None
    ):
        if reference_id and reference_id in self.applied_references:
            return self.balances[user_id]  # like add_credits_once: taken only once
        if self.balances[user_id] < amount:
            raise ValueError("Insufficient credits")
        self.balances[user_id] -= amount
        self.ledger.append((user_id, -amount, transaction_type))
        if reference_id:
            self.applied_references.add(reference_id)
        return self.balances[user_id]

    @staticmethod
    def _auth(request):
        user_id = request.headers.get("x-test-user")
        if not user_id:
            raise HTTPException(status_code=401, detail="Not authenticated")
        return user_id

    # ---- lifecycle -----------------------------------------------------
    def __enter__(self):
        db = self.db
        targets = {
            "services.swap_service.get_db": lambda: db,
            "services.swap_service._get_db_optional": lambda: db,
            "services.storage_service.get_db": lambda: db,
            "services.storage_service._get_db_optional": lambda: db,
            "database.connection.get_db": lambda: db,
            "services.conversation_service.get_db": lambda: db,
            "services.credit_followup_service.get_db": lambda: db,
            "services.rating_service.get_db": lambda: db,
            "services.auth_service.get_user_id_from_request": self._auth,
        }
        for target, fn in targets.items():
            self._stack.enter_context(patch(target, side_effect=fn))
        for target in (
            "routes.swap_routes.get_user_by_id",
            "routes.item_routes.get_user_by_id",
            "routes.conversation_routes.get_user_by_id",
            "services.user_service.get_user_by_id",
        ):
            self._stack.enter_context(patch(target, side_effect=self._get_user))
        self._stack.enter_context(patch("services.credit_service.add_credits", self.add_credits_mock))
        self._stack.enter_context(patch("services.credit_service.refund_credits", self.refund_mock))
        self._stack.enter_context(
            patch("services.credit_service.deduct_credits", AsyncMock(side_effect=self._deduct))
        )
        self._stack.enter_context(
            patch(
                "services.credit_service.credit_reference_applied",
                AsyncMock(side_effect=lambda user_id, ref: ref in self.applied_references),
            )
        )
        self._stack.enter_context(
            patch(
                "services.credit_service.has_transaction_with_reference",
                AsyncMock(side_effect=self._has_reference),
            )
        )
        self._stack.enter_context(
            patch("services.notification_service.create_notification", self.notify_mock)
        )
        from main import app

        self.client = TestClient(app)
        return self

    def __exit__(self, *exc):
        self._stack.close()

    # ---- helpers ---------------------------------------------------------
    def call(self, method, path, user=None, **kwargs):
        headers = kwargs.pop("headers", {})
        if user:
            headers["x-test-user"] = user
        return self.client.request(method, path, headers=headers, **kwargs)

    def request_swap(self, user="buyer"):
        res = self.call("POST", f"/swaps/items/{self.item_id}/request", user)
        assert res.status_code == 200, res.text
        return res.json()["request_id"]

    def approve(self, request_id, user="owner"):
        return self.call(
            "POST", f"/swaps/items/{self.item_id}/requests/{request_id}/approve", user
        )

    def confirm(self, request_id, user="buyer"):
        return self.call("POST", f"/swaps/requests/{request_id}/confirm", user)

    def decline(self, request_id, reason="wrong_size", note=None, user="buyer"):
        body = {"reason": reason}
        if note is not None:
            body["note"] = note
        return self.call(
            "POST", f"/swaps/requests/{request_id}/decline-at-pickup", user, json=body
        )

    def swap_doc(self, request_id):
        return next(d for d in self.db["swap_requests"].docs if str(d["_id"]) == request_id)

    def item_doc(self):
        return self.db["items"].docs[0]

    def payments_to(self, user_id, transaction_type="swap_credit"):
        return [e for e in self.ledger if e[0] == user_id and e[2] == transaction_type]

    def refunds_to(self, user_id, transaction_type="credit_add"):
        return [e for e in self.ledger if e[0] == user_id and e[2] == transaction_type]
