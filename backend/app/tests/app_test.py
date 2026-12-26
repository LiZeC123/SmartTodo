from app import create_app


def test_create_app():
    app = create_app()
    with app.test_client() as client:
        assert client.get("/api/exercise/state").status_code == 401
