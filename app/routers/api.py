from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query
from fastapi.security import OAuth2PasswordRequestForm

from .. import schemas as s, services as shop
from ..dependencies import DB, api_admin, api_user
from ..models import User
from ..security import issue_token, login

router = APIRouter(prefix="/api")
ID = Annotated[int, Path(gt=0)]
Buyer = Annotated[User, Depends(api_user)]
Admin = Annotated[User, Depends(api_admin)]


@router.post("/auth/register", response_model=s.UserRead, status_code=201, tags=["Аутентификация"])
def register(data: s.Register, db: DB):
    return shop.register(db, data)


@router.post("/auth/token", response_model=s.Token, tags=["Аутентификация"])
def token(db: DB, form: Annotated[OAuth2PasswordRequestForm, Depends()]):
    return s.Token(access_token=issue_token(login(db, form.username, form.password)))


@router.get("/categories", response_model=list[s.CategoryRead], tags=["Каталог"])
def list_categories(db: DB):
    return shop.categories(db)


@router.get("/products", response_model=s.CatalogPage, tags=["Каталог"])
def list_products(db: DB, filters: Annotated[s.CatalogQuery, Query()]):
    return shop.catalog(db, filters)


@router.get("/products/{product_id}", response_model=s.ProductRead, tags=["Каталог"])
def product_detail(product_id: ID, db: DB):
    return shop.product(db, product_id)


@router.get("/cart", response_model=s.CartRead, tags=["Себет"])
def read_cart(db: DB, user: Buyer):
    return shop.cart_data(db, user.id)


@router.post("/cart/items", response_model=s.CartRead, tags=["Себет"])
def add_cart(data: s.CartAdd, db: DB, user: Buyer):
    shop.update_cart(db, user.id, data.product_id, data.quantity, add=True)
    return shop.cart_data(db, user.id)


@router.patch("/cart/items/{product_id}", response_model=s.CartRead, tags=["Себет"])
def edit_cart(product_id: ID, data: s.CartQuantity, db: DB, user: Buyer):
    shop.update_cart(db, user.id, product_id, data.quantity)
    return shop.cart_data(db, user.id)


@router.delete("/cart/items/{product_id}", status_code=204, tags=["Себет"])
def delete_cart(product_id: ID, db: DB, user: Buyer):
    shop.remove_cart(db, user.id, product_id)


@router.get("/orders", response_model=list[s.OrderRead], tags=["Тапсырыс"])
def history(db: DB, user: Buyer):
    return shop.orders(db, user.id)


@router.post("/orders", response_model=s.OrderRead, status_code=201, tags=["Тапсырыс"])
def create_order(data: s.Checkout, db: DB, user: Buyer):
    return shop.checkout(db, user.id, data)


@router.post("/admin/products", response_model=s.ProductRead, status_code=201, tags=["Әкімші"])
def create_product(data: s.ProductCreate, db: DB, admin: Admin):
    return shop.save_product(db, data)


@router.put("/admin/products/{product_id}", response_model=s.ProductRead, tags=["Әкімші"])
def edit_product(product_id: ID, data: s.ProductCreate, db: DB, admin: Admin):
    return shop.save_product(db, data, product_id)


@router.delete("/admin/products/{product_id}", status_code=204, tags=["Әкімші"])
def remove_product(product_id: ID, db: DB, admin: Admin):
    shop.delete_product(db, product_id)


@router.post("/admin/categories", response_model=s.CategoryRead, status_code=201, tags=["Әкімші"])
def create_category(data: s.CategoryCreate, db: DB, admin: Admin):
    return shop.save_category(db, data)


@router.put("/admin/categories/{category_id}", response_model=s.CategoryRead, tags=["Әкімші"])
def edit_category(category_id: ID, data: s.CategoryCreate, db: DB, admin: Admin):
    return shop.save_category(db, data, category_id)


@router.delete("/admin/categories/{category_id}", status_code=204, tags=["Әкімші"])
def remove_category(category_id: ID, db: DB, admin: Admin):
    shop.delete_category(db, category_id)
