<div align="center">

<img src="resto_book/public/images/restobook-logo.svg" width="72" alt="RestoBook logo">

# RestoBook

**Restaurant and cloud kitchen operations for Frappe**

Touch POS · Real-time Kitchen Display · Floor Plan · Recipe Costing · Ingredient Stock Deduction · Wastage & Stock Counts · Online Table Booking · Day Closing with Cash Reconciliation

![Frappe](https://img.shields.io/badge/Frappe-v14%20%7C%20v15%20%7C%20v16-0089FF?logo=frappe&logoColor=white)
![ERPNext](https://img.shields.io/badge/ERPNext-optional-2F9E44)
![Socket.io](https://img.shields.io/badge/Realtime-Socket.io-010101?logo=socketdotio&logoColor=white)
![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![License](https://img.shields.io/badge/License-MIT-yellow)

</div>

---

RestoBook runs the floor, the kitchen and the back office of a restaurant or cloud kitchen:
- **Front of house** takes orders on a touch **POS**, watches a live **floor plan**, and books tables by phone or through an **online booking page**.
- **The kitchen** works from a **real-time kitchen display**: tickets arrive by station the moment a waiter sends them, change colour as they age, and every bump flows back to the waiter.
- **The back office** costs every dish from its **recipe**, takes ingredients out of stock as dishes are sold, records **wastage** and **stock counts**, and closes each business day with a **cash count** and over/short.

It runs on **plain Frappe**. When **ERPNext** is installed as well, a day closing can be booked as one draft **Journal Entry**.

## Table of contents

- [Features](#features)
- [How an order flows](#how-an-order-flows)
- [Modules and DocTypes](#modules-and-doctypes)
- [Installation](#installation)
- [Getting started](#getting-started)
- [Bills, costs and cash: the maths](#bills-costs-and-cash-the-maths)
- [Real-time events](#real-time-events)
- [Online reservations](#online-reservations)
- [Roles and permissions](#roles-and-permissions)
- [Reports, screens and dashboard](#reports-screens-and-dashboard)
- [Automation](#automation)
- [Business rules](#business-rules)
- [ERPNext integration (optional)](#erpnext-integration-optional)
- [API](#api)
- [Running tests](#running-tests)
- [Project structure](#project-structure)
- [Technical highlights](#technical-highlights)
- [Roadmap](#roadmap)
- [License](#license)

## Features

### Restaurant POS
- Touch-friendly desk page for **dine-in, takeaway and delivery**, with a menu grid by category, search, and vegetarian and spicy badges
- An **options dialog** for modifier groups (required and optional, min/max choices, extra price), plus a kitchen note per dish
- **Live totals**: discount, service charge, tax included or added, and cash rounding. They are worked out in the browser with the same rules as the server, and the server re-prices every save
- Orders are **saved as drafts automatically**, so a refresh or a second device never loses a table
- **Send to Kitchen** fires only what the kitchen has not seen yet. Reducing a dish that was already sent needs a void reason and produces a VOID ticket
- **Pay** with split payments, tips and cash change, then print the guest bill
- **Void Order** for abandoned tables. Sold-out dishes grey out live on every POS

### Kitchen display (real-time)
- One screen per station (or all stations), updated over **Socket.io** with no refresh
- Tickets turn **amber and red** as they pass the warning and late thresholds, and new tickets **chime**
- Tap a dish to tick it ready. The last tick **bumps the ticket** and notifies the waiter
- VOID tickets stand out, so a cancelled dish is never cooked
- A **Recently ready** strip with **Recall**, full-screen mode, and a clock synced to the server

### Floor plan
- Every table with its status (Available, Occupied, Reserved, Needs Cleaning, Out of Service), guests, time seated, bill so far and kitchen progress
- Upcoming bookings on each table, **Seat** a booking in one tap, then jump straight to the order on the POS
- Updates in real time as orders, tickets and bookings change

### Menu and recipes
- **Menu Items** with categories, courses, kitchen stations, time windows (breakfast dishes only in the morning), dietary flags and allergens
- **Channel prices**: a fixed price per channel, or a markup (for example, +15% on a delivery app)
- **Modifier groups** whose options can add or remove an ingredient, so "extra cheese" is costed and deducted from stock
- **Recipes** with trim/cooking loss per line and **prep (sub-)recipes** such as sauces and doughs, at any depth, with cycle detection
- **Food cost, food cost %, gross margin and a suggested price** on every dish, kept current as ingredient prices move
- **Mark Sold Out ("86")** from the Menu Item form, or automatically when an ingredient runs out (optional)

### Ingredient stock
- Ingredients with **stock, recipe and purchase units** (bought by the case, stocked by the can, used by the gram)
- **Deliveries** (Ingredient Purchase) value stock at a **moving average** cost
- **Every sale deducts its recipes' ingredients** when the bill is paid. A refund puts them back
- **Wastage Entries** for ingredients or whole dishes (a dropped burger takes out its bun, patty and cheese), with a reason
- **Stock counts** that set the shelf quantity and value the variance
- A **stock ledger** of every movement, per-outlet balances, reorder levels and **low-stock alerts**

### Reservations
- Staff bookings with automatic **table assignment**: the smallest free table that fits the party
- A public **`/book-a-table`** page with live free slots. Guests get a confirmation email with a **manage link** to view or cancel
- A **calendar view**, reminder emails the day before, and automatic **No Show** marking

### Day closing
- One **Day Closing** per outlet and business day: covers, gross sales, discounts, service charge, tax, tips, refunds and voids
- Takings **per payment method**, expected against counted
- A **cash count by denomination**, the opening float and payouts, and the drawer's **over/short**
- Submitting it **locks the day**: no new orders, edits or refunds can land on it

### Digital menu
- A public **`/menu`** page by category, with prices, dietary flags, allergens and sold-out dishes marked

## How an order flows

```mermaid
sequenceDiagram
    participant W as Waiter (POS)
    participant RB as RestoBook
    participant K as Kitchen Display
    participant C as Cashier

    W->>RB: Seat table, add dishes and options
    RB-->>W: Priced draft order (autosaved)
    W->>RB: Send to Kitchen
    RB-->>K: Tickets per station (realtime + chime)
    K->>RB: Start / tick dishes ready
    RB-->>W: "Table 4: Grill ready" notification
    W->>RB: Second round, or reduce a dish with a void reason
    RB-->>K: New ticket / VOID ticket
    C->>RB: Pay (split, tip, cash change)
    RB-->>RB: Ingredients deducted, food cost on each line
    RB-->>RB: Tickets closed, table to Needs Cleaning
    C->>RB: End of day: Day Closing with cash count
    RB-->>RB: Over/short, day locked, optional Journal Entry
```

Order statuses run **Open → In Kitchen → Ready → Served → Paid**. An abandoned order is voided, and a paid order can be refunded by a manager. Both end as **Cancelled**.

## Modules and DocTypes

| Module | DocTypes |
|---|---|
| **Restaurant Setup** | RestoBook Settings *(single)*, Restaurant Outlet, Restaurant Outlet Hours *(child)*, Kitchen Station, Order Channel, Restaurant Payment Method |
| **Menu Management** | Menu Category, Menu Item, Menu Item Price *(child)*, Menu Item Modifier *(child)*, Modifier Group, Modifier Option *(child)*, Recipe, Recipe Ingredient *(child)* |
| **Front of House** | Dining Table, Table Reservation, Restaurant Order *(submittable)*, Restaurant Order Item *(child)*, Restaurant Order Payment *(child)*, Day Closing *(submittable)*, Day Closing Payment / Payout / Denomination *(child)* |
| **Kitchen Operations** | Kitchen Order *(ticket)*, Kitchen Order Item *(child)* |
| **Inventory Control** | Ingredient, Ingredient Stock *(per-outlet balance)*, Ingredient Ledger Entry, Ingredient Purchase *(submittable)*, Wastage Entry *(submittable)*, Ingredient Stock Count *(submittable)*, and their item tables |

That is 34 DocTypes, plus 3 desk pages, 8 script reports, 8 number cards, 4 dashboard charts, 4 print formats, 3 web pages and a workspace.

## Installation

Use the branch that matches your bench:

| Branch | Frappe | ERPNext (optional) | Python |
|---|---|---|---|
| [`version-16`](https://github.com/usama425/resto_book/tree/version-16) | v16 | v16 | 3.14 |
| [`version-15`](https://github.com/usama425/resto_book/tree/version-15) | v15 | v15 | 3.10 or newer |
| [`version-14`](https://github.com/usama425/resto_book/tree/version-14) | v14 | v14 | 3.10 or newer |

```bash
cd ~/frappe-bench

# get the app (the branch must match your Frappe version)
bench get-app https://github.com/usama425/resto_book --branch version-16

# install on any site (ERPNext is optional)
bench --site your-site.local install-app resto_book
bench build --app resto_book
bench --site your-site.local migrate
```

Requirements:
- Frappe v14, v15 or v16, with the socket.io server running (it is part of every standard bench)
- ERPNext v14, v15 or v16, optional

On install, RestoBook creates:
- **Roles**: Restaurant Manager, Restaurant Cashier, Restaurant Waiter, Kitchen Staff and Restaurant Storekeeper
- **Outlet**: "Main Restaurant", open 12:00–23:00 (to 01:00 on Friday and Saturday), with a 04:00 business-day cutoff
- **Kitchen stations**: Hot Kitchen, Grill, Cold Kitchen, Pastry and Bar, with target ticket times
- **Order channels**: Dine-in, Takeaway, Own Delivery and Delivery App (25% commission, 15% price markup)
- **Payment methods**: Cash, Card, Digital Wallet, Delivery App and Gift Voucher
- **RestoBook Settings** filled with sensible defaults

## Getting started

1. Open **RestoBook** from the apps screen (the sidebar on v14), or go to `/desk/restobook`.
2. In **RestoBook Settings**, set tax (included in prices or added), service charge, cash rounding, kitchen thresholds and reservation rules. To try everything straight away, click **Load Sample Data**. It adds 21 ingredients with opening stock, 7 dishes with recipes (including a prep sauce), modifier groups and 10 tables.
3. Check your **Restaurant Outlet** opening hours and add your **Dining Tables**.
4. Build the menu: **Menu Categories**, **Menu Items**, **Modifier Groups** and a **Recipe** for each dish.
5. Receive stock with an **Ingredient Purchase**.
6. Open the **Restaurant POS** on the floor, the **Kitchen Display** in the kitchen and the **Floor Plan** at the host stand.
7. At the end of the night, create a **Day Closing**, count the drawer and submit.

## Bills, costs and cash: the maths

All of these are pure functions in `utils/calculations.py`, unit tested without a database. Money rounds half up, as on a till.

### The bill

```
items        = Σ qty × (rate + options)
discount     = items × %   or a fixed amount (never more than the items)
service      = (items − discount) × service %          dine-in only, or all orders
tax          = base × rate / (100 + rate)               prices include tax
             = base × rate / 100                        tax added on top
grand total  = (items − discount + service [+ tax]) rounded to the cash increment
```

Payments with no amount pay the rest. On cash, the tendered amount above what is due is given back as change. Change is never given on cards. Tips are paid on top of the bill.

### Recipe cost

```
gross qty      = net qty / (1 − loss %)                 trim and cooking loss
line cost      = gross qty × cost per recipe unit
prep line      = gross qty × (prep recipe batch cost / its yield)
cost per dish  = Σ line costs / recipe yield
food cost %    = cost per dish / price before tax
suggested price = cost / target food cost %  (+ tax when prices include it)
```

Prep recipes are exploded down to raw ingredients at any depth. A recipe that uses itself, even through other prep recipes, is rejected.

### Stock valuation

```
on delivery:   new rate = (stock qty × rate + received qty × purchase rate) / (stock qty + received qty)
on cancel:     the delivery's value leaves at its own rate
sales, waste:  out at the current rate
```

A sale takes out what the recipes say the dishes should have used (theoretical usage), including ingredients added or removed by options. **Food Cost Analysis** compares it with actual usage: theoretical plus recorded wastage plus stock count variances. The gap is shrinkage.

### Menu engineering (Kasavana & Smith)

```
popular     = menu mix % ≥ 70% × (100% / number of dishes)
profitable  = margin per portion ≥ sales-weighted average margin
Star = popular + profitable   Plowhorse = popular only   Puzzle = profitable only   Dog = neither
```

### Cash reconciliation

```
expected cash = opening float + cash taken (net of change) − payouts
counted cash  = Σ denomination × count
over / short  = counted − expected
```

### Business day

Sales before the outlet's cutoff (04:00 by default) belong to the previous business day. Late-night service is closed with the day it started on, and order numbers restart each business day.

## Real-time events

Screens subscribe with `frappe.realtime.on`. The server publishes with `frappe.publish_realtime(..., after_commit=True)`, so a screen never shows something that was rolled back.

| Event | Sent when | Listened by |
|---|---|---|
| `resto_kitchen_update` | A ticket is created, started, ticked, bumped, recalled or closed | Kitchen Display, Floor Plan |
| `resto_order_update` | An order is saved, paid, voided or refunded | Floor Plan |
| `resto_table_update` | A table changes status, or its order's kitchen progress changes | Floor Plan |
| `resto_reservation_update` | A booking is made or changed | Floor Plan |
| `resto_menu_update` | A dish is sold out or back on the menu | Restaurant POS |
| `resto_alert` | A user gets a RestoBook notification (dish ready, low stock) | Every desk session (toast) |

## Online reservations

- **`/book-a-table`**: the guest picks a date and party size and sees the **free start times**. They are worked out from:
  - the outlet's opening hours, including service that runs past midnight
  - the dining duration (90 minutes by default) and the table reset buffer (15 minutes)
  - the minimum notice and how far ahead bookings are allowed
  - every table that can be booked online and is not already taken
- A booking is **confirmed instantly** with a table assigned (or left as a request for staff to confirm, if you prefer). The guest gets an email with a **manage link**.
- **`/reservation?token=…`**: the guest views or cancels their booking. The token is a random 24-character key, not the booking number.
- The booking endpoints are **guest APIs with rate limits** (for example, 10 bookings per hour per IP). The chosen time is re-checked against the free slots at the moment of booking, so a time someone else has just taken is refused.

## Roles and permissions

| Role | Access |
|---|---|
| **Restaurant Manager** | Everything, including settings, refunds, discounts above the cashier limit, and the cost fields (food cost, margins, valuation) |
| **Restaurant Cashier** | Orders and payments, voids, bookings, tables, Day Closing drafts |
| **Restaurant Waiter** | Orders (not payment), sends to the kitchen, bookings, tables, marks dishes served |
| **Kitchen Staff** | The Kitchen Display, ticket updates, wastage, read-only menu and recipes, Mark Sold Out |
| **Restaurant Storekeeper** | Ingredients, deliveries, stock counts, wastage and recipes |

Cost and margin fields are on **permission level 1**, so waiters and cashiers never see food cost or valuation, even through the API. Front-of-house actions such as voiding a sent dish, discounts above the limit and refunds are checked on the server, not just hidden in the UI.

## Reports, screens and dashboard

| Report | Shows |
|---|---|
| **Restaurant Sales Summary** | Sales by day, weekday, hour, order type, channel, server, table or payment method, with a chart |
| **Menu Engineering** | Every dish as a Star, Plowhorse, Puzzle or Dog, with menu mix, food cost, margin and what to do about it |
| **Food Cost Analysis** | Theoretical against actual usage per ingredient, and the shrinkage |
| **Kitchen Performance** | Ticket times by station, day or hour: average, median, slowest and % late |
| **Table Reservation Analysis** | Bookings, guests, no-shows and cancellations by day, weekday, hour, source or status |
| **Day Closing Register** | Every closing: sales, cash expected against counted, and the over/short |
| **Ingredient Stock Balance** | Quantity, value and reorder status per ingredient and outlet |
| **Restaurant Wastage Analysis** | What is thrown away, why, and what it costs |

**Desk pages**: **Restaurant POS** (`/desk/resto-pos`), **Kitchen Display** (`/desk/resto-kitchen-display`) and **Floor Plan** (`/desk/resto-floor-plan`).

The **RestoBook workspace** has:
- **8 number cards**: Sales Today, Bills Today, Guests Today, Open Orders, Bookings Today, Tickets in the Kitchen, Ingredients Running Low, Wastage This Week
- **4 charts**: Daily Sales, Sales by Channel, Orders by Type, Weekly Wastage Cost
- shortcuts to the three screens, and link cards

**Print formats**:
- **Guest Bill** (80 mm): with options, discount, service charge, tax, payments and change
- **Kitchen Ticket** (80 mm): large type, with options and notes, and RUSH and VOID tickets marked
- **Z Report** (A4): the day closing with payment methods, the cash count and over/short
- **Recipe Card** (A4): ingredients, method and prep time, with no costs

## Automation

| Schedule | Job |
|---|---|
| Every 15 minutes | Confirmed bookings whose guests have not arrived after the grace period become **No Show** |
| Daily | Refresh recipe costs and dish margins from the latest ingredient costs |
| Daily | Email tomorrow's guests a reminder with their manage link |
| Daily | Close kitchen tickets left on the screens long after service |
| Daily | Remind managers if yesterday has paid orders but no Day Closing |

Each record is processed and committed separately, so one bad record never stops a run. Emails are only sent when an outgoing email account exists. In-app notifications always work.

## Business rules

- **One open order per table.** Moving an order to another table frees the old one.
- **Sent dishes are never silently removed.** Reducing one needs a void reason and a cashier, and the kitchen gets a VOID ticket.
- **The server prices everything.** Channel prices, option prices, discounts and totals are recomputed on every save, whatever the browser sends.
- **Discounts need a reason.** Above the cashier limit (10% by default), they need a manager.
- **A bill is only closed when paid in full**, and overpayment must be recorded as a tip.
- **Stock moves on payment, not on order.** A void costs nothing, and a refund returns the ingredients.
- **Cancelling never rewrites history.** Ledger entries are kept and marked cancelled, balances are reversed, and a cancelled delivery is taken back out of the moving average.
- **A closed day is locked.** Orders, refunds and edits for that business day are refused, and only one Day Closing can exist per outlet and day.

## ERPNext integration (optional)

ERPNext is not required. When it is installed, RestoBook (on install, or on the next `bench migrate` if ERPNext comes later) adds:

| Where | Added |
|---|---|
| RestoBook Settings | An **Accounting** tab: Company, Cost Center, and the Sales, Service Charge, Tax, Tips Payable and Cash Over/Short accounts |
| Restaurant Payment Method | Account (cash in hand, card clearing, wallet or app receivable) |
| Day Closing | Journal Entry |

A submitted **Day Closing → Book in Accounts** creates a **draft** Journal Entry for an accountant to review:
- each payment method's takings are **debited** to its account
- **credits** go to sales, service charge (before tax), tax and tips payable
- the drawer's over/short goes between the cash account and the over/short account

Cancelling or deleting the Journal Entry frees the Day Closing so the day can be booked again. Without ERPNext, none of these fields, buttons or hooks are active.

## API

All POS, kitchen and booking endpoints are in `resto_book.api`. Staff endpoints check the user's RestoBook roles.

| Endpoint | Method | Purpose |
|---|---|---|
| `get_pos_data` | GET | Menu, categories, tables, open orders, channels, payment methods and bill settings |
| `get_item_options?menu_item=&order_channel=` | GET | A dish's modifier groups and channel price |
| `get_order?name=` | GET | One order for the POS |
| `save_order` / `send_order` / `pay_order` | POST | Save a draft order, send it to the kitchen, or settle and close it |
| `get_kitchen_tickets?outlet=&station=` | GET | Live and recently ready tickets, thresholds and server time |
| `update_ticket` / `toggle_ticket_item` | POST | Start, bump, recall or serve a ticket, or tick one dish |
| `get_floor?outlet=` | GET | Tables with status, orders and upcoming bookings |
| `booking_options` / `booking_slots` | GET (guest) | Outlets, limits and free start times |
| `book_table` / `cancel_my_booking` | POST (guest) | Book, or cancel with the manage token |
| `get_booking?token=` | GET (guest) | A booking by its manage token |

Example:

```bash
curl -X POST https://your-site/api/method/resto_book.api.book_table \
  -H "Content-Type: application/json" \
  -d '{"outlet": "Main Restaurant", "start": "2026-11-20 19:30:00", "party_size": 4,
       "guest_name": "Sara Khan", "phone": "+92 300 1234567", "email": "sara@example.com"}'
```

## Running tests

```bash
bench --site your-site.local set-config allow_tests true
bench --site your-site.local run-tests --app resto_book
```

The suite covers:
- **`tests/test_calculations.py`** (27 tests): bill totals (inclusive and exclusive tax, discounts, service charge, cash rounding), split payments and change, channel prices, option rules, kitchen deltas and ticket ageing, recipe explosion through prep recipes and cycle detection, food cost and suggested price, moving average and its reversal, business day cutoff, opening windows past midnight, slot finding and table picking, cash position and menu engineering. These are pure functions, with no database needed.
- **Restaurant Order**: kitchen rounds by station, VOID tickets, option pricing and rules, payment with stock deduction and food cost, table release, refund, one open order per table, sold-out dishes.
- **Recipe**: cost roll-up through a prep recipe to the dish, self-reference, one active recipe per dish.
- **Ingredient stock**: moving average and cancellation, purchase unit conversion, dish wastage, stock counts.
- **Table Reservation**: smallest-table assignment, double booking, seating opens an order, online booking only at offered times.
- **Day Closing**: sales and payment summary, cash count and over/short, the day lock, open orders blocking the close.

Integration tests build the sample restaurant inside the test transaction and roll it back after each test.

## Project structure

```
resto_book/
├── resto_book/
│   ├── hooks.py                    # apps screen, assets, install hooks, scheduler, Journal Entry hooks, jinja
│   ├── install.py                  # roles, outlet, stations, channels, payment methods, settings, ERPNext fields
│   ├── api.py                      # POS, kitchen display, floor plan and guest booking endpoints
│   ├── tasks.py                    # no-shows, cost refresh, reminders, stale tickets, closing reminder
│   ├── utils/
│   │   ├── calculations.py         # pure maths: bills, payments, recipes, stock, slots, cash, menu engineering
│   │   ├── kitchen.py              # tickets per station, VOID tickets, status sync, realtime publishing
│   │   ├── recipes.py              # recipe graph, costing, theoretical consumption
│   │   ├── stock.py                # stock ledger, balances, valuation, low-stock alerts, auto sold-out
│   │   ├── reservations.py         # service windows, busy tables, table assignment, free slots
│   │   ├── orders.py               # business day, numbering, day lock, table status
│   │   ├── menu.py                 # channel prices, options, availability
│   │   ├── accounting.py           # optional ERPNext Journal Entry for a day closing
│   │   ├── demo.py                 # Load Sample Data
│   │   └── notify.py, permissions.py, settings.py, jinja.py
│   ├── restaurant_setup/           # settings, outlets, stations, channels, payment methods
│   ├── menu_management/            # categories, dishes, modifiers, recipes, recipe card, Menu Engineering
│   ├── front_of_house/             # tables, bookings, orders, day closing, POS + floor plan, workspace, 3 reports
│   ├── kitchen_operations/         # kitchen tickets, kitchen display, ticket print, Kitchen Performance
│   ├── inventory_control/          # ingredients, ledger, purchases, wastage, stock counts, 3 reports
│   ├── public/                     # desk + web CSS, shared JS (totals, timers, chime, alerts), logo
│   ├── templates/emails/           # booking confirmation and reminder
│   ├── www/                        # /book-a-table, /reservation, /menu
│   └── tests/                      # pure maths tests and test data builders
├── pyproject.toml
└── README.md
```

## Technical highlights

- **Socket.io realtime done right**: events are published after commit, screens subscribe on show and unsubscribe on hide, refreshes are debounced, and timers use the server clock so ticket ages agree on every screen.
- **Three custom desk pages** (POS, kitchen display, floor plan) built on `frappe.pages`, with shared helpers for money, timers and status colours.
- **Inventory maths**: recursive recipe explosion with cycle detection, unit conversion across purchase, stock and recipe units, moving-average valuation with exact reversal, and theoretical vs actual food cost.
- **Concurrency-safe stock**: the ingredient row is locked (`SELECT … FOR UPDATE`) while a movement is posted, and balances change with SQL increments, never read-modify-write.
- **Guest-facing endpoints** with rate limits, server-side slot re-checks and unguessable manage tokens.
- **Cost privacy** with field-level permissions (permlevel 1), plus server-side role checks for voids, discounts and refunds.
- **ERPNext-optional design**: accounting fields are created only when ERPNext is present (also if it arrives later), and every ERPNext call is guarded.
- **Works on first install**:
  - default outlet, stations, channels, payment methods and settings are created on install
  - one-click sample data
  - email is optional
  - every scheduled job commits per record

## Roadmap

- [ ] Customer-facing QR ordering at the table
- [ ] Delivery aggregator webhooks (orders straight into the POS and kitchen)
- [ ] Course firing ("hold mains until starters are cleared")
- [ ] Purchase orders and supplier price lists for ingredients
- [ ] Offline POS with background sync

## Screenshots

_Add screenshots of the Restaurant POS, the Kitchen Display with ageing tickets, the Floor Plan, the online booking page, a recipe with its costing and a Z Report here._

## Contributing

Bug reports, ideas and pull requests are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md) for the development setup, code style and how to run the tests, and use the [issue forms](https://github.com/usama425/resto_book/issues/new/choose) to report a bug or request a feature.

Security problems should be reported privately as described in [SECURITY.md](SECURITY.md).

## License

MIT. See [license.txt](license.txt).
