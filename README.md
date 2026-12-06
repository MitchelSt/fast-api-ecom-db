# Webshop API — FastAPI, SQLModel & PostgreSQL

Dezelfde kleine webshop-API met een domeingedreven mappenstructuur, maar nu met
persistente opslag in PostgreSQL. SQLModel verzorgt de ORM én de validatie van
API-schema's. De bestaande domeinen en HTTP-routes zijn behouden.

## Starten

Vereisten: Python 3.11+ en Podman met Podman Compose (of een bestaande PostgreSQL-server).
Voer de commando's uit vanuit de projectmap.

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt

cp .env.example .env               # Windows: copy .env.example .env
podman compose up -d --wait db
uvicorn main:app --reload
```