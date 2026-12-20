from django.apps import AppConfig


class CatalogsConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'catalogs'

    def ready(self):
        from catalogs import signals  # noqa: F401  (connects the image file cleanup)
