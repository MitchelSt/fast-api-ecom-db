from typing import Annotated

from pydantic import EmailStr, StringConstraints, model_validator
from sqlmodel import Field, Relationship, SQLModel

PostalCode = Annotated[
    str,
    StringConstraints(
        min_length=3,
        max_length=12,
        strip_whitespace=True,
        to_upper=True,
    ),
]


class AddressBase(SQLModel):
    street: str = Field(min_length=2, schema_extra={"examples": ["Kerkstraat 10"]})
    city: str = Field(min_length=2, schema_extra={"examples": ["Utrecht"]})
    postal_code: PostalCode
    country: str = "Netherlands"


class CustomerBase(SQLModel):
    name: str = Field(min_length=2, schema_extra={"examples": ["Sam Jansen"]})
    email: EmailStr


class Customer(CustomerBase, table=True):
    __tablename__ = "customers"

    id: int | None = Field(default=None, primary_key=True)
    addresses: list["Address"] = Relationship(
        back_populates="customer",
        cascade_delete=True,
        sa_relationship_kwargs={"lazy": "selectin", "order_by": "Address.id"},
    )


class Address(AddressBase, table=True):
    __tablename__ = "addresses"

    id: int | None = Field(default=None, primary_key=True)
    customer_id: int = Field(foreign_key="customers.id", index=True, ondelete="CASCADE")
    customer: Customer = Relationship(back_populates="addresses")


class CustomerCreate(CustomerBase):
    addresses: list[AddressBase] = Field(default_factory=list)


class CustomerRead(CustomerCreate):
    id: int


class CustomerUpdate(SQLModel):
    name: str | None = Field(default=None, min_length=2)
    email: EmailStr | None = None
    addresses: list[AddressBase] | None = None

    @model_validator(mode="after")
    def reject_explicit_nulls(self):
        # Omitted fields are left unchanged; [] clears all addresses.
        for field in self.model_fields_set:
            if getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null")
        return self
