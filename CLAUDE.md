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

`--reuse-db` is on by default (`pytest.ini`); pass `--create-db` after model changes. Test settings (`Eshop/tests.py`) extend `base.py` with a locmem cache; a root `conftest.py` clears the cache around every test. Model factories live in `<app>/tests/factories.py` and are registered as fixtures (e.g. `product_factory`) via `pytest_factoryboy.register` in `<app>/tests/conftest.py`. No linter or type checker is wired up — mypy and tox are in `requirements/base.txt` but unconfigured, and the flake8 step in `.github/workflows` is commented out. CI only installs `requirements/local.txt`.

## Settings and environment

- `manage.py` defaults to `Eshop.settings.local` (= `base.py` + django-silk). `Eshop/settings/production.py` is empty. Pytest uses `Eshop.tests`.
- `environ.Env.read_env(...)` is **commented out** in `base.py`, so every `env("...")` call reads the real process environment. Docker injects it via `env_file` (`.envs/.local/.django`, `.envs/.local/.postgres`). Running `manage.py` outside the container requires exporting `DJANGO_SECRET_KEY`, `DEBUG`, `DJANGO_ALLOWED_HOSTS`, and `POSTGRES_*` by hand.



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

**Auth.** Custom user at `users.User` (email as `USERNAME_FIELD`, no username). simplejwt with `AUTH_HEADER_TYPES: ('JWT',)` — clients send `Authorization: JWT <token>`, not `Bearer`. Access tokens live 5 minutes.

**Caching.** Redis (`django_redis`) with `IGNORE_EXCEPTIONS: True`, so cache outages degrade silently. `ProductService.get_product_by_code(use_cache=True)` caches whole model instances under `product-{code}` for 1 hour and never invalidates on write — updating a product leaves stale reads until expiry.

## Known-broken spots (verify before building on them)

These are pre-existing and match the WIP state at HEAD; don't assume they work.

- `common/bases/__init__.py` imports `from .services import BaseModelService`, but the file is `common/bases/service.py`. Importing `common.bases` raises `ModuleNotFoundError`; nothing currently imports it, and no service actually extends `BaseModelService`.
- `orders` is an empty scaffold (no models, views, or URLs) and `users/rest_apis/urls.py` has an empty `urlpatterns`, so the user/order features the README advertises are not implemented. The only live endpoints are product list and product details.
