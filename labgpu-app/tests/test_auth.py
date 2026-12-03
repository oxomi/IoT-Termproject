"""로그인·세션·CSRF (PostgreSQL)."""


def test_login_failure_and_unauthenticated(client, make_user):
    make_user("frank", password="correct-horse")
    r = client.post("/api/v1/auth/login", json={"username": "frank", "password": "wrong"})
    assert r.status_code == 401 and r.json()["error"]["code"] == "INVALID_CREDENTIALS"
    r = client.post("/api/v1/auth/login", json={"username": "nobody", "password": "wrong"})
    assert r.status_code == 401
    assert client.get("/api/v1/auth/me").status_code == 401
    assert client.get("/api/v1/gpus").status_code == 401
    assert client.get("/", follow_redirects=False).headers["location"] == "/login"


def test_login_me_logout(client, make_user):
    make_user("grace", password="correct-horse", display_name="그레이스")
    r = client.post("/api/v1/auth/login", json={"username": "grace", "password": "correct-horse"})
    assert r.status_code == 200
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=lax" in cookie
    me = client.get("/api/v1/auth/me").json()
    assert me["display_name"] == "그레이스" and me["csrf_token"]
    assert client.get("/").status_code == 200
    assert client.post("/api/v1/auth/logout").status_code == 204
    assert client.get("/api/v1/auth/me").status_code == 401


def test_password_is_argon2(db, make_user):
    u = make_user(password="correct-horse")
    assert u.password_hash.startswith("$argon2")


def test_health(client):
    assert client.get("/healthz").json() == {"status": "ok"}
    assert client.get("/readyz").status_code == 200



def test_signup_logs_in_and_rejects_duplicates(client, make_user):
    make_user("taken")
    body = {"username": "newbie", "password": "password123"}
    r = client.post("/api/v1/auth/signup", json=body)
    assert r.status_code == 201
    assert client.get("/api/v1/auth/me").json()["display_name"] == "newbie"
    client.post("/api/v1/auth/logout")
    r = client.post("/api/v1/auth/signup", json={**body, "username": "taken"})
    assert r.status_code == 409 and r.json()["error"]["code"] == "USERNAME_TAKEN"
    assert client.post("/api/v1/auth/signup", json={"username": "x", "password": "password123"}).status_code == 422
    assert client.post("/api/v1/auth/signup", json={"username": "shortpw", "password": "1"}).status_code == 201
    assert client.post("/api/v1/auth/signup", json={"username": "emptypw", "password": ""}).status_code == 422
    assert client.post("/api/v1/auth/login", json=body).status_code == 200
