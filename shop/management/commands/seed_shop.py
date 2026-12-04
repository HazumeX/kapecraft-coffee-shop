from decimal import Decimal
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from shop.models import Coffee, Order, OrderItem, UserProfile

User = get_user_model()

COFFEES = [
    {
        'name': 'Cappuccino',
        'slug': 'cappuccino',
        'subtitle': 'With Oat Milk',
        'category': Coffee.CATEGORY_HOT,
        'description': (
            'A classic Italian espresso-based beverage composed of equal parts '
            'rich double espresso, velvety steamed oat milk, and micro-foam.'
        ),
        'base_price': Decimal('89.00'),
        'rating': Decimal('4.8'),
        'image_path': 'shop/images/cappuccino.jpg',
        'stock_quantity': 24,
        'low_stock_threshold': 5,
        'sort_order': 1,
    },
    {
        'name': 'Espresso',
        'slug': 'espresso',
        'subtitle': 'Rich Double Shot',
        'category': Coffee.CATEGORY_HOT,
        'description': (
            'Full-bodied single-origin Arabica pulled under 9 bars of pressure '
            'for a deep caramelized crema and bold cocoa finish.'
        ),
        'base_price': Decimal('99.00'),
        'rating': Decimal('4.6'),
        'image_path': 'shop/images/espresso.jpg',
        'stock_quantity': 18,
        'low_stock_threshold': 5,
        'sort_order': 2,
    },
    {
        'name': 'Latte',
        'slug': 'latte',
        'subtitle': 'Silky Steamed Milk',
        'category': Coffee.CATEGORY_HOT,
        'description': (
            'Smooth house espresso gently folded into creamy steamed milk and '
            'finished with delicate rosetta latte art.'
        ),
        'base_price': Decimal('95.00'),
        'rating': Decimal('4.7'),
        'image_path': 'shop/images/latte.jpg',
        'stock_quantity': 20,
        'low_stock_threshold': 5,
        'sort_order': 3,
    },
    {
        'name': 'Americano',
        'slug': 'americano',
        'subtitle': 'Smooth Hot Black',
        'category': Coffee.CATEGORY_HOT,
        'description': (
            'Freshly pulled espresso topped with hot filtered water for a '
            'clean, aromatic cup with toasted hazelnut notes.'
        ),
        'base_price': Decimal('85.00'),
        'rating': Decimal('4.5'),
        'image_path': 'shop/images/americano.jpg',
        'stock_quantity': 15,
        'low_stock_threshold': 5,
        'sort_order': 4,
    },
    {
        'name': 'Iced Latte',
        'slug': 'iced-latte',
        'subtitle': 'Chilled Oat Blend',
        'category': Coffee.CATEGORY_ICED,
        'description': (
            'Double espresso poured over crystal ice and chilled oat milk for '
            'a crisp, balanced afternoon pick-me-up.'
        ),
        'base_price': Decimal('105.00'),
        'rating': Decimal('4.8'),
        'image_path': 'shop/images/latte.jpg',
        'stock_quantity': 12,
        'low_stock_threshold': 5,
        'sort_order': 5,
    },
    {
        'name': 'Iced Americano',
        'slug': 'iced-americano',
        'subtitle': 'Crisp Cold Pour',
        'category': Coffee.CATEGORY_ICED,
        'description': (
            'Bright, refreshing chilled espresso over ice with crisp citrus '
            'and dark chocolate undertones.'
        ),
        'base_price': Decimal('90.00'),
        'rating': Decimal('4.6'),
        'image_path': 'shop/images/americano.jpg',
        'stock_quantity': 4,
        'low_stock_threshold': 5,
        'sort_order': 6,
    },
]


class Command(BaseCommand):
    help = 'Seed the coffee catalog, shop owner, staff, and demo customer accounts.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--sample-orders',
            action='store_true',
            help='Also create sample orders if no orders exist yet.',
        )

    def handle(self, *args, **options):
        # 1. Shop Owner
        owner, owner_created = User.objects.get_or_create(
            username='owner',
            defaults={
                'first_name': 'KapeCraft',
                'last_name': 'Owner',
                'email': 'owner@kapecraft.ph',
                'is_staff': True,
                'is_superuser': True,
            },
        )
        if owner_created:
            owner.set_password('owner123')
            owner.save()
        UserProfile.objects.update_or_create(
            user=owner,
            defaults={
                'role': UserProfile.ROLE_OWNER,
                'default_address': 'Purok 2, Lanao, Kidapawan City',
                'phone': '0917-555-0100',
            },
        )

        # 2. Staff / Barista
        staff, staff_created = User.objects.get_or_create(
            username='barista',
            defaults={
                'first_name': 'Ana',
                'last_name': 'Barista',
                'email': 'barista@kapecraft.ph',
                'is_staff': True,
            },
        )
        if staff_created:
            staff.set_password('barista123')
            staff.save()
        UserProfile.objects.update_or_create(
            user=staff,
            defaults={
                'role': UserProfile.ROLE_STAFF,
                'default_address': 'Kidapawan City Proper',
                'phone': '0917-555-0144',
                'created_by': owner,
            },
        )

        # 3. Demo Customer
        customer, cust_created = User.objects.get_or_create(
            username='christian',
            defaults={
                'first_name': 'Christian',
                'last_name': 'Mosquera',
                'email': 'christian@kapecraft.ph',
            },
        )
        if cust_created:
            customer.set_password('coffee123')
            customer.save()
        UserProfile.objects.update_or_create(
            user=customer,
            defaults={
                'role': UserProfile.ROLE_CUSTOMER,
                'default_address': 'Purok 2, Lanao, Kidapawan City',
                'phone': '0917-555-0189',
            },
        )

        # 4. Coffee catalog owned by Shop Owner
        for data in COFFEES:
            defaults = {**data, 'created_by': owner}
            Coffee.objects.update_or_create(slug=data['slug'], defaults=defaults)

        # 5. Optional sample orders for Sales dashboard preview
        if options['sample_orders'] and not Order.objects.exists():
            cap = Coffee.objects.get(slug='cappuccino')
            lat = Coffee.objects.get(slug='latte')
            esp = Coffee.objects.get(slug='espresso')

            o1 = Order.objects.create(
                user=customer,
                customer_name='Christian Mosquera',
                delivery_address='Purok 2, Lanao, Kidapawan City',
                payment_method=Order.PAYMENT_GCASH,
                payment_reference='GCash •••• 0189',
                subtotal=Decimal('208.00'),
                shipping_fee=Decimal('0.00'),
                total=Decimal('208.00'),
                status=Order.STATUS_COMPLETED,
            )
            OrderItem.objects.create(
                order=o1,
                coffee=cap,
                coffee_name=cap.name,
                size='M',
                quantity=2,
                unit_price=Decimal('104.00'),
                line_total=Decimal('208.00'),
            )

            o2 = Order.objects.create(
                user=customer,
                customer_name='Christian Mosquera',
                delivery_address='Purok 2, Lanao, Kidapawan City',
                payment_method=Order.PAYMENT_CARD,
                payment_reference='Card •••• 4242',
                subtotal=Decimal('194.00'),
                shipping_fee=Decimal('0.00'),
                total=Decimal('194.00'),
                status=Order.STATUS_PREPARING,
            )
            OrderItem.objects.create(
                order=o2,
                coffee=lat,
                coffee_name=lat.name,
                size='S',
                quantity=1,
                unit_price=Decimal('95.00'),
                line_total=Decimal('95.00'),
            )
            OrderItem.objects.create(
                order=o2,
                coffee=esp,
                coffee_name=esp.name,
                size='S',
                quantity=1,
                unit_price=Decimal('99.00'),
                line_total=Decimal('99.00'),
            )

        self.stdout.write(
            self.style.SUCCESS(
                'Seeded 6 coffees + Owner (owner/owner123), Staff (barista/barista123), Customer (christian/coffee123).'
            )
        )
