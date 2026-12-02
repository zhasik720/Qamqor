import argparse
from getpass import getpass

from pydantic import ValidationError
from sqlalchemy import select, text

from . import schemas as s
from .database import SessionLocal, initialize_database
from .models import Category, Product, User
from .security import hash_password

ASSORTMENT = {
    "Жем": [
        ("Мысыққа арналған құрғақ жем", "Ересек мысыққа арналған тауық етті құрғақ жем, 1,5 кг.", 5490, 24),
        ("Итке арналған құрғақ жем", "Ересек итке арналған қой етті құрғақ жем, 2 кг.", 7490, 18),
        ("Мысыққа арналған ылғалды жем", "Тұздықтағы балық кесектері, бір қаптама 85 г.", 590, 60),
    ],
    "Ойыншықтар": [
        ("Тістеуге арналған резеңке доп", "Үрмелі емес, бедерлі резеңке доп. Диаметрі 7 см.", 2290, 16),
        ("Мысыққа арналған қауырсынды қармақ", "Иілгіш сабы мен қауырсынды ұшы бар ойыншық.", 1690, 20),
        ("Итке арналған арқан", "Екі түйіні бар мақта арқан. Ұзындығы 25 см.", 1890, 25),
    ],
    "Күтім құралдары": [
        ("Жүн тарайтын щетка", "Жұмсақ ұшты щетка. Қысқа және орташа жүнге арналған.", 3190, 15),
        ("Итке арналған сусабын", "Иттің жүнін жууға арналған бейтарап иісті сусабын, 250 мл.", 2790, 14),
        ("Мысық дәретханасына арналған толтырғыш", "Түйіршіктенетін иіссіз толтырғыш, қаптама 5 л.", 3690, 20),
    ],
    "Аксессуарлар": [
        ("Тот баспайтын болат ыдыс", "Суға және жемге арналған, табаны сырғымайтын 450 мл ыдыс.", 2990, 22),
        ("Реттелетін қарғыбау", "Нейлон қарғыбау, металл карабині бар, ұзындығы 1,5 м.", 4490, 12),
        ("Үй жануарына арналған төсеніш", "Алмалы жабыны бар жұмсақ төсеніш, өлшемі 50 × 40 см.", 7990, 8),
    ],
}


def seed_catalog():
    with SessionLocal() as db:
        db.execute(text("BEGIN IMMEDIATE"))
        if db.scalar(select(Category.id).limit(1)) is not None:
            return
        for name, products in ASSORTMENT.items():
            category = Category(name=name)
            db.add(category)
            for title, description, price, stock in products:
                db.add(Product(category=category, name=title, description=description, price=price, stock=stock))
        db.commit()


def add_admin(data: s.Register):
    initialize_database()
    username = data.username.lower()
    with SessionLocal() as db:
        db.execute(text("BEGIN IMMEDIATE"))
        if db.scalar(select(User.id).where(User.username == username)) is not None:
            raise ValueError("Мұндай логин тіркелген")
        db.add(User(username=username, password_hash=hash_password(data.password), role="admin"))
        db.commit()


def create_admin():
    parser = argparse.ArgumentParser(description="Qamqor дүкеніне жаңа әкімші қосу")
    parser.add_argument("username")
    args = parser.parse_args()
    try:
        data = s.Register(username=args.username, password=getpass("Құпиясөз: "))
        add_admin(data)
    except ValidationError as error:
        parser.error(error.errors(include_input=False)[0]["msg"])
    except ValueError as error:
        parser.error(str(error))
    print("Әкімші тіркелді.")


if __name__ == "__main__":
    create_admin()
