"""Comprehensive tests for rating routes."""
import pytest
from fastapi.testclient import TestClient
from unittest.mock import AsyncMock, patch

from main import app


@pytest.fixture
def client():
    return TestClient(app)


class TestRetiredPairRatings:
    """The old one-rating-per-pair endpoints are gone (reviews come from swaps)."""

    def test_post_rating_for_a_user_is_retired(self, client, mock_user, mock_user2, mock_token):
        response = client.post(
            f"/ratings/{mock_user2['id']}",
            json={"stars": 5},
            headers={"Authorization": f"Bearer {mock_token}"},
        )
        assert response.status_code in (404, 405)

    def test_get_my_rating_is_retired(self, client, mock_user2, mock_token):
        response = client.get(
            f"/ratings/{mock_user2['id']}/my-rating",
            headers={"Authorization": f"Bearer {mock_token}"},
        )
        assert response.status_code in (404, 405)


class TestGetRatingStats:
    """Tests for GET /ratings/{rated_user_id}/stats endpoint."""
    
    def test_get_rating_stats_success(self, client, mock_user2):
        """Test getting rating statistics."""
        stats = {
            "average_rating": 4.5,
            "total_ratings": 10,
            "rating_breakdown": {1: 0, 2: 1, 3: 2, 4: 3, 5: 4}
        }
        with patch("routes.rating_routes.rating_service.get_user_rating_stats", return_value=stats):
            response = client.get(f"/ratings/{mock_user2['id']}/stats")
            assert response.status_code == 200
            data = response.json()
            assert data["average_rating"] == 4.5
            assert data["total_ratings"] == 10
            assert "rating_breakdown" in data
    
    def test_get_rating_stats_no_ratings(self, client, mock_user2):
        """Test getting rating stats when user has no ratings."""
        stats = {
            "average_rating": 0.0,
            "total_ratings": 0,
            "rating_breakdown": {1: 0, 2: 0, 3: 0, 4: 0, 5: 0}
        }
        with patch("routes.rating_routes.rating_service.get_user_rating_stats", return_value=stats):
            response = client.get(f"/ratings/{mock_user2['id']}/stats")
            assert response.status_code == 200
            data = response.json()
            assert data["total_ratings"] == 0

