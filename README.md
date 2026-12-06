# Webshop API — FastAPI, SQLModel & PostgreSQL

Dezelfde kleine webshop-API met een domeingedreven mappenstructuur, maar nu met
persistente opslag in PostgreSQL. SQLModel verzorgt de ORM én de validatie van
API-schema's. De bestaande domeinen en HTTP-routes zijn behouden.

## Starten

Vereisten: Python 3.11+ en Docker met Docker Compose (of een bestaande PostgreSQL-server).
Voer de commando's uit vanuit de projectmap.

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt

cp .env.example .env               # Windows: copy .env.example .env
podman compose up -d --wait db
uvicorn main:app --reload
```

Open [Swagger UI](http://127.0.0.1:8000/docs) of [OpenAPI](http://127.0.0.1:8000/openapi.json).
De tabellen worden bij het starten automatisch aangemaakt als ze nog niet bestaan.
De database draait op `localhost:5432` en de API op `localhost:8000`.

### Databaseconfiguratie

`.env.example` bevat de lokale standaardinstellingen:

```dotenv
DATABASE_URL=postgresql+psycopg://webshop:webshop@localhost:5432/webshop
```

De `postgresql+psycopg://`-URL selecteert de PostgreSQL-driver Psycopg 3.
Pas de URL in `.env` aan als je een andere database gebruikt. Docker Compose draait
alleen PostgreSQL; FastAPI draai je lokaal. De credentials zijn uitsluitend voor
lokale ontwikkeling. Gebruik in productie eigen credentials en secrets.

`docker compose down` stopt PostgreSQL maar behoudt de data in het named volume
`postgres_data`. **`docker compose down -v` verwijdert ook de database-inhoud.**

### Optionele voorbeelddata

```bash
python -m app.seed
```

Dit maakt de tabellen zo nodig aan en vult een lege database met Sam Jansen,
twee producten, een lege cart, een order en een bijbehorende invoice. Een tweede
run op een niet-lege database wordt overgeslagen. De oorspronkelijke invoice
verwees naar een order die nog niet bestond; de nieuwe demo-order maakt die relatie
consistent en de invoice volgt het ordertotaal (€128,90).

Zonder dit commando begin je met lege tabellen.

## Domeinen en routes

| Domein | Routes |
|---|---|
| Customers | `GET/POST /api/customers`, `GET/PATCH/DELETE /api/customers/{customer_id}` |
| Products | `GET/POST /api/products`, `GET /api/products/{product_id}` |
| Carts | `GET/POST /api/carts`, `GET /api/carts/{cart_id}` |
| Orders | `GET/POST /api/orders`, `GET /api/orders/{order_id}` |
| Invoices | `GET /api/invoices`, `GET /api/invoices/{invoice_id}` |
| Payments | `GET/POST /api/payments`, `GET /api/payments/{payment_id}` |

## Architectuur

```text
fast-api-ecom/
├── app/
│   ├── database.py             # Engine, sessie-dependency, tabelregistratie
│   ├── money.py                # Decimal met JSON-number serialisatie
│   ├── seed.py                 # Optionele voorbeelddata
│   └── domains/
│       ├── customers/
│       │   ├── models.py       # SQLModel tabellen + API-schema's
│       │   └── endpoints.py    # HTTP-routes + databasebewerkingen
│       ├── products/           # Zelfde indeling voor elk domein
│       ├── carts/
│       ├── orders/
│       ├── invoices/
│       └── payments/
├── tests/
│   └── test_api.py
├── .env.example
├── compose.yaml
├── main.py
├── requirements.txt
└── requirements-dev.txt
```

De domeingrenzen blijven hetzelfde. Elk domein is eigenaar van zijn eigen modellen
én endpoints. `database.py` bevat alleen gedeelde database-infrastructuur.
Er is geen generieke repository, Unit of Work-wrapper of aparte SQLAlchemy-
modelhiërarchie toegevoegd: voor deze eenvoudige CRUD-applicatie volstaat een
SQLModel `Session`. Als de businesslogica later groeit, kunnen domeinservices of
repositories toegevoegd worden zonder de tabelmodellen te vervangen. Dit is dus
pragmatische domeinorganisatie, geen strikt persistence-onafhankelijk DDD-model.

### Eén modelbasis, meerdere toepassingen

Bijvoorbeeld `app/domains/products/models.py`:

- `ProductBase(SQLModel)`: gedeelde velden en validatie.
- `Product(ProductBase, table=True)`: de daadwerkelijke PostgreSQL-tabel, inclusief database-ID en constraints.
- `ProductCreate(ProductBase)`: het requestmodel voor een POST, zonder ID.
- `ProductRead(ProductBase)`: het responsemodel met verplichte ID.

Alleen `table=True` maakt een tabel. De andere modellen worden gebruikt voor
validatie en OpenAPI. Zo is er geen dubbele SQLAlchemy- en Pydantic-definitie.
SQLModel gebruikt deze libraries wel onder water. Alleen waar nodig worden direct
hun extra voorzieningen gebruikt, zoals `CheckConstraint`, `IntegrityError`,
`DateTime` en `PlainSerializer`.

### Eén Session per HTTP-request

`app/database.py` maakt één engine en geeft via een FastAPI-dependency voor elk
request een eigen `Session` terug. De sessie wordt na het request gesloten.

```python
from typing import Annotated
from fastapi import Depends
from sqlmodel import Session

# engine is the shared SQLModel engine

def get_session():
    with Session(engine) as session:
        yield session

SessionDep = Annotated[Session, Depends(get_session)]
```

Een endpoint kan vervolgens direct de SQLModel-API gebruiken:

```python
@router.post("", response_model=ProductRead, status_code=201)
def create_product(payload: ProductCreate, session: SessionDep):
    product = Product.model_validate(payload)
    session.add(product)
    session.commit()
    session.refresh(product)
    return product
```

`session.exec(select(Product))` vervangt de dictionary-lookup voor collecties;
`session.get(Product, product_id)` haalt één record op via de primaire sleutel.
IDs worden door de database gegenereerd. Met `commit()` wordt een wijziging
permanent en met `refresh()` wordt de databaseversie opnieuw ingelezen. Een
samengesteld object zoals een order met regels wordt in één transactie opgeslagen.
Bij een integrity-conflict wordt de transactie teruggedraaid en geeft de API 409.

## Relaties in PostgreSQL

```mermaid
erDiagram
    CUSTOMERS ||--o{ ADDRESSES : has
    CUSTOMERS ||--o{ CARTS : owns
    CUSTOMERS ||--o{ ORDERS : places
    CARTS ||--o{ CART_ITEMS : contains
    PRODUCTS ||--o{ CART_ITEMS : references
    ORDERS ||--|{ ORDER_ITEMS : contains
    PRODUCTS ||--o{ ORDER_ITEMS : references
    ORDERS ||--o{ INVOICES : has
    ORDERS ||--o{ PAYMENTS : has
```

Negen tabellen: `customers`, `addresses`, `products`, `carts`, `cart_items`,
`orders`, `order_items`, `invoices`, `payments`.

- Adressen, cartregels en orderregels hebben een eigen tabel en foreign key.
  De API retourneert ze nog steeds als geneste arrays, zonder interne regel-IDs.
- Binnen een aggregate (`Customer`/`Address`, `Cart`/`CartItem`, `Order`/`OrderItem`)
  worden child-records beheerd via SQLModel `Relationship` en cascade delete.
  `selectin` haalt de collecties efficiënt op bij lijstqueries.
- Tussen domeinen verwijzen de modellen naar foreign keys, zonder een netwerk
  van ORM-relaties tussen alle domeinen. Referentiële integriteit wordt ook door
  PostgreSQL afgedwongen; cross-domain foreign keys gebruiken `RESTRICT`.
- Een customer met een cart of order kan daarom niet worden verwijderd (409).
  Bij een customer zonder deze relaties worden de adressen mee verwijderd.
- Bedragen gebruiken `Decimal` / `NUMERIC(12,2)`, geen floats in de database.
  De JSON-response blijft een getal zoals in de oorspronkelijke API. Invoer met
  meer dan twee decimalen wordt afgekeurd. Statussen en betaalmethoden hebben
  enumtypes met dezelfde API-waarden; PostgreSQL slaat de enumnamen op.
- Betalingen krijgen een UTC-tijdstip (PostgreSQL `TIMESTAMP WITH TIME ZONE`).

`PATCH /api/customers/{customer_id}` werkt met `exclude_unset=True`: niet
meegestuurde velden blijven onveranderd, `addresses: []` verwijdert alle adressen,
en een meegegeven adreslijst vervangt de bestaande lijst. Expliciete `null` voor
naam, e-mail of adressen levert 422 op, omdat deze velden niet nullable zijn.

## Voorbeeld: gegevens aanmaken via de API

Maak eerst een customer en product, gebruik daarna de teruggegeven IDs voor cart,
order en payment. Voorbeeld met IDs `1` op een lege database:

```bash
curl -X POST http://127.0.0.1:8000/api/customers \
  -H 'Content-Type: application/json' \
  -d '{"name":"Sam Jansen","email":"sam@example.com","addresses":[{"street":"Kerkstraat 10","city":"Utrecht","postal_code":"3511 AA"}]}'

curl -X POST http://127.0.0.1:8000/api/products \
  -H 'Content-Type: application/json' \
  -d '{"name":"Wireless mouse","price":24.95,"stock":20}'

curl -X POST http://127.0.0.1:8000/api/orders \
  -H 'Content-Type: application/json' \
  -d '{"customer_id":1,"items":[{"product_id":1,"quantity":2,"unit_price":24.95}]}'
```

Na een herstart van FastAPI staan de aangemaakte gegevens nog in PostgreSQL.
De oorspronkelijke businesslogica is verder behouden: orders nemen de meegestuurde
unit price over, voorraad wordt niet afgeboekt, payments starten als pending en
invoices hebben alleen leesroutes. Er is geen authenticatie of betaalprovider.
Voeg in een echte webshop server-side prijs- en voorraadcontrole toe voordat je
orders en betalingen accepteert.

## Tests

```bash
pip install -r requirements-dev.txt
python -m pytest -q
```

Standaard gebruiken de tests per test een tijdelijke SQLite-database op schijf,
met foreign keys ingeschakeld. Ze testen alle domeinen, CRUD, validatie,
relaties, persistente data na een API-herstart en de seed.

Wil je dezelfde tests op PostgreSQL draaien? Maak een **aparte, lege** database:

```bash
docker compose exec db createdb -U webshop webshop_test
TEST_DATABASE_URL=postgresql+psycopg://webshop:webshop@localhost:5432/webshop_test python -m pytest -q
```

De fixture weigert een testdatabase die al tabellen bevat en ruimt de eigen
geteste tabellen op na elke test. Gebruik nooit een database met waardevolle data.

**Verificatie bij oplevering:** Python-syntax, behoud van de oorspronkelijke routes
en de losse Decimal-serializer zijn gecontroleerd. De volledige pytest-suite
kon hier niet starten omdat SQLModel niet geinstalleerd was en de omgeving geen
toegang tot PyPI had. Voer de bovenstaande tests lokaal uit na installatie.

## Migraties en overzetten

De oude `app/domains/*/store.py`-bestanden zijn verwijderd; de ZIP bevat de volledige
nieuwe projectstructuur, zonder `.git`, `.venv`, IDE-bestanden of caches. Kopieer de
bestanden naar je eigen project en verwijder de zes oude `store.py`-bestanden als
je over de bestaande map heen kopieert. Bewaar je eigen `.git` en lokale instellingen.
De oude dictionaries bevatten alleen tijdelijke data; de seed recreëert de
voorbeelddata, geen historische runtime-data.

Voor deze oefenapp gebruiken we `SQLModel.metadata.create_all()` in de FastAPI
lifespan. Dit maakt ontbrekende tabellen aan, maar wijzigt bestaande tabellen
niet. Voor een langer bestaand project gebruik je Alembic-versiemigraties met
`SQLModel.metadata` als target metadata en draai je migraties vóór de API start.
Er is bewust nog geen migratieframework toegevoegd om de eerste SQLModel-versie
klein en inzichtelijk te houden.

## Documentatie

- [SQLModel: session dependency](https://sqlmodel.tiangolo.com/tutorial/fastapi/session-with-dependency/)
- [SQLModel: multiple models](https://sqlmodel.tiangolo.com/tutorial/fastapi/multiple-models/)
- [SQLModel: cascade delete](https://sqlmodel.tiangolo.com/tutorial/relationship-attributes/cascade-delete-relationships/)
- [SQLModel: Decimal](https://sqlmodel.tiangolo.com/advanced/decimal/)
