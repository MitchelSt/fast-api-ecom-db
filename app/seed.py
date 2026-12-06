"""Optional demo data: python -m app.seed (only on an empty database)."""

from sqlmodel import Session, select

from app.database import create_db_and_tables, engine
from app.domains.customers.models import Address, Customer


def seed() -> None:
    create_db_and_tables()
    with Session(engine) as session:
        customer = Customer(
            name="Sam Jansen",
            email="sam@example.com",
            addresses=[Address(street="Kerkstraat 10", city="Utrecht", postal_code="3511 AA")],
        )

        session.add_all([customer])
        session.flush()

        session.commit()
        print("Demo data created.")


if __name__ == "__main__":
    seed()
