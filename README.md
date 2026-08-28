# Aforro — Backend Developer Assignment

A complete Django REST backend implementation for the Aforro Backend Developer Round-2 assignment.

The project demonstrates:

- Django REST API development
- Relational data modeling with PostgreSQL
- Transaction-safe inventory handling
- Concurrent order processing
- Query optimization and N+1 prevention
- Product search and autocomplete
- Redis caching
- Celery asynchronous processing
- Dockerized development
- Seed data generation
- Automated tests

---

# 1. Tech Stack

| Technology | Purpose |
|---|---|
| Python 3.13 | Application runtime |
| Django 5.2 | Backend framework |
| Django REST Framework | REST APIs |
| PostgreSQL 16 | Primary database |
| Redis 7 | Cache and Celery broker |
| Celery 5.5 | Asynchronous task processing |
| Faker | Dummy data generation |
| Docker | Containerization |
| Docker Compose | Local orchestration |

---

# 2. Architecture

```text
                         Client
                           |
                           v
                  +-------------------+
                  |    Django API     |
                  |      :8000        |
                  +---------+---------+
                            |
             +--------------+--------------+
             |              |              |
             v              v              v
      +------------+   +----------+   +----------+
      | PostgreSQL |   |  Redis   |   |  Celery  |
      |    :5432   |   |  :6379   |   |  Worker  |
      +------------+   +----------+   +----------+
                            |
                            |
                            +----------------+
                                             |
                                             v
                                    Async Order Task
```

## Docker Services

The Docker Compose environment contains:

```text
web
 └── Django REST API

db
 └── PostgreSQL

redis
 └── Redis

celery
 └── Celery worker
```

PostgreSQL is used internally by Docker and does not need to expose port `5432` to the host machine.

---

# 3. Project Structure

```text
aforro-backend/
│
├── apps/
│   ├── __init__.py
│   │
│   ├── products/
│   │   ├── management/
│   │   │   └── commands/
│   │   │       └── seed_data.py
│   │   ├── migrations/
│   │   ├── admin.py
│   │   ├── apps.py
│   │   ├── models.py
│   │   ├── signals.py
│   │   ├── tests.py
│   │   └── views.py
│   │
│   ├── stores/
│   │   ├── migrations/
│   │   ├── admin.py
│   │   ├── apps.py
│   │   ├── models.py
│   │   ├── serializers.py
│   │   └── views.py
│   │
│   ├── orders/
│   │   ├── migrations/
│   │   ├── admin.py
│   │   ├── apps.py
│   │   ├── models.py
│   │   ├── serializers.py
│   │   ├── tasks.py
│   │   ├── urls.py
│   │   └── views.py
│   │
│   └── search/
│       ├── migrations/
│       ├── admin.py
│       ├── apps.py
│       ├── serializers.py
│       ├── urls.py
│       └── views.py
│
├── config/
│   ├── __init__.py
│   ├── asgi.py
│   ├── celery.py
│   ├── settings.py
│   ├── urls.py
│   └── wsgi.py
│
├── tests/
│   ├── __init__.py
│   ├── test_orders.py
│   └── test_search.py
│
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
├── manage.py
├── .dockerignore
└── README.md
```

---

# 4. Data Model

The application contains six primary models.

```text
Category
    |
    +---- Product
              |
              +---- Inventory
                         |
                         +---- Store

Store
    |
    +---- Order
              |
              +---- OrderItem
                         |
                         +---- Product
```

## Category

```text
name
```

A category can contain multiple products.

## Product

```text
title
description
price
category
created_at
```

## Store

```text
name
location
```

## Inventory

```text
store
product
quantity
```

A unique constraint ensures that a store cannot have multiple inventory records for the same product.

```python
models.UniqueConstraint(
    fields=["store", "product"],
    name="unique_store_product_inventory",
)
```

## Order

```text
store
status
created_at
```

Supported statuses:

```text
PENDING
CONFIRMED
REJECTED
```

## OrderItem

```text
order
product
quantity_requested
```

---

# 5. Database Consistency

Order creation is the most important transactional operation in the application.

The order workflow is:

```text
POST /orders/
       |
       v
Validate request
       |
       v
BEGIN TRANSACTION
       |
       v
Lock inventory rows
       |
       v
Check all requested quantities
       |
       +-----------------------------+
       |                             |
       v                             v
Insufficient stock             All stock available
       |                             |
       v                             v
REJECTED                     Deduct inventory
       |                             |
       |                             v
       |                         CONFIRMED
       |                             |
       +-------------+---------------+
                     |
                     v
                   COMMIT
                     |
                     v
                Celery Task
```

The operation uses:

```python
transaction.atomic()
```

and:

```python
select_for_update()
```

to protect inventory rows from concurrent modifications.

---

# 6. Concurrent Inventory Handling

Consider an inventory quantity of:

```text
Product A = 5
```

Two customers simultaneously request:

```text
Customer A → 4
Customer B → 4
```

Without row locking, both requests could potentially read:

```text
available = 5
```

and both could succeed incorrectly.

With:

```python
Inventory.objects.select_for_update()
```

the first transaction locks the row.

The second transaction waits until the first transaction finishes.

After the first order commits:

```text
Stock = 1
```

The second transaction then sees:

```text
Stock = 1
Requested = 4
```

and rejects the order.

This prevents overselling.

---

# 7. API Endpoints

## 7.1 Create Order

```http
POST /orders/
```

### Request

```json
{
    "store_id": 1,
    "items": [
        {
            "product_id": 25,
            "quantity_requested": 2
        },
        {
            "product_id": 50,
            "quantity_requested": 1
        }
    ]
}
```

### Successful response

```json
{
    "id": 1,
    "status": "CONFIRMED",
    "created_at": "2026-08-28T12:00:00Z",
    "store_id": 1,
    "items": [
        {
            "product_id": 25,
            "quantity_requested": 2
        },
        {
            "product_id": 50,
            "quantity_requested": 1
        }
    ]
}
```

### Insufficient stock

If any requested product does not have enough inventory:

```json
{
    "id": 2,
    "status": "REJECTED",
    "created_at": "2026-08-28T12:05:00Z",
    "items": [
        {
            "product_id": 25,
            "quantity_requested": 1000
        }
    ],
    "insufficient_items": [
        {
            "product_id": 25,
            "requested": 1000,
            "available": 25
        }
    ]
}
```

Stock is not deducted when the order is rejected.

---

# 8. List Store Orders

```http
GET /stores/<store_id>/orders/
```

Example:

```http
GET /stores/1/orders/
```

Response:

```json
[
    {
        "id": 10,
        "status": "CONFIRMED",
        "created_at": "2026-08-28T14:00:00Z",
        "total_items": 3
    },
    {
        "id": 9,
        "status": "REJECTED",
        "created_at": "2026-08-28T13:00:00Z",
        "total_items": 2
    }
]
```

Orders are returned newest first.

The total item count is calculated using database aggregation rather than querying every order separately.

Example:

```python
Order.objects.annotate(
    total_items=Count("items")
)
```

This avoids an N+1 query pattern.

---

# 9. List Store Inventory

```http
GET /stores/<store_id>/inventory/
```

Example:

```http
GET /stores/1/inventory/
```

Response:

```json
[
    {
        "product_title": "Laptop Bag",
        "price": "49.99",
        "category_name": "Accessories",
        "quantity": 25
    },
    {
        "product_title": "Laptop Charger",
        "price": "39.99",
        "category_name": "Electronics",
        "quantity": 40
    }
]
```

Results are sorted alphabetically by product title.

The query uses:

```python
select_related(
    "product",
    "product__category",
)
```

to avoid unnecessary database queries while serializing related product/category information.

---

# 10. Product Search

```http
GET /api/search/products/
```

## Keyword search

```http
GET /api/search/products/?q=laptop
```

The keyword is searched against:

```text
Product title
Product description
Category name
```

---

# 11. Search Filters

## Category

```http
GET /api/search/products/?category=1
```

## Minimum price

```http
GET /api/search/products/?min_price=100
```

## Maximum price

```http
GET /api/search/products/?max_price=1000
```

## Price range

```http
GET /api/search/products/?min_price=100&max_price=1000
```

## Store

```http
GET /api/search/products/?store_id=1
```

When `store_id` is supplied, inventory quantity for that store is included in the response.

## In-stock products

```http
GET /api/search/products/?store_id=1&in_stock=true
```

---

# 12. Search Sorting

## Price

```http
GET /api/search/products/?sort=price
```

Sorts products from lowest price to highest price.

## Newest

```http
GET /api/search/products/?sort=newest
```

Sorts products by newest creation time.

## Relevance

```http
GET /api/search/products/?q=laptop&sort=relevance
```

Relevance prioritizes:

1. Exact title matches
2. Title prefix matches
3. Other title matches
4. Other matching fields

---

# 13. Search Pagination

Search results use DRF pagination.

Default:

```text
20 results per page
```

Maximum:

```text
100 results per page
```

Example:

```http
GET /api/search/products/?q=laptop&page=2&page_size=20
```

Response:

```json
{
    "count": 100,
    "next": "http://localhost:8000/api/search/products/?q=laptop&page=3",
    "previous": "http://localhost:8000/api/search/products/?q=laptop&page=1",
    "results": [
        {
            "id": 25,
            "title": "Laptop Pro",
            "description": "Professional laptop",
            "price": "1299.99",
            "category_name": "Electronics",
            "inventory_quantity": null,
            "created_at": "2026-08-28T12:00:00Z"
        }
    ]
}
```

---

# 14. Product Autocomplete

```http
GET /api/search/suggest/?q=xxx
```

At least 3 characters are required.

Example:

```http
GET /api/search/suggest/?q=lap
```

Response:

```json
{
    "results": [
        "Laptop Bag",
        "Laptop Charger",
        "Laptop Stand",
        "Laptop Sleeve"
    ]
}
```

Maximum results:

```text
10
```

Prefix matches are prioritized before general substring matches.

For example, with:

```text
Laptop Bag
Laptop Stand
Gaming Laptop
```

a search for:

```text
lap
```

will prioritize:

```text
Laptop Bag
Laptop Stand
```

before:

```text
Gaming Laptop
```

---

# 15. Redis Caching

Redis is used to cache autocomplete results.

The Redis configuration is:

```text
redis://redis:6379/1
```

Cache keys follow:

```text
product_suggest:<query>
```

Example:

```text
product_suggest:lap
```

Cache timeout:

```text
300 seconds
```

## Request flow

First request:

```text
Client
  |
  v
Autocomplete API
  |
  v
Redis MISS
  |
  v
PostgreSQL
  |
  v
Store response in Redis
  |
  v
Client
```

Subsequent request:

```text
Client
  |
  v
Autocomplete API
  |
  v
Redis HIT
  |
  v
Client
```

This reduces repeated database queries for frequently requested autocomplete terms.

---

# 16. Cache Invalidation

Product changes can make autocomplete results stale.

Product creation, update, or deletion triggers cache invalidation through Django signals.

Current implementation clears the application cache:

```python
cache.clear()
```

This approach is simple and reliable for the assignment.

For a larger production deployment, targeted invalidation or versioned cache namespaces would be preferable because clearing the entire cache becomes increasingly expensive as the cache grows.

---

# 17. Celery

Celery is configured to use Redis as its broker.

Broker:

```text
redis://redis:6379/0
```

Result backend:

```text
redis://redis:6379/0
```

## Async task

The project contains:

```text
send_order_confirmation
```

The task receives an order ID and performs the confirmation operation asynchronously.

In a real production application, this task could send:

- email
- SMS
- push notification
- webhook
- external order notification

For this assignment, the task provides a dummy confirmation implementation.

---

# 18. Celery Transaction Handling

The task is triggered using:

```python
transaction.on_commit(
    lambda: send_order_confirmation.delay(order.id)
)
```

This ensures the Celery task is published only after the database transaction commits successfully.

The sequence is:

```text
BEGIN
  |
  +-- Lock inventory
  |
  +-- Validate stock
  |
  +-- Deduct stock
  |
  +-- Create order
  |
  +-- Create order items
  |
COMMIT
  |
  +-- Publish Celery task
          |
          v
      Celery Worker
```

This prevents a worker from processing an order that could later be rolled back.

---

# 19. Docker Setup

The project is fully containerized.

## Build

```bash
docker compose build
```

## Start

```bash
docker compose up -d
```

## Check containers

```bash
docker compose ps
```

Expected:

```text
aforro_postgres
aforro_redis
aforro_web
aforro_celery
```

## Stop

```bash
docker compose down
```

## Stop and remove volumes

```bash
docker compose down -v
```

> Warning: `-v` removes the PostgreSQL Docker volume and therefore deletes the local database data.

---

# 20. Database Migrations

Create migrations:

```bash
docker compose exec web python manage.py makemigrations
```

Apply migrations:

```bash
docker compose exec web python manage.py migrate
```

Check Django:

```bash
docker compose exec web python manage.py check
```

---

# 21. Seed Data

The assignment provides a Django management command:

```bash
python manage.py seed_data
```

Inside Docker:

```bash
docker compose run --rm web python manage.py seed_data
```

The command generates:

```text
12 categories
1000 products
20 stores
300+ inventory products per store
```

This provides enough data to test search, filtering, inventory, and order functionality.

---

# 22. Running Tests

Run the complete test suite:

```bash
docker compose run --rm web python manage.py test tests
```

The tests cover:

### Order tests

- successful order creation
- inventory deduction
- insufficient stock rejection
- inventory preservation after rejection
- store order listing
- store inventory listing

### Search tests

- keyword search
- price filtering
- autocomplete minimum character validation
- autocomplete prefix matching

Expected output:

```text
Found 8 test(s).

........
----------------------------------------------------------------------
Ran 8 tests in ...s

OK
```

---

# 23. Query Optimization

The project avoids common N+1 query problems.

## Order listing

Uses:

```python
Count("items")
```

to calculate total item count at the database level.

## Inventory listing

Uses:

```python
select_related(
    "product",
    "product__category",
)
```

because Product and Category are foreign-key relationships.

## Search

Uses:

```python
select_related("category")
```

to avoid additional queries while serializing category information.

---

# 24. Database Indexing

Frequently queried fields are indexed.

Examples include:

```text
Product.title
Product.price
Product.created_at
Order.status
Order.store + created_at
Inventory.store + product
Inventory.store + quantity
```

Indexes improve filtering, sorting, and lookup performance.

Indexes should be chosen based on actual query patterns rather than added indiscriminately.

---

# 25. Scalability Considerations

## Database

PostgreSQL is used as the primary relational database.

Potential future improvements:

- read replicas
- connection pooling
- query monitoring
- partitioning for very large order tables
- optimized composite indexes based on production query patterns

---

## Search

The current implementation uses Django ORM multi-field `icontains` queries.

This is appropriate for the assignment's dataset.

For a much larger catalog, search could be moved to:

```text
PostgreSQL Full Text Search
```

or a dedicated search engine such as:

```text
Elasticsearch
OpenSearch
```

depending on search complexity and scale.

---

## Redis

Redis currently caches autocomplete responses.

For a larger deployment:

- use targeted invalidation
- use cache namespaces/versioning
- configure eviction policies
- monitor cache hit rate
- separate cache and Celery Redis workloads when necessary

---

## Celery

Celery allows slow or external operations to run outside the API request.

Workers can be horizontally scaled:

```text
             Redis
                |
        +-------+-------+
        |       |       |
        v       v       v
     Worker  Worker  Worker
```

This allows asynchronous processing capacity to increase independently from the API.

---

## Inventory Concurrency

Inventory is protected using row-level database locking.

```python
select_for_update()
```

ensures concurrent order requests cannot incorrectly consume the same stock.

For very high traffic systems, additional strategies could include:

- atomic conditional updates
- optimistic locking
- inventory reservation systems
- distributed locks where appropriate

---

# 26. Error Handling

The API validates:

- store ID
- product ID
- requested quantity
- duplicate products
- empty order items
- insufficient stock

Invalid requests return appropriate HTTP error responses.

For example:

```json
{
    "detail": "Store not found."
}
```

---

# 27. Useful Commands

## Start application

```bash
docker compose up -d
```

## Stop application

```bash
docker compose down
```

## View API logs

```bash
docker compose logs -f web
```

## View Celery logs

```bash
docker compose logs -f celery
```

## View PostgreSQL logs

```bash
docker compose logs -f db
```

## View Redis logs

```bash
docker compose logs -f redis
```

## Django shell

```bash
docker compose exec web python manage.py shell
```

## Run migrations

```bash
docker compose exec web python manage.py makemigrations
docker compose exec web python manage.py migrate
```

## Seed data

```bash
docker compose run --rm web python manage.py seed_data
```

## Run tests

```bash
docker compose run --rm web python manage.py test tests
```

## Django system check

```bash
docker compose run --rm web python manage.py check
```

---

# 28. Example API Testing with cURL

## Create order

```bash
curl -X POST http://localhost:8000/orders/ \
  -H "Content-Type: application/json" \
  -d '{
    "store_id": 1,
    "items": [
      {
        "product_id": 25,
        "quantity_requested": 2
      }
    ]
  }'
```

## Store orders

```bash
curl http://localhost:8000/stores/1/orders/
```

## Store inventory

```bash
curl http://localhost:8000/stores/1/inventory/
```

## Product search

```bash
curl "http://localhost:8000/api/search/products/?q=laptop"
```

## Product search with filters

```bash
curl "http://localhost:8000/api/search/products/?q=laptop&store_id=1&in_stock=true&min_price=100&max_price=2000&sort=price"
```

## Autocomplete

```bash
curl "http://localhost:8000/api/search/suggest/?q=lap"
```

---

# 29. Design Decisions and Trade-offs

## Why PostgreSQL?

The application requires relational consistency between:

```text
Store
Product
Inventory
Order
OrderItem
```

PostgreSQL provides transactions, row-level locking, constraints, and reliable relational queries.

---

## Why `select_for_update()`?

Inventory is shared mutable state.

Two simultaneous orders should not be allowed to consume the same inventory.

Row-level locking provides database-level protection.

---

## Why `transaction.atomic()`?

An order involves multiple database changes:

```text
Create Order
Create OrderItems
Deduct Inventory
```

These operations should behave as one unit.

If one part fails, the transaction should roll back.

---

## Why Redis for autocomplete?

Autocomplete requests are frequently repeated.

For example:

```text
lap
lap
lap
lapt
lapt
```

Caching reduces repeated database work.

---

## Why Celery?

Order confirmation or external notification operations do not need to block the API response.

Celery allows those operations to run asynchronously.

---

## Why Docker?

Docker provides a consistent environment for:

```text
Django
PostgreSQL
Redis
Celery
```

and removes the need for developers to manually configure each infrastructure component.

---

# 30. Future Improvements

For a production system, the following improvements could be considered:

1. JWT/session authentication
2. Role-based authorization
3. API versioning
4. Structured application logging
5. Centralized exception handling
6. Monitoring and metrics
7. Distributed tracing
8. PostgreSQL full-text search
9. Dedicated search engine
10. More granular Redis cache invalidation
11. Celery retry policies
12. Dead-letter handling
13. Rate limiting
14. API documentation using OpenAPI/Swagger
15. CI/CD pipeline
16. Production Docker images
17. Kubernetes deployment
18. Database read replicas
19. Load balancing
20. More extensive integration and concurrency tests

---

# 31. Assignment Requirements Checklist

## Functional Requirements

- [x] Category model
- [x] Product model
- [x] Store model
- [x] Inventory model
- [x] Unique store/product inventory constraint
- [x] Order model
- [x] OrderItem model
- [x] Transactional order creation
- [x] Inventory validation
- [x] Stock deduction
- [x] Rejected order handling
- [x] Store order listing
- [x] Store inventory listing
- [x] Product keyword search
- [x] Search filters
- [x] Search sorting
- [x] Search pagination
- [x] Store-specific inventory quantity
- [x] Product autocomplete
- [x] Prefix matching
- [x] Seed data command

## Engineering Requirements

- [x] Redis integration
- [x] Redis autocomplete caching
- [x] Cache invalidation
- [x] Celery
- [x] Redis Celery broker
- [x] Asynchronous order confirmation
- [x] Docker
- [x] PostgreSQL
- [x] Redis container
- [x] Celery worker

## Submission Requirements

- [x] Complete Django project
- [x] Models
- [x] APIs
- [x] Serializers
- [x] URLs
- [x] Seed command
- [x] Redis integration
- [x] Celery integration
- [x] Docker environment
- [x] Automated tests
- [x] README
- [x] Scalability considerations

---

# 32. Running the Complete Project

For a fresh environment:

```bash
git clone <repository-url>
cd aforro-backend

docker compose build

docker compose up -d

docker compose exec web python manage.py migrate

docker compose run --rm web python manage.py seed_data
```

Verify:

```bash
docker compose ps
```

Run tests:

```bash
docker compose run --rm web python manage.py test tests
```

The API is then available at:

```text
http://localhost:8000/
```

---

# 33. Conclusion

This project demonstrates a complete backend module with:

```text
Django
   +
Django REST Framework
   +
PostgreSQL
   +
Redis
   +
Celery
   +
Docker
```

The implementation focuses on correctness and consistency for inventory/order operations, efficient database access, practical caching, asynchronous processing, and a clean separation of application responsibilities.# affaro_order
