from django.core.management.base import BaseCommand

from carts.services import CART_EXPIRY_DAYS, CartService


class Command(BaseCommand):
    help = f"Delete guest carts untouched for {CART_EXPIRY_DAYS} days."

    def handle(self, *args, **options):
        count = CartService().delete_expired_guest_carts()
        self.stdout.write(self.style.SUCCESS(f"Deleted {count} expired guest cart(s)."))
