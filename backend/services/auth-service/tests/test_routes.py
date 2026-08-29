import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
class TestHealthEndpoint:
    async def test_health_check(self, client: AsyncClient):
        response = await client.get("/health")
        assert response.status_code == 200
        data = response.json()
        assert "status" in data


@pytest.mark.asyncio
class TestRegisterEndpoint:
    async def test_register_success(self, client: AsyncClient):
        response = await client.post(
            "/api/v1/auth/register",
            json={
                "email": "test@example.com",
                "username": "testuser",
                "first_name": "Test",
                "last_name": "User",
                "password": "Password123!",
            },
        )
        assert response.status_code == 201
        data = response.json()
        assert "access_token" in data
        assert "refresh_token" in data
        assert data["token_type"] == "bearer"

    async def test_register_duplicate_email(self, client: AsyncClient):
        await client.post(
            "/api/v1/auth/register",
            json={
                "email": "test@example.com",
                "username": "user1",
                "first_name": "Test",
                "last_name": "User",
                "password": "Password123!",
            },
        )
        response = await client.post(
            "/api/v1/auth/register",
            json={
                "email": "test@example.com",
                "username": "user2",
                "first_name": "Test",
                "last_name": "User",
                "password": "Password123!",
            },
        )
        assert response.status_code == 409

    async def test_register_duplicate_username(self, client: AsyncClient):
        await client.post(
            "/api/v1/auth/register",
            json={
                "email": "user1@example.com",
                "username": "testuser",
                "first_name": "Test",
                "last_name": "User",
                "password": "Password123!",
            },
        )
        response = await client.post(
            "/api/v1/auth/register",
            json={
                "email": "user2@example.com",
                "username": "testuser",
                "first_name": "Test",
                "last_name": "User",
                "password": "Password123!",
            },
        )
        assert response.status_code == 409

    async def test_register_missing_email(self, client: AsyncClient):
        response = await client.post(
            "/api/v1/auth/register",
            json={
                "username": "testuser",
                "first_name": "Test",
                "last_name": "User",
                "password": "Password123!",
            },
        )
        assert response.status_code == 422

    async def test_register_missing_username(self, client: AsyncClient):
        response = await client.post(
            "/api/v1/auth/register",
            json={
                "email": "test@example.com",
                "first_name": "Test",
                "last_name": "User",
                "password": "Password123!",
            },
        )
        assert response.status_code == 422

    async def test_register_missing_password(self, client: AsyncClient):
        response = await client.post(
            "/api/v1/auth/register",
            json={
                "email": "test@example.com",
                "username": "testuser",
                "first_name": "Test",
                "last_name": "User",
            },
        )
        assert response.status_code == 422

    async def test_register_short_password(self, client: AsyncClient):
        response = await client.post(
            "/api/v1/auth/register",
            json={
                "email": "test@example.com",
                "username": "testuser",
                "first_name": "Test",
                "last_name": "User",
                "password": "short",
            },
        )
        assert response.status_code == 422

    async def test_register_empty_body(self, client: AsyncClient):
        response = await client.post("/api/v1/auth/register", json={})
        assert response.status_code == 422

    async def test_register_invalid_email(self, client: AsyncClient):
        response = await client.post(
            "/api/v1/auth/register",
            json={
                "email": "not-an-email",
                "username": "testuser",
                "first_name": "Test",
                "last_name": "User",
                "password": "Password123!",
            },
        )
        assert response.status_code == 422

    async def test_register_password_missing_uppercase(self, client: AsyncClient):
        response = await client.post(
            "/api/v1/auth/register",
            json={
                "email": "test@example.com",
                "username": "testuser",
                "first_name": "Test",
                "last_name": "User",
                "password": "password123!",
            },
        )
        assert response.status_code == 422

    async def test_register_password_missing_lowercase(self, client: AsyncClient):
        response = await client.post(
            "/api/v1/auth/register",
            json={
                "email": "test@example.com",
                "username": "testuser",
                "first_name": "Test",
                "last_name": "User",
                "password": "PASSWORD123!",
            },
        )
        assert response.status_code == 422

    async def test_register_password_missing_digit(self, client: AsyncClient):
        response = await client.post(
            "/api/v1/auth/register",
            json={
                "email": "test@example.com",
                "username": "testuser",
                "first_name": "Test",
                "last_name": "User",
                "password": "Password!",
            },
        )
        assert response.status_code == 422

    async def test_register_password_missing_special_char(self, client: AsyncClient):
        response = await client.post(
            "/api/v1/auth/register",
            json={
                "email": "test@example.com",
                "username": "testuser",
                "first_name": "Test",
                "last_name": "User",
                "password": "Password123",
            },
        )
        assert response.status_code == 422

    async def test_register_username_with_space(self, client: AsyncClient):
        response = await client.post(
            "/api/v1/auth/register",
            json={
                "email": "test@example.com",
                "username": "user name",
                "first_name": "Test",
                "last_name": "User",
                "password": "Password123!",
            },
        )
        assert response.status_code == 422

    async def test_register_username_starts_with_digit(self, client: AsyncClient):
        response = await client.post(
            "/api/v1/auth/register",
            json={
                "email": "test@example.com",
                "username": "1user",
                "first_name": "Test",
                "last_name": "User",
                "password": "Password123!",
            },
        )
        assert response.status_code == 422

    async def test_register_username_with_special_chars(self, client: AsyncClient):
        response = await client.post(
            "/api/v1/auth/register",
            json={
                "email": "test@example.com",
                "username": "user@name",
                "first_name": "Test",
                "last_name": "User",
                "password": "Password123!",
            },
        )
        assert response.status_code == 422

    async def test_register_valid_username_with_underscore(self, client: AsyncClient):
        response = await client.post(
            "/api/v1/auth/register",
            json={
                "email": "test@example.com",
                "username": "user_name",
                "first_name": "Test",
                "last_name": "User",
                "password": "Password123!",
            },
        )
        assert response.status_code == 201


@pytest.mark.asyncio
class TestLoginEndpoint:
    async def _register_user(self, client: AsyncClient):
        await client.post(
            "/api/v1/auth/register",
            json={
                "email": "login@example.com",
                "username": "loginuser",
                "first_name": "Login",
                "last_name": "User",
                "password": "Password123!",
            },
        )

    async def test_login_success(self, client: AsyncClient):
        await self._register_user(client)
        response = await client.post(
            "/api/v1/auth/login",
            json={"username": "loginuser", "password": "Password123!"},
        )
        assert response.status_code == 200
        data = response.json()
        assert "access_token" in data
        assert "refresh_token" in data

    async def test_login_wrong_password(self, client: AsyncClient):
        await self._register_user(client)
        response = await client.post(
            "/api/v1/auth/login",
            json={"username": "loginuser", "password": "WrongPassword1!"},
        )
        assert response.status_code == 401

    async def test_login_wrong_username(self, client: AsyncClient):
        await self._register_user(client)
        response = await client.post(
            "/api/v1/auth/login",
            json={"username": "nonexistent", "password": "Password123!"},
        )
        assert response.status_code == 401

    async def test_login_empty_username(self, client: AsyncClient):
        response = await client.post(
            "/api/v1/auth/login",
            json={"username": "", "password": "Password123!"},
        )
        assert response.status_code == 422

    async def test_login_empty_password(self, client: AsyncClient):
        await self._register_user(client)
        response = await client.post(
            "/api/v1/auth/login",
            json={"username": "loginuser", "password": ""},
        )
        assert response.status_code == 401

    async def test_login_missing_fields(self, client: AsyncClient):
        response = await client.post("/api/v1/auth/login", json={})
        assert response.status_code == 422


@pytest.mark.asyncio
class TestLogoutEndpoint:
    async def _register_and_login(self, client: AsyncClient):
        await client.post(
            "/api/v1/auth/register",
            json={
                "email": "logout@example.com",
                "username": "logoutuser",
                "first_name": "Logout",
                "last_name": "User",
                "password": "Password123!",
            },
        )
        response = await client.post(
            "/api/v1/auth/login",
            json={"username": "logoutuser", "password": "Password123!"},
        )
        return response.json()

    async def test_logout_success(self, client: AsyncClient):
        tokens = await self._register_and_login(client)
        response = await client.post(
            "/api/v1/auth/logout",
            json={"refresh_token": tokens["refresh_token"]},
        )
        assert response.status_code == 204

    async def test_logout_invalid_token(self, client: AsyncClient):
        response = await client.post(
            "/api/v1/auth/logout",
            json={"refresh_token": "invalid-token-12345"},
        )
        assert response.status_code == 401

    async def test_logout_already_revoked(self, client: AsyncClient):
        tokens = await self._register_and_login(client)
        await client.post(
            "/api/v1/auth/logout",
            json={"refresh_token": tokens["refresh_token"]},
        )
        response = await client.post(
            "/api/v1/auth/logout",
            json={"refresh_token": tokens["refresh_token"]},
        )
        assert response.status_code == 401

    async def test_logout_empty_token(self, client: AsyncClient):
        response = await client.post(
            "/api/v1/auth/logout",
            json={"refresh_token": ""},
        )
        assert response.status_code == 401

    async def test_logout_missing_body(self, client: AsyncClient):
        response = await client.post("/api/v1/auth/logout", json={})
        assert response.status_code == 422
