import os
import sys
import tempfile
from datetime import date, datetime, timezone
from io import BytesIO
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from fastapi.testclient import TestClient
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))


def verify(database):
    os.environ["SHOP_DATABASE_URL"] = f"sqlite:///{database.as_posix()}"
    from app.database import engine
    from app.delivery import estimate_delivery_date
    from app.main import app
    from app.schemas import Register
    from app.seed import add_admin

    assert estimate_delivery_date(datetime(2026, 12, 2, 18, 59, tzinfo=timezone.utc)) == date(2026, 12, 5)
    assert estimate_delivery_date(datetime(2026, 12, 2, 19, 0)) == date(2026, 12, 6)

    checks = []

    def expect(response, expected, label):
        assert response.status_code == expected, (label, response.status_code, response.text[:1000])
        checks.append({"name": label, "status": expected})
        return response

    with TestClient(app) as api:
        add_admin(Register(username="verifyadmin", password="Local-Verify-1"))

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
        assert order["delivery_date"] == estimate_delivery_date(datetime.fromisoformat(order["created_at"])).isoformat()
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

        guest_admin = expect(api.get("/admin/orders", follow_redirects=False), 303, "Әкімшіге кіру қажет")
        assert guest_admin.headers["location"] == "/account/admin"
        expect(api.get("/account/register"), 200, "Тіркелу беті")
        csrf = api.cookies["qamqor_form"]
        expect(api.post("/account/register", data={"username":"webuser","password":"Local-Verify-1"}, follow_redirects=False), 403, "CSRF қорғанысы")
        expect(api.post("/account/register", data={
            "csrf":csrf,"username":"webuser","password":"Local-Verify-1",
        }, follow_redirects=False), 303, "Веб тіркелу")
        expect(api.get("/admin"), 403, "Сатып алушыға әкімші беті жабық")
        expect(api.get("/admin/orders"), 403, "Сатып алушыға жалпы тапсырыс тізімі жабық")
        expect(api.post("/admin/products/0/save", data={"csrf": csrf}), 403, "Сатып алушы тауарды өзгерте алмайды")
        expect(api.post("/account/admin", data={
            "csrf":csrf, "username":"webuser", "password":"Local-Verify-1",
        }), 403, "Сатып алушы әкімші болып кіре алмайды")
        expect(api.get("/cart"), 200, "Себет беті")
        expect(api.post("/cart/2/add", data={"csrf":csrf,"quantity":"1"}, follow_redirects=False), 303, "Себетке веб-беттен қосу")
        cart_page = expect(api.get("/cart"), 200, "Себеттегі тауар және жеткізу күні").text
        assert "7 490" in cart_page and estimate_delivery_date().strftime("%d.%m.%Y") in cart_page
        expect(api.post("/orders", data={"csrf":csrf,"address":"Көкшетау, Абай көшесі 11"}, follow_redirects=False), 303, "Веб тапсырыс")
        history = expect(api.get("/orders"), 200, "Веб тарих").text
        assert "Тапсырыс №" in history and estimate_delivery_date().strftime("%d.%m.%Y") in history
        assert "Көкшетау, Абай көшесі 10" not in history
        expect(api.post("/account/logout", data={"csrf":csrf}, follow_redirects=False), 303, "Жүйеден шығу")
        expect(api.get("/account/admin"), 200, "Әкімшіге арналған кіру беті")
        admin_login = expect(api.post("/account/admin", data={
            "csrf":csrf, "username":"verifyadmin", "password":"Local-Verify-1",
        }, follow_redirects=False), 303, "Әкімші веб жүйеге кірді")
        assert admin_login.headers["location"] == "/admin/orders"
        overview = expect(api.get("/admin/orders"), 200, "Әкімшіге сатып алушылардың тапсырыстары көрінеді")
        assert overview.headers["Cache-Control"] == "no-store"
        admin_orders = overview.text
        assert "buyer_a" in admin_orders and "Көкшетау, Абай көшесі 10" in admin_orders
        assert "webuser" in admin_orders and "Көкшетау, Абай көшесі 11" in admin_orders
        assert date.fromisoformat(order["delivery_date"]).strftime("%d.%m.%Y") in admin_orders
        assert admin_orders.index("Тапсырыс №2") < admin_orders.index("Тапсырыс №1")
        expect(api.get("/admin"), 200, "Әкімші каталогы")

        with Image.new("RGB", (40, 24), "blue") as sample, BytesIO() as buffer:
            sample.save(buffer, "PNG")
            original_photo = ("photo.png", buffer.getvalue(), "image/png")
        with Image.new("RGB", (24, 40), "green") as sample, BytesIO() as buffer:
            sample.save(buffer, "JPEG")
            replacement_photo = ("photo.jpg", buffer.getvalue(), "image/jpeg")

        product_form = {
            "csrf": csrf, "category_id": "1", "name": "Жаңа сынақ тауары",
            "description": "Тауардың бастапқы сипаттамасы", "price": "4550", "stock": "7",
        }
        created = expect(api.post(
            "/admin/products/0/save", data=product_form, files={"photo": original_photo}, follow_redirects=False,
        ), 303, "Әкімші жаңа тауарды фотосымен қосты")
        product_id = int(parse_qs(urlsplit(created.headers["location"]).query)["edit_product"][0])
        detail_path = f"/products/{product_id}"
        photo_path = detail_path + "/photo"
        admin_path = f"/admin/products/{product_id}"

        with TestClient(app) as customer:
            card = expect(customer.get("/", params={"q": product_form["name"]}), 200, "Клиенттің каталогы").text
            assert "Қоймада 7 дана" in card and photo_path in card and "4 550 ₸" in card
            photo = expect(customer.get(photo_path), 200, "Тауардың фотосы көрсетілді")
            assert photo.headers["content-type"] == "image/webp"
            with Image.open(BytesIO(photo.content)) as image:
                assert image.size == (40, 24)

        edited = dict(product_form, description="Жаңартылған сипаттама", price="4890", stock="0", expected_stock="7")
        expect(api.post(
            admin_path + "/save", data=edited, files={"photo": replacement_photo}, follow_redirects=False,
        ), 303, "Фотосы, бағасы, сипаттамасы және қоймадағы саны өзгерді")
        photo = expect(api.get(photo_path), 200, "Жаңартылған фото алынды")
        with Image.open(BytesIO(photo.content)) as image:
            assert image.size == (24, 40)
        expect(api.post(
            admin_path + "/save", data=dict(edited, stock="7"), follow_redirects=False,
        ), 409, "Ескі пішін қоймадағы жаңа санды өзгертпеді")
        expect(api.post(
            admin_path + "/save", data=dict(edited, price="5200", expected_stock="0"),
            files={"photo": ("corrupt.png", b"invalid image", "image/png")}, follow_redirects=False,
        ), 422, "Жарамсыз фото тауар деректерін өзгертпеді")
        product_page = expect(api.get(detail_path), 200, "Тауар бетінде нөл дана көрінеді").text
        assert "Қоймада 0 дана" in product_page and "Себетке қосу" not in product_page
        assert "4 890 ₸" in product_page and "Жаңартылған сипаттама" in product_page
        admin_catalog = expect(api.get("/admin"), 200, "Әкімші қоймадағы нақты санды көреді").text
        assert product_form["name"] in admin_catalog and "Қоймада 0 дана" in admin_catalog

        expect(api.post(
            admin_path + "/save", data=dict(edited, expected_stock="0", remove_photo="1"), follow_redirects=False,
        ), 303, "Әкімші тауар фотосын алып тастады")
        expect(api.get(photo_path), 404, "Алып тасталған фото жабық")
        expect(api.post(
            admin_path + "/remove", data={"csrf": csrf}, follow_redirects=False,
        ), 303, "Әкімші тауарды каталогтан алды")
        expect(api.get(detail_path), 404, "Алып тасталған тауар жабық")
        expect(api.get("/?page=2"), 200, "Каталогтың веб беті")
        print(f"{len(checks)} passed")
    engine.dispose()


with tempfile.TemporaryDirectory() as temp:
    verify(Path(temp) / "checks.db")
