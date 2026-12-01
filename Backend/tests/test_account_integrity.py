"""Regression tests for user-field persistence and credit integrity.

Covers:
- membership tier and onboarding/campus fields actually being saved
- users not being able to grant themselves credits
- credit top-ups requiring a successful (mock) payment
"""
import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from services import user_service

VALID_CARD = {
    "cardNumber": "4242424242424242",
    "expiryDate": "12/30",
    "cvv": "123",
    "cardholderName": "Test User",
}


def _mock_users_collection():
    collection = MagicMock()
    collection.update_one = AsyncMock(return_value=MagicMock(matched_count=1))
    collection.find_one = AsyncMock(
        return_value={"_id": "507f1f77bcf86cd799439011", "username": "testuser"}
    )
    db = MagicMock()
    db.__getitem__.return_value = collection
    return db, collection


def _set_fields(collection):
    """Return the $set document passed to update_one."""
    return collection.update_one.call_args[0][1]["$set"]


class TestUpdateUserPersistsFields:
    @pytest.mark.asyncio
    async def test_membership_fields_are_saved(self):
        db, collection = _mock_users_collection()
        with patch("services.user_service.get_db", return_value=db):
            await user_service.update_user(
                "507f1f77bcf86cd799439011",
                {"membership_tier": "curator", "membership_bonus_last_granted": None},
            )
        saved = _set_fields(collection)
        assert saved["membership_tier"] == "curator"
        assert "membership_bonus_last_granted" in saved

    @pytest.mark.asyncio
    async def test_campus_and_onboarding_fields_are_saved(self):
        campus = {
            "university": "Minerva University",
            "campus": "San Francisco",
            "campus_lat": 37.787,
            "campus_lng": -122.4,
            "city": "San Francisco",
            "country": "United States",
            "location": "San Francisco, CA",
            "onboarding_complete": True,
        }
        db, collection = _mock_users_collection()
        with patch("services.user_service.get_db", return_value=db):
            await user_service.update_user("507f1f77bcf86cd799439011", campus)
        assert _set_fields(collection) == campus

    @pytest.mark.asyncio
    async def test_auth_fields_are_still_rejected(self):
        db, collection = _mock_users_collection()
        with patch("services.user_service.get_db", return_value=db):
            result = await user_service.update_user(
                "507f1f77bcf86cd799439011", {"password_hash": "x", "salt": "y"}
            )
        assert result is None
        collection.update_one.assert_not_called()


class TestProfileUpdateCannotChangeCredits:
    def test_credits_in_profile_patch_are_ignored(self, client, mock_user, mock_token):
        with patch("routes.user_routes.auth_service.verify_access_token", return_value=True), \
             patch("routes.user_routes.user_service.get_user_by_id", return_value=mock_user), \
             patch("routes.user_routes.user_service.update_user", return_value=mock_user) as mock_update, \
             patch("services.rating_service.get_user_rating_stats", new_callable=AsyncMock,
                   return_value={"average_rating": 0, "total_ratings": 0}):
            client.patch(
                f"/users/{mock_user['id']}",
                json={"credits": 9999, "bio": "hello"},
                headers={"Authorization": f"Bearer {mock_token}"},
            )
        sent = mock_update.call_args[0][1]
        assert "credits" not in sent
        assert sent["bio"] == "hello"

    def test_profile_patch_with_only_credits_is_rejected(self, client, mock_user, mock_token):
        with patch("routes.user_routes.auth_service.verify_access_token", return_value=True), \
             patch("routes.user_routes.user_service.get_user_by_id", return_value=mock_user), \
             patch("routes.user_routes.user_service.update_user") as mock_update:
            response = client.patch(
                f"/users/{mock_user['id']}",
                json={"credits": 9999},
                headers={"Authorization": f"Bearer {mock_token}"},
            )
        assert response.status_code == 400
        mock_update.assert_not_called()


class TestNoSelfServiceCreditGrant:
    def test_add_credits_endpoint_is_not_exposed(self, client, mock_token):
        with patch("services.credit_service.add_credits", new_callable=AsyncMock) as mock_add:
            response = client.post(
                "/credits/add?amount=100",
                headers={"Authorization": f"Bearer {mock_token}"},
            )
        assert response.status_code in (404, 405)
        mock_add.assert_not_called()


class TestTopupRequiresPayment:
    def test_topup_without_card_is_rejected(self, client, mock_token):
        with patch("services.credit_service.add_credits", new_callable=AsyncMock) as mock_add:
            response = client.post(
                "/credits/topup",
                json={"pack_id": "small"},
                headers={"Authorization": f"Bearer {mock_token}"},
            )
        assert response.status_code == 422
        mock_add.assert_not_called()

    def test_topup_with_invalid_card_is_rejected(self, client, mock_token):
        bad_card = {**VALID_CARD, "cardNumber": "4242424242424241"}
        with patch("services.credit_service.add_credits", new_callable=AsyncMock) as mock_add:
            response = client.post(
                "/credits/topup",
                json={"pack_id": "small", "cardData": bad_card},
                headers={"Authorization": f"Bearer {mock_token}"},
            )
        assert response.status_code == 400
        mock_add.assert_not_called()

    def test_topup_with_valid_card_adds_pack_credits(self, client, mock_token):
        with patch("services.credit_service.add_credits", new_callable=AsyncMock,
                   return_value=15.0) as mock_add:
            response = client.post(
                "/credits/topup",
                json={"pack_id": "small", "cardData": VALID_CARD},
                headers={"Authorization": f"Bearer {mock_token}"},
            )
        assert response.status_code == 200
        assert response.json()["credits_added"] == 5
        assert response.json()["transaction_id"].startswith("mock_txn_")
        assert mock_add.call_args.kwargs["amount"] == 5.0
