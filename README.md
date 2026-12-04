# KapeCraft — Mobile-First Coffee Ordering App + Admin Dashboard (Django)

A clean, simple Django coffee-ordering storefront paired with a lightweight Admin UI for Sales, Inventory, Product CRUD, and Account Ownership.

## Quick Start

```bash
python manage.py migrate
python manage.py seed_shop --sample-orders
python manage.py runserver 8008
```

- **Storefront:** http://127.0.0.1:8008/
- **Admin Dashboard:** http://127.0.0.1:8008/dashboard/

## Seeded Accounts

| Role | Username | Email | Password | Permissions |
|---|---|---|---|---|
| **Shop Owner** | `owner` | `owner@kapecraft.ph` | `owner123` | Full Admin UI, Sales, Inventory, Product CRUD, Create Staff/Customers, Transfer Ownership |
| **Staff** | `barista` | `barista@kapecraft.ph` | `barista123` | Sales, Order Status, Inventory, Product CRUD, Create Customers (Owner protected) |
| **Customer** | `christian` | `christian@kapecraft.ph` | `coffee123` | Storefront ordering, own order history & profile |
