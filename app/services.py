from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy import func, select

from .delivery import estimate_delivery_date
from .models import CartItem, Category, Order, OrderItem, Product, ProductPhoto, User
from .security import hash_password


def categories(db):
    return list(db.scalars(select(Category).where(Category.active).order_by(Category.id)))


def product(db, product_id):
    result = db.scalar(select(Product).where(Product.id == product_id, Product.active))
    if result is None:
        raise HTTPException(404, "Тауар табылмады")
    return result


def catalog(db, query):
    stmt = select(Product).where(Product.active)
    if query.q:
        # SQLite lower() only folds ASCII without an extension.
        stmt = stmt.where(func.instr(func.unicode_fold(Product.name), query.q.casefold()) > 0)
    if query.category_id is not None:
        stmt = stmt.where(Product.category_id == query.category_id)
    if query.min_price is not None:
        stmt = stmt.where(Product.price >= query.min_price)
    if query.max_price is not None:
        stmt = stmt.where(Product.price <= query.max_price)

    return {
        "items": list(db.scalars(stmt.order_by(Product.id).offset((query.page - 1) * query.size).limit(query.size))),
        "total": db.scalar(select(func.count()).select_from(stmt.subquery())),
        "page": query.page,
        "size": query.size,
    }


def register(db, data):
    username = data.username.lower()
    if db.scalar(select(User.id).where(User.username == username)) is not None:
        raise HTTPException(409, "Бұл логин тіркелген")
    user = User(username=username, password_hash=hash_password(data.password))
    db.add(user)
    db.commit()
    return user


def save_category(db, data, category_id=None):
    row = get_category(db, category_id) if category_id is not None else None
    existing = db.scalar(select(Category).where(Category.name == data.name))
    if existing and (not row or existing.id != row.id):
        if existing.active or row:
            raise HTTPException(409, "Мұндай санат бар")
        row = existing
    if row is None:
        row = Category()
        db.add(row)
    row.name = data.name
    row.active = True
    db.commit()
    return row


def get_category(db, category_id):
    row = db.scalar(select(Category).where(Category.id == category_id, Category.active))
    if not row:
        raise HTTPException(404, "Санат табылмады")
    return row


def delete_category(db, category_id):
    row = get_category(db, category_id)
    if db.scalar(select(Product.id).where(Product.category_id == category_id, Product.active).limit(1)):
        raise HTTPException(409, "Санатта белсенді тауар бар")
    row.active = False
    db.commit()


def save_product(db, data, product_id=None, *, photo=None, remove_photo=False, expected_stock=None):
    category = get_category(db, data.category_id)
    row = product(db, product_id) if product_id is not None else Product()
    if product_id is not None and expected_stock is not None and expected_stock != str(row.stock):
        raise HTTPException(409, "Қоймадағы сан өзгерді. Ағымдағы санды тексеріп, қайта сақтаңыз.")
    for name, value in data.model_dump().items():
        setattr(row, name, value)
    row.category = category
    if photo is not None:
        if row.photo is None:
            row.photo = ProductPhoto()
        row.photo.data = photo
    elif remove_photo:
        row.photo = None
    db.add(row)
    db.commit()
    return row


def delete_product(db, product_id):
    row = product(db, product_id)
    row.active = False
    db.commit()


def cart(db, user_id):
    return list(db.scalars(select(CartItem).where(CartItem.user_id == user_id).order_by(CartItem.id)))


def cart_data(db, user_id):
    lines = cart(db, user_id)
    return {"items": lines, "total": sum(line.product.price * line.quantity for line in lines)}


def cart_line(db, user_id, product_id):
    return db.scalar(select(CartItem).where(CartItem.user_id == user_id, CartItem.product_id == product_id))


def update_cart(db, user_id, product_id, quantity, add=False):
    item = cart_line(db, user_id, product_id)
    if not add and item is None:
        raise HTTPException(404, "Себетте бұл тауар жоқ")
    goods = product(db, product_id)
    if add and item:
        quantity += item.quantity
    if quantity > min(99, goods.stock):
        raise HTTPException(409, "Қоймада жеткілікті тауар жоқ немесе 99 дана шегінен асты")
    if item is None:
        item = CartItem(user_id=user_id, product_id=product_id)
        db.add(item)
    item.quantity = quantity
    db.commit()


def remove_cart(db, user_id, product_id):
    row = cart_line(db, user_id, product_id)
    if row is None:
        raise HTTPException(404, "Себетте бұл тауар жоқ")
    db.delete(row)
    db.commit()


def checkout(db, user_id, data):
    lines = cart(db, user_id)
    if not lines:
        raise HTTPException(409, "Себет бос")
    if any(not line.product.active or line.quantity > line.product.stock for line in lines):
        raise HTTPException(409, "Себетте қолжетімсіз тауар бар немесе қойма қоры жеткіліксіз")
    placed_at = datetime.now(timezone.utc)
    order = Order(
        user_id=user_id, created_at=placed_at, delivery_date=estimate_delivery_date(placed_at),
        address=data.address, total=0,
    )
    for line in lines:
        goods = line.product
        order.items.append(OrderItem(
            product_id=goods.id, product_name=goods.name, unit_price=goods.price, quantity=line.quantity
        ))
        order.total += goods.price * line.quantity
        goods.stock -= line.quantity
        db.delete(line)
    db.add(order)
    db.commit()
    return order


def orders(db, user_id):
    stmt = select(Order).where(Order.user_id == user_id).order_by(Order.id.desc())
    return list(db.scalars(stmt))


def admin_orders(db, page_number):
    page_size = 20
    stmt = (
        select(Order, User.username)
        .join(User, Order.user_id == User.id)
        .order_by(Order.id.desc())
        .offset((page_number - 1) * page_size)
        .limit(page_size + 1)
    )
    rows = db.execute(stmt).all()
    return rows[:page_size], len(rows) > page_size
