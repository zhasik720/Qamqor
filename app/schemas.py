from datetime import date, datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

Identifier = Annotated[int, Field(gt=0)]
Quantity = Annotated[int, Field(ge=1, le=99)]
Price = Annotated[int, Field(gt=0, le=10_000_000)]


class Input(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")


class Register(Input):
    username: str = Field(min_length=3, max_length=30, pattern=r"^[a-zA-Z0-9_.-]+$")
    password: str = Field(min_length=8, max_length=72)

    @field_validator("password")
    @classmethod
    def bcrypt_limit(cls, value):
        if len(value.encode("utf-8")) > 72 or "\x00" in value:
            raise ValueError("Құпиясөз 72 байттан аспауы және нөлдік байт қамтымауы керек")
        return value


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    role: str


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


class CategoryCreate(Input):
    name: str = Field(min_length=2, max_length=60)


class CategoryRead(CategoryCreate):
    model_config = ConfigDict(from_attributes=True)
    id: int


class ProductCreate(Input):
    category_id: Identifier
    name: str = Field(min_length=2, max_length=100)
    description: str = Field(min_length=8, max_length=1000)
    price: Price
    stock: int = Field(ge=0, le=100_000)


class ProductRead(ProductCreate):
    model_config = ConfigDict(from_attributes=True)
    id: int
    category: CategoryRead


class CatalogQuery(Input):
    q: str = Field(default="", max_length=100)
    category_id: Identifier | None = None
    min_price: int | None = Field(default=None, ge=0, le=10_000_000)
    max_price: int | None = Field(default=None, ge=0, le=10_000_000)
    page: int = Field(default=1, ge=1, le=100_000)
    size: int = Field(default=8, ge=1, le=50)

    @model_validator(mode="after")
    def price_range(self):
        if self.min_price is not None and self.max_price is not None and self.min_price > self.max_price:
            raise ValueError("Ең төмен баға ең жоғары бағадан аспауы керек")
        return self


class CatalogPage(BaseModel):
    items: list[ProductRead]
    total: int
    page: int
    size: int


class CartQuantity(Input):
    quantity: Quantity


class CartAdd(CartQuantity):
    product_id: Identifier


class CartLine(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    product: ProductRead
    quantity: int


class CartRead(BaseModel):
    items: list[CartLine]
    total: int


class Checkout(Input):
    address: str = Field(min_length=8, max_length=250)


class OrderLine(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    product_id: int
    product_name: str
    unit_price: int
    quantity: int


class OrderRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    created_at: datetime
    delivery_date: date
    address: str
    total: int
    items: list[OrderLine]
