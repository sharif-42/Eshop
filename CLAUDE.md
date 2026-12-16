# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Overview

Eshop is a Django 6.1 (Python 3.12) + DRF backend for an e-commerce site, serving both a storefront and a dashboard. It runs in Docker (Postgres 15 + Redis 7); there is no supported host-native workflow.

## Commands

```shell
# Stack
docker-compose -f local.yml build
docker-compose -f local.yml up
docker-compose -f local.yml down

# Management commands (container name is eshop_django_1 under compose v1;
# use `docker-compose -f local.yml exec django <cmd>` if yours differs)
docker exec -it eshop_django_1 sh -c "python manage.py makemigrations"
docker exec -it eshop_django_1 sh -c "python manage.py migrate"
docker exec -it eshop_django_1 sh -c "python manage.py createsuperuser"
docker exec -it eshop_django_1 sh -c "python manage.py shell_plus"    # ipython, django-extensions
docker-compose -f local.yml run django sh -c "python manage.py startapp <App_Name>"

# Tests (pytest-django; settings come from pytest.ini, not manage.py)
docker exec -it eshop_django_1 sh -c "pytest"
docker exec -it eshop_django_1 sh -c "pytest products/tests/test_views/test_product_apis.py"
docker exec -it eshop_django_1 sh -c "pytest products/tests/test_views/test_product_apis.py::TestProductListAPI::test_product_list_api_for_empty_product"
docker exec -it eshop_django_1 sh -c "pytest -k product"
```

`--reuse-db` is on by default (`pytest.ini`); pass `--create-db` after model changes. Test settings (`Eshop/tests.py`) extend `base.py` with a locmem cache; a root `conftest.py` clears the cache around every test. Model factories live in `<app>/tests/factories.py` and are registered as fixtures (e.g. `product_factory`) via `pytest_factoryboy.register` in `<app>/tests/conftest.py`. No linter or type checker is wired up — mypy and tox are in `requirements/base.txt` but unconfigured. CI (`.github/workflows/workflow.yml`, on pushes and PRs to `main`) runs in `python:3.12-slim` with a `postgres:15.2` service: installs `requirements/local.txt`, runs `makemigrations --check`, then `pytest --create-db`. It sets throwaway env values in the workflow (no `.env` in CI) and needs no Redis, since tests use the locmem cache.

## Settings and environment

- `manage.py` defaults to `Eshop.settings.local` (= `base.py` + django-silk). `Eshop/settings/production.py` is empty. Pytest uses `Eshop.tests`.
- All configuration comes from a repo-root `.env` (gitignored; copy `.env.example`, which lists every variable with placeholders). `base.py` loads it with `environ.Env.read_env`, and `local.yml` passes the same file to the `django` and `postgres` containers via `env_file` (the entrypoint needs `POSTGRES_*` to wait for the database). Variables already in the process environment win over the file. Compose reads `env_file` only when a container is created, so after editing `.env` run `docker compose -f local.yml up -d`.
- CORS (`django-cors-headers`): browser origins allowed to call `/api/` come from `DJANGO_CORS_ALLOWED_ORIGINS` (comma-separated, default none). `X-Cart-Token` is added to the allowed headers; no credentials/cookies, since auth uses the `Authorization` header. The admin is not exposed cross-origin.



### Avoid Deeply Nested If-Elif Statement

Avoid deeply nested if-elif blocks (3+ levels), Use early returns to flatten the code and improve readability.

```python

# Correct: Early Return
def store(client:str) -> boolean:
    if client.is_active:
        return True
    elif client.sso:
        return True
    elif client.reached_content_limit:
        return False


# Wrong: Deep Nesting
def store(client: str) -> boolean:
    if client.is_active:
        if client.sso:
            if client.reached_content_limit:
                # 3 level deep, Unacceptable
                return True
```




*** Tips for flattening nested code: **
- Use early return to exist the function as soon as possible.
- Extract complex condition into well named boolean variable.
- Consider extracting nested logic into separate private methods
- Check for the most specific/exceptional cases first and return early. 

## Architecture

**Layering — views never touch the ORM.** Each API view declares a `service_class` and delegates:

```
Eshop/urls.py  →  <app>/rest_apis/urls.py  →  <app>/rest_apis/views.py
                                                     ↓ service_class()
                                              <app>/services/*.py   ← all query/business logic, caching, domain exceptions
                                                     ↓
                                              <app>/models/*.py
```

DRF generics are used for pagination/serializer plumbing only — `list()`/`get()` are overridden to call the service, so `get_queryset` is intentionally absent. Serializers shape output; they are not the source of the queryset. When adding an endpoint, follow the `products` app: `rest_apis/{urls,views}.py`, `rest_apis/serializers/`, `services/`, with each package's `__init__.py` re-exporting the public names.

**Model inheritance chain** (`common/models/base.py`): `AbstractBaseModel` → `LogBase` → `BaseModel`. Domain models extend `BaseModel`, which supplies `code` (the public identifier used in URLs instead of pk) and `is_active`, plus `created_at/updated_at/created_by/updated_by` from `LogBase`. `AbstractBaseModel.save()` calls `full_clean()` on every save and runs any classes listed in the model's `validators` attribute — so saves validate, and bulk paths bypass this.

**Error contract.** `rest_utils/exceptions.py` defines an internal `BaseException` hierarchy (`BadRequestException`, `NotFoundException`, `InvalidInputException`) and `custom_exception_handler`, registered as the DRF `EXCEPTION_HANDLER`. Services raise app-specific subclasses from `<app>/exceptions.py`; every error response is normalized to `{"message": ..., "error_code": ..., "errors": [...]}`. The handler reads `default_code`/`default_detail` off the exception — subclasses must set those exact attribute names.

**URL namespacing is unusual.** `API_VERSION_NAMESPACE = "api/v1/"` (with the slash) is used as the actual namespace, and `Eshop/urls.py` nests it over an inner `"api"` namespace. `reverse()` targets therefore look like `reverse("api/v1/:products:product-list")`.

**Auth.** Custom user at `users.User`: `phone_number` (required, unique, Bangladeshi mobile stored as `+8801XXXXXXXXX` — `users/utils/phone.py` normalizes every input) is the `USERNAME_FIELD`; `email` is optional and unique regardless of case. Users log in with phone or email plus password (`users.backends.PhoneOrEmailBackend`, also used by the admin). Endpoints under `/api/v1/users/`: `signup/`, `login/`, `token/refresh/`, `logout/`, `me/`, `password-reset/` (and `confirm/`). simplejwt with `AUTH_HEADER_TYPES: ('JWT',)` — clients send `Authorization: JWT <token>`, not `Bearer`. Access tokens live 15 minutes, refresh tokens 7 days; refresh tokens rotate and logout blacklists them (`token_blacklist` app). Lifetimes and the rotation/blacklist flags come from optional `JWT_ACCESS_TOKEN_LIFETIME_MINUTES`, `JWT_REFRESH_TOKEN_LIFETIME_DAYS`, `JWT_ROTATE_REFRESH_TOKENS`, `JWT_BLACKLIST_AFTER_ROTATION` env vars (those values are the defaults). `is_blocked` users can't log in or refresh, and `users.authentication.JWTAuthentication` rejects their existing tokens (403 `ACCOUNT_BLOCKED`). Login, signup and password reset are throttled per IP; every login attempt, API or dashboard (`UserLoginLog.source`), and each successful reset is written to `UserLoginLog`; `AuthService.check_credentials` holds the rules both logins share.

**Caching.** Redis (`django_redis`) with `IGNORE_EXCEPTIONS: True`, so cache outages degrade silently. `ProductService.get_product_by_code(use_cache=True)` caches whole model instances under `product_cache_key(code)` (`product-{code}`) for 1 hour; a `post_save`/`post_delete` signal on `Product` (`products/signals.py`) deletes the key, so edits show at once (bulk `update()` bypasses it). Product detail still reads its images, options and variants, current `price` (`PriceService.get_product_price`), `catalogs` (`CatalogService.get_product_catalogs`) and stock fields (`StockService.refresh`) fresh on every request.

**Catalogs and media.** Catalogs are flat groups of products (`CatalogProduct` links) and serve only as a filter: `GET /api/v1/catalogs/` lists the active ones (`code`, `name`, `description`, `sort_order`), product detail lists a product's `catalogs`, and the product list filters by `?catalog=`. There is no catalog detail or per-catalog product endpoint. Images are validated by `common.validators.IMAGE_VALIDATORS` (JPG/PNG/WebP, 5 MB) and stored under `MEDIA_ROOT` (`<repo>/media/`, gitignored); Django serves `/media/` only when `DEBUG`. Products have many `ProductImage` rows (saved under `products/<product code>/`); the first by `sort_order` is the main image. The product list, product detail and cart items return `images` (`[{url, alt, option}]` in order, `[]` when none); querysets feeding these prefetch with `rest_utils.fields.product_images_prefetch()` (`rest_utils.fields.product_images`). Uploads happen only in the admin (inline on the product page). Deleting an image row, or its product, deletes the file after commit (`products/signals.py`). Tests write uploads to a temporary `MEDIA_ROOT` (root `conftest.py`); use the `image_file` fixture for a real PNG.

**Product list search.** `GET /api/v1/products/` takes optional `search` (case-insensitive contains on name, short description and code; name matches rank first), `catalog` (comma-separated codes), `min_price`/`max_price`, `options` (`size:m,l;colour:red`, attribute and value codes: any listed value per attribute, all attributes on the same active variant; unknown codes match nothing), `in_stock` (with `options`, the matching variant must be orderable: `StockService.orderable_variant_q()`) and `ordering` (`newest` default, `price`, `-price`, `name`, `rating`). `ProductListQuerySerializer` validates them in the view (bad values fail `INVALID_INPUT`) and `ProductService.get_active_product_list` builds the query. Prices filter and sort in the database through `PriceService.current_price_expression()` (same rule as `get_product_price`), annotated as `current_price` and shown as `price` by `ProductListItemSerializer`; `ProductListSerializer` itself stays price-free, since cart items nest it. Every ordering ends with the id so pages are stable. `GET /api/v1/products/filters/` (same params; `ProductService.get_filter_options`) returns the sidebar: each attribute's values with product counts (one grouped query on the variant/value through table per picked attribute, plus one for the rest; each attribute's counts ignore its own picks; values with no products are left out unless picked) and the price range ignoring the price filter. Its route sits before the product detail route, so no product can use the code `filters`. No search index: fine at this size; trigram or full-text search is the next step if the catalogue grows.

**Wishlist and reviews.** Two apps whose services import only models, so `ProductService` can use their query expressions without an import cycle. `wishlists.WishlistItem` (user, product; unique; 200 max) backs `/api/v1/wishlist/` (logged-in only: GET list via `ProductService.get_active_product_list(saved_by=user)`, POST save and DELETE `<product_code>/`, both safe to repeat; hidden products drop out of the list but stay saved). `reviews.Review` (one per user and product, rating 1-5, optional title/body, `edited_at`, staff `is_hidden`/`hidden_reason`) is written through `PUT`/`DELETE /api/v1/products/<code>/review/` only by users with a delivered order containing the product (`REVIEW_NOT_ALLOWED`); `GET .../reviews/` lists visible ones with the author as "First L.". A review staff hid stays hidden when edited. The product list annotates `average_rating`/`review_count` (subqueries over visible reviews) and `in_wishlist`, and sorts by `?ordering=rating`; product detail reads `rating_breakdown`, `in_wishlist`, `my_review` and `can_review` fresh. In the admin, reviews are read-only apart from hiding (list actions with a reason).

**SMS and password reset.** The `notifications` app sends SMS through a backend class named by `SMS_BACKEND` (`ConsoleSmsBackend` logs to the django container output, the default; test settings use `LocmemSmsBackend`, whose `notifications.backends.outbox` the root `conftest.py` clears per test as the `sms_outbox` fixture; a real provider is one more `BaseSmsBackend` subclass). `SmsService.send` logs every attempt as `notifications.SmsMessage` (read-only admin; secrets such as reset codes masked) and never raises on provider errors. Texts are Bangla with Latin digits; `SHOP_NAME` starts them and `STOREFRONT_URL` (optional) adds the order link to the delivered SMS. `OrderService` queues `OrderNotificationService.status_changed` with `transaction.on_commit` at checkout and on every status change, so rolled-back changes send nothing (tests need `django_capture_on_commit_callbacks(execute=True)` to see them). Password reset (`/api/v1/users/password-reset/` and `.../confirm/`, `users.services.PasswordResetService`): 6-digit code stored only as an HMAC (`users.PasswordResetCode`), 5 minutes, 5 tries, one per 60 s and 5 per hour per number, the same 200 whatever the number (no enumeration), plus the `password_reset` IP throttle. Confirming sets `User.password_changed_at`, blacklists every outstanding refresh token, and `users.authentication.JWTAuthentication` rejects access tokens issued before that time.

**Locations, addresses and delivery.** The `locations` app holds Bangladesh's divisions → districts → areas (`Area.kind` is `upazila`, or `thana` for the metropolitan thanas of Dhaka, Chattogram, Khulna and Rajshahi, whose city cores the upazila list misses). Data migration `locations/0002_seed_bangladesh` loads `locations/data/bd_locations.json` (built from the MIT-licensed nuhil/bangladesh-geocode plus hand-added thanas); later fixes go in a new data migration or the admin, which deactivates instead of deleting. Public, unpaginated lists under `/api/v1/locations/` return active entries only. Each user has at most one saved address (`users.Address`, one-to-one; `/api/v1/users/me/address/` GET/PUT/DELETE); clients send only the `area` code. Checkout (`POST /api/v1/orders/`) uses the saved address unless the body has a new `address`, which `save_as_default` also saves; with neither it fails `ADDRESS_REQUIRED`. Delivery options are `orders.DeliveryOption` rows (admin-edited, deactivated rather than deleted; `districts` empty = every district; ordered by `sort_order`, the first available being the default). `DeliveryService` picks them: `GET /api/v1/orders/delivery-options/?area=<code>` lists those serving the area's district, and checkout takes an optional `delivery_option` code (default option otherwise; one that doesn't serve the address fails `DELIVERY_OPTION_NOT_AVAILABLE`, whose `errors` list the options that do, in the delivery-options shape). The order copies the address (English and Bengali location names), the option's code and name, and its charge into its own fields; `total` = `subtotal` + `delivery_charge`. The cart's `delivery_charge` is only an estimate (the default option serving every district). Payment is `payment_method` (only `cash_on_delivery` for now) and `payment_status`/`paid_at`: moving a COD order to delivered marks it paid.

**Order status.** Steps only go forward (`orders.constants.STATUS_TRANSITIONS`): pending → confirmed → shipped → delivered, or pending/confirmed → cancelled; delivered and cancelled are final. Every change goes through `OrderService.change_status` (staff) or `cancel_order` (customer, pending only; refusing with `ORDER_NOT_CANCELLABLE`, `errors: {"status": ...}`), which lock the order and write an `orders.OrderStatusChange` row (status, note, `changed_by`); checkout writes the first `pending` row. Cancelling stores the staff reason in `cancellation_reason` and returns stock; shipping can store `courier_name`/`tracking_number`. In the admin, status is read-only on the order page and changes only through the list actions (Confirm, Mark shipped, Mark delivered, Cancel), which skip orders that can't make the step and report them; the action bar carries courier, tracking number (one order only) and cancel reason. Order detail returns `timeline` (`[{status, at}]` from the history) and `can_cancel`.

**Variants.** Every product is sold as `products.ProductVariant`s (extends `BaseModel`; `code` unique). A product without attributes has one default variant (`is_default`, no attribute values, code = the product's code, created and kept in step by `Product.save`), so simple products keep their old cart URLs and `product_code` adds. Attributes are shop-wide: `Attribute` (Size, Colour, Storage; `sort_order` orders them on every product; `code` slug, unique) with `AttributeValue`s (shared values with their own order, an optional hex `swatch` and a `code` slug unique per attribute; a blank code is filled from the name on save, numbered on a clash), edited on the admin's Attributes page; a value used by a product can't be deleted there. A product picks up to 3 attributes and the values it offers through `ProductAttribute` (product, attribute, `values` M2M; attribute PROTECT). A variant holds one offered value per attribute (`attribute_values` M2M) and a stored `name` ("M / Red"). `products.services.VariantService.sync(product)` (run by the product admin after saving) creates a stock-0 variant for every offered combination without one (codes `<product>-<value>-<value>`), deactivates the default variant and variants whose values aren't all offered while attributes exist (reactivates the default when they're gone), and refreshes names; combinations staff deactivated stay off. Variants are deactivated, never deleted. Price, `track_stock`, `pre_order`, wishlist and reviews stay per product. `CartItem` and `StockMovement` hold `variant` plus its `product` (`CartItem.save` sets it from the variant); `OrderItem` snapshots `variant_code`/`variant_name`. Cart adds take `variant_code`, or `product_code` only for a product without options (`VARIANT_REQUIRED`; unknown code `VARIANT_NOT_FOUND`); item URLs take the variant code. Product detail lists `options` (the API name for the product's attributes: `[{name, values, swatches}]`) and active `variants` (each with `in_stock`/`stock_left`), read fresh; the list adds `has_variants`. `ProductImage.attribute_value` tags an image to one offered value (`images[].option`); use `rest_utils.fields.product_images_prefetch()` where images are prefetched. Admin inlines on the product page: attributes (attribute + offered values; at most 100 combinations), variants (no add/delete), change stock (variant picker), images (value picker), history. Migration `products/0006_default_variants` gave each existing product its default variant with the product's stock and linked existing cart items, movements and order lines.

**Stock.** `Product.track_stock` (off = unlimited, for all its variants) and `ProductVariant.stock`, which only `inventory.services.StockService` changes: it locks the variant row and writes an `inventory.StockMovement` (`variant`, `product`, `change`, `stock_after`, reason `restock`/`adjustment`/`sale`/`cancellation`, optional `order`, `created_by`) for every change; never set `stock` directly. Orderable quantity (`orderable_quantity(variant)`): unlimited when untracked or `pre_order` (pre-order stock may go negative = units owed), else `max(stock, 0)`. A product's `in_stock`/`stock_left` use `total_stock` (positive stock over active variants: `StockService.total_stock_expression()`, annotated on the product list and set by `refresh` on detail; NULL when no variant is active, which counts as out of stock even for untracked products). The cart refuses quantities above a variant's (`INSUFFICIENT_STOCK`, `errors: {product_code, product_name, variant_code, variant_name, available}`; checkout's is a list of those, one per short line) and flags items whose stock fell (`available_quantity`; out of stock or inactive variant = `available: false`). Checkout locks the variants in pk order (`StockService.reserve`) and writes `sale` movements in its transaction; cancelling (customer API or staff in the admin, after which status is read-only) runs `return_for_order`, which returns only what is outstanding per variant, so it is safe to repeat. `stock_left` counts only at or below `inventory.StockSettings.low_stock_threshold` (one admin-edited row). Factories create untracked products; pass `track_stock=True, stock=n` to set the default variant's stock (`products.tests.factories.default_variant(product)` reads it).

**Staff dashboard.** The `dashboard` app serves `/dashboard/`: Django templates plus htmx (`dashboard/static/dashboard/js/htmx.min.js`, vendored 2.0.11; no JS build, one hand-written `dashboard.css`, a small `dashboard.js` for dialogs, the option combination count and failed requests). It uses Django sessions (the admin's), not JWT. Every view uses `dashboard.mixins.StaffRequiredMixin`: active, unblocked `is_staff` users only, checked per request (a blocked user's session is ended, also when the login backend already treats it as anonymous); htmx requests get `HX-Redirect` instead of a 302; pages render in `DASHBOARD_TIME_ZONE` (default `Asia/Dhaka`; the API stays UTC). The login page (`dashboard.views.auth`) calls `AuthService.check_credentials(..., source=LoginSource.DASHBOARD, staff_only=True)` (non-staff: `NOT_STAFF` after the right password), allows 5 tries a minute per IP (`dashboard.services.LoginLimiter`, in the cache), lasts 12 hours and follows `next` only to dashboard pages. Views follow the layering: reads go through `dashboard.services.*Queries` (products, catalogs, orders, stock, customers, reviews), writes through `products.services.ProductEditService` (product fields, options with `validate_options`, variant on/off, images), `AttributeService`, `StockService.record` (rules in `StockService.manual_change_error`), `PriceService.add_price`/`deactivate_price` and `CatalogService.set_product_catalogs`; the product admin uses the same option and stock rules. The product page (`/dashboard/products/<code>/`) has four sections (details, options/variants/stock, images, price windows), each posting to its own URL: htmx gets the section re-rendered (details and prices also send the page header out of band, `hx-swap-oob`), a plain post gets a redirect or the full page with errors. A product's code is set on create only and may not be `new` or `filters` or clash with a variant code. Products, variants and prices are deactivated, never deleted; images can be. Other sections: catalogs (`CatalogService.create_catalog`/`update_catalog`/`add_product`/`remove_product`; code set on create only), orders (list, then the order page whose Confirm/Ship/Deliver/Cancel dialogs call `OrderService.change_status`; cancel needs a reason), stock (`/dashboard/stock/`: tracked variants lowest first, the same stock dialog, `StockService.set_low_stock_threshold`, and the movement log), customers (non-staff accounts; `UserService.set_blocked` refuses staff) and reviews (`ReviewService.set_hidden`, swapping one row). Lists are 20 per page through the shared `includes/pagination.html`. `base.html` links the CSS and JS with `?v=N`: bump it when either changes, or browsers keep the old file. Delivery options, staff accounts and the SMS log stay in the Django admin.

## Known-broken spots (verify before building on them)

These are pre-existing and match the WIP state at HEAD; don't assume they work.

- `common/bases/__init__.py` imports `from .services import BaseModelService`, but the file is `common/bases/service.py`. Importing `common.bases` raises `ModuleNotFoundError`; nothing currently imports it, and no service actually extends `BaseModelService`.
