"""
Tests for restocking API endpoints (demand forecast restock fields and restock orders).
"""
import pytest

from mock_data import restock_orders


@pytest.fixture(autouse=True)
def clear_restock_orders():
    """Restock orders live in a module-level list shared by the whole test run,
    so empty it before and after each test to keep tests independent."""
    restock_orders.clear()
    yield
    restock_orders.clear()


def get_shortfalls(client):
    """Return {sku: forecast} for forecast items that actually need restocking."""
    forecasts = client.get("/api/demand").json()
    return {
        f["item_sku"]: f
        for f in forecasts
        if f["forecasted_demand"] - f["current_stock"] > 0
    }


class TestDemandRestockFields:
    """Test suite for the restocking fields added to demand forecasts."""

    def test_demand_includes_restock_fields(self, client):
        """Test that every forecast carries cost, stock, supplier and lead time."""
        response = client.get("/api/demand")
        assert response.status_code == 200

        for forecast in response.json():
            assert isinstance(forecast["unit_cost"], (int, float))
            assert forecast["unit_cost"] > 0
            assert isinstance(forecast["current_stock"], int)
            assert forecast["current_stock"] >= 0
            assert isinstance(forecast["supplier_name"], str)
            assert isinstance(forecast["lead_time_days"], int)
            assert forecast["lead_time_days"] > 0

    def test_some_forecast_items_need_restocking(self, client):
        """Test that the data set has at least a few items with a shortfall."""
        assert len(get_shortfalls(client)) >= 3


class TestRestockOrderEndpoints:
    """Test suite for the restock order endpoints."""

    def test_get_restock_orders_initially_empty(self, client):
        """Test that there are no restock orders before any are placed."""
        response = client.get("/api/restock-orders")
        assert response.status_code == 200
        assert response.json() == []

    def test_create_restock_order(self, client):
        """Test placing a valid order returns 201 with server-computed totals."""
        shortfalls = get_shortfalls(client)
        sku, forecast = next(iter(shortfalls.items()))
        quantity = 1

        response = client.post(
            "/api/restock-orders",
            json={"items": [{"item_sku": sku, "quantity": quantity}]},
        )
        assert response.status_code == 201

        order = response.json()
        assert order["status"] == "Submitted"
        assert order["order_number"].startswith("RST-")
        assert len(order["items"]) == 1
        assert order["items"][0]["item_sku"] == sku
        assert order["items"][0]["quantity"] == quantity
        assert abs(order["items"][0]["line_total"] - forecast["unit_cost"] * quantity) < 0.01
        assert abs(order["total_value"] - forecast["unit_cost"] * quantity) < 0.01
        assert order["lead_time_days"] == forecast["lead_time_days"]
        assert "T" in order["submitted_date"]
        assert "T" in order["expected_delivery"]

    def test_order_lead_time_is_longest_item_lead_time(self, client):
        """Test that the order-level lead time is the maximum of its items."""
        shortfalls = list(get_shortfalls(client).values())
        # Pick the items with the shortest and longest lead times so the max is unambiguous
        shortfalls.sort(key=lambda f: f["lead_time_days"])
        fastest, slowest = shortfalls[0], shortfalls[-1]
        assert fastest["lead_time_days"] < slowest["lead_time_days"]

        response = client.post(
            "/api/restock-orders",
            json={"items": [
                {"item_sku": fastest["item_sku"], "quantity": 1},
                {"item_sku": slowest["item_sku"], "quantity": 1},
            ]},
        )
        assert response.status_code == 201
        assert response.json()["lead_time_days"] == slowest["lead_time_days"]

    def test_order_total_matches_line_items(self, client):
        """Test that the order total equals the sum of its line totals."""
        skus = list(get_shortfalls(client))[:3]
        response = client.post(
            "/api/restock-orders",
            json={"items": [{"item_sku": sku, "quantity": 2} for sku in skus]},
        )
        assert response.status_code == 201

        order = response.json()
        assert abs(order["total_value"] - sum(i["line_total"] for i in order["items"])) < 0.01

    def test_created_order_appears_in_list_newest_first(self, client):
        """Test that placed orders are listed, newest first."""
        sku = next(iter(get_shortfalls(client)))
        first = client.post("/api/restock-orders", json={"items": [{"item_sku": sku, "quantity": 1}]}).json()
        second = client.post("/api/restock-orders", json={"items": [{"item_sku": sku, "quantity": 1}]}).json()

        listed = client.get("/api/restock-orders").json()
        assert [o["id"] for o in listed] == [second["id"], first["id"]]
        assert first["order_number"] != second["order_number"]

    def test_client_supplied_price_is_ignored(self, client):
        """Test that extra fields such as unit_cost in the request cannot change pricing."""
        shortfalls = get_shortfalls(client)
        sku, forecast = next(iter(shortfalls.items()))

        response = client.post(
            "/api/restock-orders",
            json={"items": [{"item_sku": sku, "quantity": 1, "unit_cost": 0.01}]},
        )
        assert response.status_code == 201
        assert response.json()["items"][0]["unit_cost"] == forecast["unit_cost"]

    def test_create_order_empty_items(self, client):
        """Test that an order with no items is rejected."""
        response = client.post("/api/restock-orders", json={"items": []})
        assert response.status_code == 422

    def test_create_order_unknown_sku(self, client):
        """Test that an unknown SKU is rejected."""
        response = client.post(
            "/api/restock-orders",
            json={"items": [{"item_sku": "NOPE-999", "quantity": 1}]},
        )
        assert response.status_code == 400
        assert "unknown" in response.json()["detail"].lower()

    @pytest.mark.parametrize("quantity", [0, -5])
    def test_create_order_non_positive_quantity(self, client, quantity):
        """Test that zero or negative quantities are rejected."""
        sku = next(iter(get_shortfalls(client)))
        response = client.post(
            "/api/restock-orders",
            json={"items": [{"item_sku": sku, "quantity": quantity}]},
        )
        assert response.status_code == 422

    def test_create_order_quantity_above_shortfall(self, client):
        """Test that ordering more than the forecast shortfall is rejected."""
        sku, forecast = next(iter(get_shortfalls(client).items()))
        shortfall = forecast["forecasted_demand"] - forecast["current_stock"]

        response = client.post(
            "/api/restock-orders",
            json={"items": [{"item_sku": sku, "quantity": shortfall + 1}]},
        )
        assert response.status_code == 400
        assert "shortfall" in response.json()["detail"].lower()

        # Exactly the shortfall is allowed
        response = client.post(
            "/api/restock-orders",
            json={"items": [{"item_sku": sku, "quantity": shortfall}]},
        )
        assert response.status_code == 201

    def test_create_order_duplicate_sku(self, client):
        """Test that the same SKU twice in one order is rejected."""
        sku = next(iter(get_shortfalls(client)))
        response = client.post(
            "/api/restock-orders",
            json={"items": [
                {"item_sku": sku, "quantity": 1},
                {"item_sku": sku, "quantity": 1},
            ]},
        )
        assert response.status_code == 400
        assert "duplicate" in response.json()["detail"].lower()

    def test_rejected_order_is_not_stored(self, client):
        """Test that a failed request leaves no order behind."""
        client.post("/api/restock-orders", json={"items": [{"item_sku": "NOPE-999", "quantity": 1}]})
        assert client.get("/api/restock-orders").json() == []
