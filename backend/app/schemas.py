import ipaddress
from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, StringConstraints, field_validator

Text120 = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Text140 = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=140)]
Text160 = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]
Email = Annotated[str, StringConstraints(strip_whitespace=True, to_lower=True, max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")]
Category = Literal["tops", "bottoms", "one-pieces"]
PhotoType = Literal["flat-lay", "model"]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class LoginInput(Input):
    email: Email
    password: str = Field(min_length=1, max_length=200)


class AccountInput(LoginInput):
    name: Text140
    role: Literal["reviewer", "store"]
    store_id: int | None = Field(default=None, gt=0)

    @field_validator("password")
    @classmethod
    def password_length(cls, value):
        if len(value) < 12:
            raise ValueError("Use a password with at least 12 characters.")
        return value


class StoreInput(Input):
    name: Text140
    url: HttpUrl
    contact_number: str = Field(default="", max_length=60)
    allowed_ips: list[str] = Field(default_factory=list, max_length=40)
    enabled: bool = True

    @field_validator("url")
    @classmethod
    def url_length(cls, value):
        if len(str(value)) > 500 or value.username or value.password:
            raise ValueError("Enter a website URL without credentials and under 500 characters.")
        return value

    @field_validator("allowed_ips")
    @classmethod
    def normalize_ips(cls, values):
        return list(dict.fromkeys(str(ipaddress.ip_network(value.strip())) for value in values))


class PeriodInput(Input):
    start_date: date
    months: int = Field(ge=1, le=36)


class TestStoreInput(Input):
    store: StoreInput
    period: PeriodInput


class ProductInput(Input):
    external_id: Text120
    name: Text160
    category: Category
    photo_type: PhotoType


class ReviewInput(Input):
    decision: Literal["published", "rejected"]
    note: Annotated[str, StringConstraints(strip_whitespace=True, max_length=1500)] = ""


class ActiveInput(Input):
    ids: list[int] = Field(min_length=1, max_length=100)
    active: bool


class TryOnInput(Input):
    product_id: Text120
    shopper_id: Text120
    shopper_info: dict[Literal["display_name", "reference"], Text160] = Field(default_factory=dict)
