import secrets
from decimal import Decimal
from django.conf import settings
from django.db import models
from django.templatetags.static import static
from django.utils import timezone


class Coffee(models.Model):
    CATEGORY_HOT = 'hot'
    CATEGORY_ICED = 'iced'
    CATEGORY_CHOICES = [
        (CATEGORY_HOT, 'Hot Coffees'),
        (CATEGORY_ICED, 'Iced Coffees'),
    ]

    PRESET_IMAGES = [
        ('shop/images/cappuccino.jpg', 'Cappuccino Photo'),
        ('shop/images/espresso.jpg', 'Espresso Photo'),
        ('shop/images/latte.jpg', 'Latte Photo'),
        ('shop/images/americano.jpg', 'Americano Photo'),
    ]

    SIZE_UPCHARGES = {
        'S': Decimal('0.00'),
        'M': Decimal('15.00'),
        'L': Decimal('30.00'),
    }

    name = models.CharField(max_length=100)
    slug = models.SlugField(unique=True)
    subtitle = models.CharField(max_length=120)
    category = models.CharField(max_length=20, choices=CATEGORY_CHOICES, default=CATEGORY_HOT)
    description = models.TextField()
    base_price = models.DecimalField(max_digits=7, decimal_places=2)
    rating = models.DecimalField(max_digits=2, decimal_places=1, default=Decimal('4.5'))
    image_path = models.CharField(max_length=200, default='shop/images/cappuccino.jpg')
    image = models.ImageField(upload_to='products/', blank=True, null=True)
    stock_quantity = models.PositiveIntegerField(default=25)
    low_stock_threshold = models.PositiveIntegerField(default=5)
    is_available = models.BooleanField(default=True)
    sort_order = models.PositiveIntegerField(default=0)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='owned_coffees',
    )

    class Meta:
        ordering = ['sort_order', 'name']

    def __str__(self):
        return f'{self.name} (₱{self.base_price:.0f})'

    def price_for_size(self, size: str) -> Decimal:
        upcharge = self.SIZE_UPCHARGES.get(size, Decimal('0.00'))
        return self.base_price + upcharge

    @property
    def display_image_url(self) -> str:
        if self.image:
            return self.image.url
        return static(self.image_path)

    @property
    def is_out_of_stock(self) -> bool:
        return self.stock_quantity == 0

    @property
    def is_low_stock(self) -> bool:
        return 0 < self.stock_quantity <= self.low_stock_threshold


class UserProfile(models.Model):
    ROLE_OWNER = 'owner'
    ROLE_STAFF = 'staff'
    ROLE_CUSTOMER = 'customer'
    ROLE_CHOICES = [
        (ROLE_OWNER, 'Owner'),
        (ROLE_STAFF, 'Staff'),
        (ROLE_CUSTOMER, 'Customer'),
    ]

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='profile',
    )
    role = models.CharField(max_length=20, choices=ROLE_CHOICES, default=ROLE_CUSTOMER)
    avatar = models.ImageField(upload_to='avatars/', blank=True, null=True)
    default_address = models.CharField(
        max_length=255,
        default='Purok 2, Lanao, Kidapawan City',
    )
    phone = models.CharField(max_length=30, blank=True, default='')
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='created_accounts',
    )

    def __str__(self):
        return f'Profile({self.user.username} - {self.get_role_display()})'

    @property
    def avatar_url(self) -> str:
        return self.avatar.url if self.avatar else ''

    @property
    def is_owner(self) -> bool:
        return self.role == self.ROLE_OWNER or self.user.is_superuser

    @property
    def is_admin_access(self) -> bool:
        return self.role in (self.ROLE_OWNER, self.ROLE_STAFF) or self.user.is_staff or self.user.is_superuser


class Order(models.Model):
    PAYMENT_CARD = 'card'
    PAYMENT_GCASH = 'gcash'
    PAYMENT_COD = 'cod'
    PAYMENT_CHOICES = [
        (PAYMENT_CARD, 'Debit / Credit Card'),
        (PAYMENT_GCASH, 'GCash'),
        (PAYMENT_COD, 'Cash on Delivery'),
    ]

    STATUS_PLACED = 'placed'
    STATUS_PREPARING = 'preparing'
    STATUS_DELIVERING = 'delivering'
    STATUS_COMPLETED = 'completed'
    STATUS_CHOICES = [
        (STATUS_PLACED, 'Order Placed'),
        (STATUS_PREPARING, 'Brewing'),
        (STATUS_DELIVERING, 'Out for Delivery'),
        (STATUS_COMPLETED, 'Delivered'),
    ]

    order_number = models.CharField(max_length=24, unique=True, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='orders',
    )
    customer_name = models.CharField(max_length=120, default='Guest')
    delivery_address = models.CharField(max_length=255)
    payment_method = models.CharField(max_length=20, choices=PAYMENT_CHOICES, default=PAYMENT_CARD)
    payment_reference = models.CharField(max_length=120, blank=True, default='')
    subtotal = models.DecimalField(max_digits=8, decimal_places=2)
    shipping_fee = models.DecimalField(max_digits=7, decimal_places=2, default=Decimal('0.00'))
    total = models.DecimalField(max_digits=8, decimal_places=2)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_PLACED)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def save(self, *args, **kwargs):
        if not self.order_number:
            stamp = timezone.localtime().strftime('%y%m%d')
            token = secrets.token_hex(2).upper()
            self.order_number = f'KC-{stamp}-{token}'
        super().save(*args, **kwargs)

    def __str__(self):
        return f'{self.order_number} — ₱{self.total:.0f}'


class OrderItem(models.Model):
    SIZE_CHOICES = [
        ('S', 'Small'),
        ('M', 'Medium'),
        ('L', 'Large'),
    ]

    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name='items')
    coffee = models.ForeignKey(Coffee, on_delete=models.SET_NULL, null=True, blank=True)
    coffee_name = models.CharField(max_length=100, blank=True, default='')
    size = models.CharField(max_length=2, choices=SIZE_CHOICES, default='S')
    quantity = models.PositiveIntegerField(default=1)
    unit_price = models.DecimalField(max_digits=7, decimal_places=2)
    line_total = models.DecimalField(max_digits=8, decimal_places=2)

    def save(self, *args, **kwargs):
        if self.coffee and not self.coffee_name:
            self.coffee_name = self.coffee.name
        super().save(*args, **kwargs)

    @property
    def display_name(self) -> str:
        return self.coffee.name if self.coffee else (self.coffee_name or 'Removed Item')

    def __str__(self):
        return f'{self.quantity}x {self.display_name} ({self.size})'
