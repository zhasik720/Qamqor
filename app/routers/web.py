import os
from secrets import compare_digest, token_urlsafe
from typing import Annotated
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates
from pydantic import ValidationError

from .. import schemas as s, services as shop
from ..database import ROOT
from ..delivery import estimate_delivery_date, shop_date
from ..dependencies import DB, require_admin
from ..security import TOKEN_MINUTES, issue_token, login, resolve_user

router = APIRouter(include_in_schema=False)
templates = Jinja2Templates(directory=str(ROOT / "app" / "templates"))
templates.env.filters["money"] = lambda value: f"{value:,}".replace(",", " ") + " ₸"
templates.env.filters["shop_date"] = shop_date
AUTH_MODES = {"login", "register", "admin"}
SESSION = "qamqor_session"
CSRF = "qamqor_form"
SECURE = os.getenv("SHOP_SECURE_COOKIE") == "1"


def page(request, name, user=None, status_code=200, **data):
    form_token = request.cookies.get(CSRF) or token_urlsafe(32)
    response = templates.TemplateResponse(
        request=request, name=name, context={"user": user, "csrf": form_token, **data},
        status_code=status_code,
    )
    if not request.cookies.get(CSRF):
        response.set_cookie(CSRF, form_token, httponly=True, samesite="strict", secure=SECURE)
    return response


def get_user(request, db):
    return resolve_user(db, request.cookies.get(SESSION))


def redirect(path):
    return RedirectResponse(path, status_code=303)


def authenticated(user):
    if not user:
        raise HTTPException(401, "Әрекетті орындау үшін жүйеге кіріңіз")
    return user


def read_form(request, values):
    data = dict(values)
    token = str(data.pop("csrf", ""))
    expected = request.cookies.get(CSRF, "")
    if not expected or not token.isascii() or not compare_digest(token, expected):
        raise HTTPException(403, "Пішіннің мерзімі өткен. Бетті қайта ашыңыз.")
    return data


async def form_fields(request: Request):
    return read_form(request, await request.form())


FormFields = Annotated[dict, Depends(form_fields)]


def format_validation(error):
    field, code = error["loc"][-1] if error["loc"] else "", error["type"]
    names = {
        "username": "Логин", "password": "Құпиясөз", "q": "Іздеу мәтіні", "page": "Бет",
        "category_id": "Санат", "quantity": "Саны", "name": "Атауы", "description": "Сипаттамасы",
        "price": "Бағасы", "stock": "Қойма қоры", "address": "Мекенжай",
        "min_price": "Ең төмен баға", "max_price": "Ең жоғары баға",
    }
    if code == "value_error":
        return error["msg"].removeprefix("Value error, ")
    ctx = error.get("ctx", {})
    hints = {
        "missing": "мәнді енгізіңіз",
        "int_parsing": "бүтін сан енгізіңіз",
        "string_too_short": f"кемінде {ctx.get('min_length')} таңба енгізіңіз",
        "string_too_long": f"{ctx.get('max_length')} таңбадан асырмаңыз",
        "string_pattern_mismatch": "латын әріптерін, цифрларды немесе . _ - таңбаларын қолданыңыз",
        "greater_than": f"мән {ctx.get('gt')} санынан үлкен болуы керек",
        "greater_than_equal": f"мән кемінде {ctx.get('ge')} болуы керек",
        "less_than_equal": f"мән {ctx.get('le')} санынан аспауы керек",
    }
    return f"{names.get(field, field)} — {hints.get(code, 'енгізілген мәнді тексеріңіз')}"


@router.get("/")
def index(request: Request, db: DB):
    raw = {key: val for key, val in request.query_params.items() if val != ""}
    filters = s.CatalogQuery.model_validate(raw)
    result = shop.catalog(db, filters)
    values = filters.model_dump(exclude_none=True, exclude={"page", "size"})
    def link(number):
        return "/?" + urlencode(dict(values, page=number)) + "#catalog"
    pages = (result["total"] + filters.size - 1) // filters.size
    return page(request, "catalog.html", get_user(request, db), result=result,
                categories=shop.categories(db), filters=filters, pages=pages,
                delivery_date=estimate_delivery_date(),
                previous=link(filters.page - 1) if filters.page > 1 else None,
                following=link(filters.page + 1) if filters.page < pages else None)


@router.get("/products/{product_id}")
def detail(request: Request, product_id: int, db: DB):
    return page(request, "detail.html", get_user(request, db),
                product=shop.product(db, product_id), delivery_date=estimate_delivery_date())


@router.get("/account/{mode}")
def auth_page(request: Request, mode: str, db: DB):
    if mode not in AUTH_MODES:
        raise HTTPException(404, "Бет табылмады")
    user = get_user(request, db)
    if mode == "admin":
        if user and user.role == "admin":
            return redirect("/admin/orders")
    elif user:
        return redirect("/")
    return page(request, "auth.html", mode=mode)


@router.post("/account/{mode}")
def auth_submit(request: Request, mode: str, data: FormFields, db: DB):
    if mode == "logout":
        response = redirect("/")
        response.delete_cookie(SESSION)
        return response
    if mode not in AUTH_MODES:
        raise HTTPException(404, "Бет табылмады")
    try:
        if mode == "register":
            user = shop.register(db, s.Register.model_validate(data))
        else:
            user = login(db, data.get("username", ""), data.get("password", ""))
            if mode == "admin":
                require_admin(user)
    except (HTTPException, ValidationError) as exc:
        status = exc.status_code if isinstance(exc, HTTPException) else 422
        message = exc.detail if isinstance(exc, HTTPException) else " · ".join(map(format_validation, exc.errors()))
        return page(request, "auth.html", mode=mode, status_code=status, message=message, username=data.get("username"))
    response = redirect("/admin/orders" if user.role == "admin" else "/")
    response.set_cookie(
        SESSION, issue_token(user), max_age=TOKEN_MINUTES * 60,
        httponly=True, samesite="lax", secure=SECURE,
    )
    return response


@router.get("/cart")
def read_cart(request: Request, db: DB):
    user = get_user(request, db)
    if not user:
        return redirect("/account/login")
    return page(request, "cart.html", user, cart=shop.cart_data(db, user.id),
                delivery_date=estimate_delivery_date())


@router.post("/cart/{product_id}/{action}")
def cart_action(request: Request, product_id: int, action: str, data: FormFields, db: DB):
    user = authenticated(get_user(request, db))
    if action == "remove":
        shop.remove_cart(db, user.id, product_id)
    elif action in {"add", "edit"}:
        quantity = s.CartQuantity.model_validate(data).quantity
        shop.update_cart(db, user.id, product_id, quantity, add=action == "add")
    else:
        raise HTTPException(404, "Әрекет табылмады")
    return redirect("/cart")


@router.get("/orders")
def read_orders(request: Request, db: DB):
    user = get_user(request, db)
    if not user:
        return redirect("/account/login")
    return page(request, "orders.html", user, orders=shop.orders(db, user.id),
                placed=request.query_params.get("placed"))


@router.post("/orders")
def order_action(request: Request, data: FormFields, db: DB):
    user = authenticated(get_user(request, db))
    checkout_data = s.Checkout.model_validate(data)
    order = shop.checkout(db, user.id, checkout_data)
    return redirect(f"/orders?placed={order.id}")


@router.get("/admin/orders")
def admin_orders_page(request: Request, db: DB, page_number: Annotated[int, Query(ge=1, le=100_000)] = 1):
    user = get_user(request, db)
    if not user:
        return redirect("/account/admin")
    require_admin(user)
    orders, has_more = shop.admin_orders(db, page_number)
    response = page(request, "admin_orders.html", user, orders=orders, page_number=page_number,
                    has_more=has_more)
    response.headers["Cache-Control"] = "no-store"
    return response


@router.get("/admin")
def admin_page(request: Request, db: DB, edit_product: int | None = None, edit_category: int | None = None,
               page_number: int = 1):
    user = get_user(request, db)
    if not user:
        return redirect("/account/admin")
    require_admin(user)
    filters = s.CatalogQuery(page=page_number, size=20)
    result = shop.catalog(db, filters)
    return page(request, "admin.html", user, results=result, categories=shop.categories(db),
                edit_product=shop.product(db, edit_product) if edit_product else None,
                edit_category=shop.get_category(db, edit_category) if edit_category else None)


@router.post("/admin/{kind}/{row_id}/{action}")
def admin_action(request: Request, kind: str, row_id: int, action: str, data: FormFields, db: DB):
    require_admin(authenticated(get_user(request, db)))
    if kind == "products" and action == "save":
        shop.save_product(db, s.ProductCreate.model_validate(data), row_id or None)
    elif kind == "categories" and action == "save":
        shop.save_category(db, s.CategoryCreate.model_validate(data), row_id or None)
    elif kind == "products" and action == "remove":
        shop.delete_product(db, row_id)
    elif kind == "categories" and action == "remove":
        shop.delete_category(db, row_id)
    else:
        raise HTTPException(404, "Әрекет табылмады")
    return redirect("/admin")
