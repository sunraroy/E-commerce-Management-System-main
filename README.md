# Commerce Desk

A Django storefront and store-operations dashboard backed by the existing MySQL
database `ecommerce_management`.

## Database safety

The `Customer`, `Product`, `Order`, and `OrderItem` models map to the existing
`customers`, `products`, `orders`, and `order_items` tables. They are marked
unmanaged so Django migrations will not create, drop, or alter those tables.
The only store-owned table migration is the additive `store_productimage`
table used for uploaded product photos. Django's own auth/admin tables are also
created in the configured database when migrations are applied.

The application does not seed, clear, or recreate store records. Make a
separate database backup before any production schema change.

## Setup

1. Install Python 3.10+ and MySQL Community Server. Start the server and verify
   the existing `ecommerce_management` database is available.
2. Install dependencies:

   ```powershell
   python -m pip install -r requirements.txt
   ```

3. Configure local credentials in the ignored `.env` file. `.env.example`
   documents the required variables; never commit `.env`.
4. Apply additive Django migrations to the existing database:

   ```powershell
   python manage.py migrate
   ```

5. Create a staff login and start the development server:

   ```powershell
   python manage.py createsuperuser
   python manage.py runserver
   ```

6. Open `http://127.0.0.1:8000/`. The public storefront is at `/products/`;
   staff operations are at `/admin/dashboard/`.

## Features

- Product catalogue, detail pages, category and SKU/name search, stock-aware
  session cart, product image uploads, and responsive templates.
- Customer and product administration, protected deletion, customer order
  history, searchable order management, printable invoices, and reports.
- Checkout supports new customer registration. Existing customer selection is
  limited to staff users so public visitors cannot browse customer records.
- Demo Payment is explicitly simulated and stores no card details. Cash on
  Delivery remains pending.
- Checkout locks products and updates order, order-item, and stock records in a
  single transaction. Cancellation restores stock only on the first permitted
  cancellation; shipped/delivered orders cannot be cancelled, and paid
  cancellations are marked refunded.
- Customer order tracking is available in the browser session that placed the
  order; store management pages require staff authentication.

Low stock is defined as five or fewer units. Revenue reports include paid,
non-cancelled orders only.
