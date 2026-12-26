# Architecture

## System context

```text
Claude / Cursor / MCP Inspector             Twiggy Genie web client (planned)
                |                                      |
      Streamable HTTP /mcp                    REST /api/genie + /api/cart
                |                                      |
        FastMCP server ----------------------- FastAPI commerce API
                |                                      |
                +----------- Shared policy/services --+
                                   |
                            SQLAlchemy ORM
                                   |
                     SQLite (dev) / PostgreSQL (prod)
                                   |
                       Seeded dataset: 120 / 3000
```

## Data model

- `users`: credentials (for registered accounts), address/location, city, diet, allergens, budget.
- `restaurants`: official stable restaurant IDs R001–R120, city, cuisine, coordinates, opening flag and rating.
- `dishes`: official stable dish IDs D0001–D3000, restaurant FK, veg type, Jain flag, allergens, price, spice, prep time and rating.
- `cart_items`: user + dish unique pair and quantity; user FK provides isolation.
- `orders`: user, status, immutable item snapshot, total and restaurant.
- `confirmations`: opaque ID, user, cart fingerprint, expiry and consumption timestamp.

## Safety and trust boundaries

1. Bearer JWT identifies one user at the API/MCP boundary.
2. Every cart/order query scopes by authenticated user ID.
3. `safe_dish` enforces dietary profile, allergen intersection, city and restaurant-open flag in code.
4. Preview issues a random, short-lived confirmation bound to user and canonical cart fingerprint.
5. Place-order revalidates the live cart and policy, checks expiry and one-time use, and rejects a changed cart.
6. Restaurant descriptions are treated as display-only untrusted text. They are not interpolated into system instructions or used as executable policy.

## ETA assumptions

The dataset has restaurant coordinates but no address geocoder or road-network routing provider. When the user's profile has coordinates, great-circle distance (Haversine) is used. Otherwise, the documented city-centre coordinate is used. Travel estimate assumes 20 km/h with a five-minute minimum and is added to dish prep minutes. Production should replace this estimate with a routing API and geocoded delivery address.

## Order simulator

The simulator advances one status per 15 seconds since creation when an order is tracked. This gives deterministic lifecycle progression without an always-running worker. Production should use a durable background queue/scheduler.

## Trade-offs and next steps

SQLite keeps local setup simple; `DATABASE_URL` supports PostgreSQL. For production, add Alembic migrations, refresh-token/session revocation, password-reset flow, rate limiting, structured audit logging, delivery-address geocoding, real payment integration, transaction/locking tests and persistent job scheduling. MCP client header propagation should be integration-tested with the actual target client before claiming interoperability.
