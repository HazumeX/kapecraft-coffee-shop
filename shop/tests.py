from decimal import Decimal
from io import BytesIO

from PIL import Image
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from .models import Coffee, Order, UserProfile

User = get_user_model()


def _make_test_image(name='avatar.png'):
    buf = BytesIO()
    img = Image.new('RGB', (64, 64), color=(110, 62, 40))
    img.save(buf, format='PNG')
    return SimpleUploadedFile(name, buf.getvalue(), content_type='image/png')


class CoffeeShopFlowTests(TestCase):
    def setUp(self):
        call_command('seed_shop')
        self.cappuccino = Coffee.objects.get(slug='cappuccino')
        self.espresso = Coffee.objects.get(slug='espresso')

    def test_welcome_has_no_guest_login_and_menu_requires_auth(self):
        resp = self.client.get(reverse('shop:welcome'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Find the best coffee for you')
        self.assertNotContains(resp, 'Browse Menu as Guest')

        # Unauthenticated visitors are redirected to login
        menu_redirect = self.client.get(reverse('shop:menu'))
        self.assertRedirects(menu_redirect, f"{reverse('shop:login')}?next={reverse('shop:menu')}")

        # Authenticated users see menu
        self.client.login(username='christian', password='coffee123')
        menu = self.client.get(reverse('shop:menu'))
        self.assertEqual(menu.status_code, 200)
        self.assertContains(menu, 'Cappuccino')
        self.assertContains(menu, 'Espresso')
        self.assertContains(menu, 'Latte')
        self.assertContains(menu, 'Americano')

    def test_search_and_category_filter(self):
        self.client.login(username='christian', password='coffee123')

        hot = self.client.get(reverse('shop:menu') + '?category=hot')
        self.assertContains(hot, 'Cappuccino')
        self.assertNotContains(hot, 'Iced Latte')

        iced = self.client.get(reverse('shop:menu') + '?category=iced')
        self.assertContains(iced, 'Iced Latte')
        self.assertNotContains(iced, 'Espresso')

        search = self.client.get(reverse('shop:menu') + '?q=oat')
        self.assertContains(search, 'Cappuccino')
        self.assertNotContains(search, 'Americano')

    def test_signup_login_and_logout(self):
        resp = self.client.post(
            reverse('shop:signup'),
            {'name': 'Maria Santos', 'email': 'maria@example.com', 'password': 'secret123'},
            follow=True,
        )
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Hi Maria,')

        self.client.post(reverse('shop:logout'))
        login_resp = self.client.post(
            reverse('shop:login'),
            {'username': 'maria@example.com', 'password': 'secret123'},
            follow=True,
        )
        self.assertEqual(login_resp.status_code, 200)
        self.assertContains(login_resp, 'Hi Maria,')

    def test_customer_edit_account_and_profile_picture(self):
        self.client.login(username='christian', password='coffee123')
        avatar_file = _make_test_image('christian_test_avatar.png')

        resp = self.client.post(
            reverse('shop:profile'),
            {
                'first_name': 'Chris',
                'last_name': 'M.',
                'username': 'christian',
                'email': 'chris.updated@kapecraft.ph',
                'default_address': 'Purok 5, Kidapawan City',
                'phone': '0918-111-2222',
                'avatar': avatar_file,
            },
            follow=True,
        )
        self.assertEqual(resp.status_code, 200)
        user = User.objects.get(username='christian')
        self.assertEqual(user.first_name, 'Chris')
        self.assertEqual(user.email, 'chris.updated@kapecraft.ph')
        self.assertTrue(bool(user.profile.avatar))
        self.assertEqual(user.profile.default_address, 'Purok 5, Kidapawan City')

        menu = self.client.get(reverse('shop:menu'))
        self.assertContains(menu, user.profile.avatar_url)

        # Clean up uploaded test file
        user.profile.avatar.delete(save=False)

    def test_full_checkout_flow_deducts_stock_and_enforces_order_ownership(self):
        initial_stock = self.cappuccino.stock_quantity
        self.client.login(username='christian', password='coffee123')

        add_resp = self.client.post(
            reverse('shop:cart_add', args=[self.cappuccino.slug]),
            {'size': 'M', 'quantity': '2', 'action': 'order_now'},
        )
        self.assertRedirects(add_resp, reverse('shop:review_order'))

        self.client.post(
            reverse('shop:review_order'),
            {'delivery_address': 'Purok 2, Lanao, Kidapawan City', 'proceed': '1'},
        )

        good_pay = self.client.post(
            reverse('shop:payment'),
            {'payment_method': 'gcash', 'gcash_number': '09171234567'},
            follow=True,
        )
        self.assertEqual(good_pay.status_code, 200)
        self.assertEqual(Order.objects.count(), 1)
        order = Order.objects.first()
        self.assertEqual(order.total, Decimal('208.00'))

        self.cappuccino.refresh_from_db()
        self.assertEqual(self.cappuccino.stock_quantity, initial_stock - 2)

        other = User.objects.create_user(username='other', password='password123')
        UserProfile.objects.create(user=other, role=UserProfile.ROLE_CUSTOMER)
        self.client.login(username='other', password='password123')
        blocked = self.client.get(reverse('shop:order_confirmation', args=[order.order_number]))
        self.assertRedirects(blocked, reverse('shop:orders'))


class AdminDashboardAndOwnershipTests(TestCase):
    def setUp(self):
        call_command('seed_shop')

    def test_customer_cannot_access_admin_dashboard(self):
        self.client.login(username='christian', password='coffee123')
        resp = self.client.get(reverse('shop:dashboard_sales'))
        self.assertRedirects(resp, reverse('shop:menu'))

    def test_owner_product_crud_and_inventory_adjustments(self):
        self.client.login(username='owner', password='owner123')

        create_resp = self.client.post(
            reverse('shop:dashboard_product_create'),
            {
                'name': 'Caramel Macchiato',
                'subtitle': 'Sweet Caramel Drizzle',
                'category': 'hot',
                'base_price': '115',
                'rating': '4.9',
                'stock_quantity': '12',
                'low_stock_threshold': '4',
                'description': 'Velvety espresso layered with caramel.',
                'image_path': 'shop/images/latte.jpg',
                'is_available': 'on',
            },
        )
        self.assertRedirects(create_resp, reverse('shop:dashboard_inventory'))
        prod = Coffee.objects.get(name='Caramel Macchiato')
        self.assertEqual(prod.created_by.username, 'owner')
        self.assertEqual(prod.stock_quantity, 12)

        self.client.post(
            reverse('shop:dashboard_stock_adjust', args=[prod.id]),
            {'delta': '10'},
        )
        prod.refresh_from_db()
        self.assertEqual(prod.stock_quantity, 22)

        self.client.post(
            reverse('shop:dashboard_product_edit', args=[prod.id]),
            {
                'name': 'Caramel Macchiato Deluxe',
                'subtitle': 'Extra Caramel',
                'category': 'iced',
                'base_price': '125',
                'rating': '4.9',
                'stock_quantity': '30',
                'low_stock_threshold': '5',
                'description': 'Chilled caramel espresso.',
                'image_path': 'shop/images/latte.jpg',
                'is_available': 'on',
            },
        )
        prod.refresh_from_db()
        self.assertEqual(prod.name, 'Caramel Macchiato Deluxe')
        self.assertEqual(prod.base_price, Decimal('125.00'))

        self.client.post(reverse('shop:dashboard_product_delete', args=[prod.id]))
        self.assertFalse(Coffee.objects.filter(id=prod.id).exists())

    def test_account_creation_and_ownership_protection(self):
        owner = User.objects.get(username='owner')

        self.client.login(username='barista', password='barista123')
        self.client.post(
            reverse('shop:dashboard_accounts'),
            {
                'name': 'New Staff Attempt',
                'username': 'trystaff',
                'email': 'try@kapecraft.ph',
                'password': 'password123',
                'role': 'staff',
            },
        )
        self.assertFalse(User.objects.filter(username='trystaff').exists())

        self.client.post(
            reverse('shop:dashboard_account_action', args=[owner.id]),
            {'action': 'delete'},
        )
        self.assertTrue(User.objects.filter(username='owner').exists())

        self.client.login(username='owner', password='owner123')
        self.client.post(
            reverse('shop:dashboard_accounts'),
            {
                'name': 'Marco Manager',
                'username': 'marco',
                'email': 'marco@kapecraft.ph',
                'password': 'password123',
                'role': 'staff',
            },
        )
        marco = User.objects.get(username='marco')
        self.assertEqual(marco.profile.role, UserProfile.ROLE_STAFF)
        self.assertEqual(marco.profile.created_by, owner)

        self.client.post(
            reverse('shop:dashboard_account_action', args=[marco.id]),
            {'action': 'transfer_ownership'},
        )
        marco.refresh_from_db()
        owner.refresh_from_db()
        self.assertEqual(marco.profile.role, UserProfile.ROLE_OWNER)
        self.assertEqual(owner.profile.role, UserProfile.ROLE_STAFF)
