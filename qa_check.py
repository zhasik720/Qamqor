import os
import sys
import tempfile
from pathlib import Path

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parent))


def verify(database):
    os.environ["SHOP_DATABASE_URL"] = f"sqlite:///{database.as_posix()}"
    from app.database import SessionLocal, engine
    from app.models import User
    from app.main import app
    from app.security import hash_password

    checks = []

    def expect(response, expected, label):
        assert response.status_code == expected, (label, response.status_code, response.text[:1000])
        checks.append({"name": label, "status": expected})
        return response

    with TestClient(app) as api:
        with SessionLocal() as db:
            db.add(User(username="verifyadmin", password_hash=hash_password("Local-Verify-1"), role="admin"))
            db.commit()

        def register(name):
            creds = {"username": name, "password": "Local-Verify-1"}
            expect(api.post("/api/auth/register", json=creds), 201, "Сатып алушы тіркелді")
            return authorize(creds)

        def authorize(creds):
            token = expect(api.post("/api/auth/token", data=creds), 200, "OAuth2 JWT берілді")
            return {"Authorization": "Bearer " + token.json()["access_token"]}

        buyer = register("buyer_a")
        other = register("buyer_b")
        admin = authorize({"username": "verifyadmin", "password": "Local-Verify-1"})
        expect(api.post("/api/auth/token", data={"username":"absent","password":"wrongpass"}), 401, "Қате логин")
        expect(api.get("/docs"), 200, "Swagger UI")
        expect(api.get("/redoc"), 200, "ReDoc")
        paths = expect(api.get("/openapi.json"), 200, "OpenAPI").json()["paths"]
        assert len(paths) == 13
        catalog = expect(api.get("/api/products", params={"size": 4}), 200, "Каталог және пагинация").json()
        assert catalog["total"] == 12 and len(catalog["items"]) == 4
        page2 = expect(api.get("/api/products?size=4&page=2"), 200, "Каталогтың екінші беті").json()
        assert catalog["items"][-1]["id"] < page2["items"][0]["id"]
        search = expect(api.get("/api/products", params={
            "q": "МЫСЫҚ", "category_id": 1, "min_price": 100, "max_price": 1000,
        }), 200, "Атау, санат және баға сүзгілері").json()
        assert search["total"] == 1 and search["items"][0]["price"] == 590
        expect(api.get("/api/products?min_price=2&max_price=1"), 422, "Баға аралығы")
        expect(api.get("/api/products/9999"), 404, "Белгісіз тауар")
        expect(api.get("/api/cart"), 401, "Токенсіз себет")
        expect(api.get("/api/cart", headers={"Authorization": "Bearer bad"}), 401, "Жарамсыз JWT")
        expect(api.post("/api/admin/categories", headers=buyer, json={"name":"Сынақ"}), 403, "Сатып алушыға әкімші құқығы берілмеді")
        expect(api.post("/api/auth/register", json={"username":"buyer_a","password":"Local-Verify-1"}), 409, "Қайталанған логин")
        invalid = expect(api.post("/api/cart/items", headers=buyer, json={"product_id":1, "quantity":0}), 422, "quantity = 0").json()
        assert invalid["detail"][0]["loc"] == ["body","quantity"]
        expect(api.post("/api/cart/items", headers=buyer, json={"product_id":1, "quantity":99}), 409, "Қойма қоры асып кетті")
        expect(api.post("/api/cart/items", headers=buyer, json={"product_id":1, "quantity":1}), 200, "Себетке қосу")
        changed = expect(api.patch("/api/cart/items/1", headers=buyer, json={"quantity":2}), 200, "Себет санын өзгерту").json()
        assert changed["total"] == 10980
        expect(api.post("/api/cart/items", headers=buyer, json={"product_id":2, "quantity":1}), 200, "Екінші тауарды қосу")
        expect(api.delete("/api/cart/items/2", headers=buyer), 204, "Себеттен алып тастау")
        assert expect(api.get("/api/cart", headers=other), 200, "Басқа пайдаланушының бөлек себеті").json()["items"] == []
        order = expect(api.post("/api/orders", headers=buyer, json={"address":"Көкшетау, Абай көшесі 10"}), 201, "Тапсырыс рәсімделді").json()
        assert order["total"] == 10980 and order["items"][0]["quantity"] == 2
        assert expect(api.get("/api/products/1"), 200, "Қор екі данаға азайды").json()["stock"] == 22
        assert expect(api.get("/api/cart", headers=buyer), 200, "Рәсімдеуден соң себет бос").json()["items"] == []
        assert expect(api.get("/api/orders", headers=other), 200, "Басқа пайдаланушының бөлек тарихы").json() == []
        expect(api.post("/api/orders", headers=buyer, json={"address":"Көкшетау, Абай көшесі 10"}), 409, "Қайта рәсімдеу")
        expect(api.get("/api/orders", headers=buyer), 200, "Тапсырыстар тарихы")
        c = expect(api.post("/api/admin/categories", headers=admin, json={"name":"Сынақ"}), 201, "Санат қосылды").json()
        cp = f"/api/admin/categories/{c['id']}"
        expect(api.put(cp, headers=admin, json={"name":"Сынақ санаты"}), 200, "Санат өңделді")
        payload = {"name":"Сынақ тауар", "description":"Тексеруге арналған тауар", "category_id":c["id"], "price":500, "stock":5}
        p = expect(api.post("/api/admin/products", headers=admin, json=payload), 201, "Тауар қосылды").json()
        pp = f"/api/admin/products/{p['id']}"
        expect(api.put(pp, headers=admin, json=dict(payload, price=550)), 200, "Тауар өңделді")
        expect(api.delete(cp, headers=admin), 409, "Белсенді тауары бар санат")
        expect(api.delete(pp, headers=admin), 204, "Тауар каталогтан алынды")
        expect(api.delete(cp, headers=admin), 204, "Бос санат каталогтан алынды")
        expect(api.delete("/api/admin/products/1", headers=admin), 204, "Бұрын тапсырысқа кірген тауарды каталогтан алу")
        result = expect(api.get("/api/orders", headers=buyer), 200, "Тарихтағы баға мен атау сақталды").json()
        assert result[0]["items"][0]["unit_price"] == 5490
        assert result[0]["items"][0]["product_name"] == order["items"][0]["product_name"]

        expect(api.get("/account/register"), 200, "Тіркелу беті")
        csrf = api.cookies["qamqor_form"]
        expect(api.post("/account/register", data={"username":"webuser","password":"Local-Verify-1"}, follow_redirects=False), 403, "CSRF қорғанысы")
        expect(api.post("/account/register", data={
            "csrf":csrf,"username":"webuser","password":"Local-Verify-1",
        }, follow_redirects=False), 303, "Веб тіркелу")
        expect(api.get("/admin"), 403, "Сатып алушыға әкімші беті жабық")
        expect(api.get("/cart"), 200, "Себет беті")
        expect(api.post("/cart/2/add", data={"csrf":csrf,"quantity":"1"}, follow_redirects=False), 303, "Себетке веб-беттен қосу")
        assert "7 490" in expect(api.get("/cart"), 200, "Себеттегі тауардың бетте көрінуі").text
        expect(api.post("/orders", data={"csrf":csrf,"address":"Көкшетау, Абай көшесі 11"}, follow_redirects=False), 303, "Веб тапсырыс")
        assert "Тапсырыс №" in expect(api.get("/orders"), 200, "Веб тарих").text
        expect(api.post("/account/logout", data={"csrf":csrf}, follow_redirects=False), 303, "Жүйеден шығу")
        expect(api.post("/account/login", data={"csrf":csrf,"username":"verifyadmin","password":"Local-Verify-1"}, follow_redirects=False), 303, "Әкімші веб жүйеге кірді")
        expect(api.get("/admin"), 200, "Әкімші панелі")
        expect(api.get("/?page=2"), 200, "Каталогтың веб беті")
        print(f"{len(checks)} passed")
    engine.dispose()


with tempfile.TemporaryDirectory() as temp:
    verify(Path(temp) / "checks.db")
