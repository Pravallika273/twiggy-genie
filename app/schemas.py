from pydantic import BaseModel, Field, EmailStr
from typing import Literal

Diet = Literal["veg", "jain", "eggetarian", "nonveg"]
class ProfileIn(BaseModel):
    diet: Diet = "veg"
    allergens: list[str] = []
    city: str = "Hyderabad"
    budget: int = Field(default=500, ge=1, le=100000)
class SignupIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8)
    name: str = "Guest"
    address: str | None = None
    city: str = "Hyderabad"
    diet: Diet = "veg"
    allergens: list[str] = []
    budget: int = Field(default=500, ge=1, le=100000)
class LoginIn(BaseModel):
    email: EmailStr
    password: str
class CartAddIn(BaseModel):
    dish_id: str
    quantity: int = Field(default=1, ge=1, le=50)
class SearchIn(BaseModel):
    city: str | None = None
    cuisine: str | None = None
    vegetarian: bool | None = None
    min_rating: float | None = Field(default=None, ge=0, le=5)
    max_price: int | None = Field(default=None, ge=1)
    max_eta: int | None = Field(default=None, ge=1)
    query: str | None = None
class PreviewIn(BaseModel): pass
class PlaceIn(BaseModel): confirmation_id: str
