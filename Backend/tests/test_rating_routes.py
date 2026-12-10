"""Rating routes: the old pair-rating endpoints are retired."""
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from fastapi import Request
from fastapi.testclient import TestClient

from main import app
from services import auth_service, rating_service


@pytest.fixture
def client():
    """Create a test client."""
    return TestClient(app)


def test_giving_a_pair_rating_is_no_longer_accepted(client):
    """POST /ratings/{rated_user_id} is retired: nothing is written."""
    with patch.object(auth_service, "get_user_id_from_request", return_value="user1"), patch.object(
        rating_service, "create_review", new_callable=AsyncMock
    ) as create:
        response = client.post("/ratings/user2", json={"stars": 5})

    assert response.status_code in (404, 405)
    create.assert_not_called()


def test_reading_my_pair_rating_is_retired(client):
    response = client.get("/ratings/user2/my-rating")
    assert response.status_code in (404, 405)


@pytest.mark.asyncio
async def test_auth_service_get_user_id_from_request():
    """Test that auth_service.get_user_id_from_request is used correctly."""
    mock_request = MagicMock(spec=Request)
    mock_request.headers = {"authorization": "Bearer user123|signature"}

    with patch.object(auth_service, "verify_access_token", return_value=True):
        user_id = auth_service.get_user_id_from_request(mock_request)
        assert user_id == "user123"
