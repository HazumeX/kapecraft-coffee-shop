from decimal import Decimal, InvalidOperation
from functools import wraps
import re

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.db.models import Count, F, Q, Sum, Value
from django.db.models.functions import Coalesce, NullIf
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.text import slugify
from django.views.decorators.http import require_POST

from .models import Coffee, Order, OrderItem, UserProfile

User = get_user_model()


def _get_profile(user):
    profile, _ = UserProfile.objects.get_or_create(user=user)
    if user.is_superuser and profile.role != UserProfile.ROLE_OWNER:
        profile.role = UserProfile.ROLE_OWNER
        profile.save(update_fields=['role'])
    return profile


def admin_access_required(view_func):
    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        if not request.user.is_authenticated:
            messages.info(request, 'Please log in with an Owner or Staff account to access the Admin Dashboard.')
            return redirect(f"/login/?next={request.path}")
        profile = _get_profile(request.user)
        if not profile.is_admin_access:
            messages.error(request, 'You do not have permission to access the Admin Dashboard.')
            return redirect('shop:menu')
        return view_func(request, *args, **kwargs)
    return _wrapped


def _unique_slug(name: str, exclude_id=None) -> str:
    base = slugify(name) or 'coffee'
    slug = base
    n = 1
    qs = Coffee.objects.all()
    if exclude_id:
        qs = qs.exclude(id=exclude_id)
    while qs.filter(slug=slug).exists():
        slug = f'{base}-{n}'
        n += 1
    return slug


@admin_access_required
def dashboard_sales_view(request):
    status_filter = request.GET.get('status', '').strip()
    orders_qs = Order.objects.prefetch_related('items__coffee')
    if status_filter in dict(Order.STATUS_CHOICES):
        orders_qs = orders_qs.filter(status=status_filter)

    totals = Order.objects.aggregate(
        revenue=Sum('total'),
        order_count=Count('id'),
    )
    total_revenue = totals['revenue'] or Decimal('0.00')
    total_orders = totals['order_count'] or 0
    avg_order = (total_revenue / total_orders) if total_orders else Decimal('0.00')

    total_cups = OrderItem.objects.aggregate(cups=Sum('quantity'))['cups'] or 0
    low_stock_count = Coffee.objects.filter(stock_quantity__lte=F('low_stock_threshold')).count()

    top_products = (
        OrderItem.objects.annotate(
            resolved_name=Coalesce(NullIf('coffee_name', Value('')), 'coffee__name', Value('Removed Item'))
        )
        .values('resolved_name')
        .annotate(qty=Sum('quantity'), revenue=Sum('line_total'))
        .order_by('-revenue')[:5]
    )
    max_rev = max((p['revenue'] for p in top_products), default=Decimal('1'))
    for p in top_products:
        p['coffee_name'] = p['resolved_name']
        p['pct'] = int((p['revenue'] / max_rev) * 100) if max_rev else 0

    payment_breakdown = (
        Order.objects.values('payment_method')
        .annotate(count=Count('id'), revenue=Sum('total'))
        .order_by('-revenue')
    )
    pay_labels = dict(Order.PAYMENT_CHOICES)
    for row in payment_breakdown:
        row['label'] = pay_labels.get(row['payment_method'], row['payment_method'])

    return render(
        request,
        'shop/admin_sales.html',
        {
            'active_admin_tab': 'sales',
            'total_revenue': total_revenue,
            'total_orders': total_orders,
            'avg_order': avg_order,
            'total_cups': total_cups,
            'low_stock_count': low_stock_count,
            'top_products': top_products,
            'payment_breakdown': payment_breakdown,
            'orders': orders_qs[:25],
            'status_choices': Order.STATUS_CHOICES,
            'status_filter': status_filter,
        },
    )


@admin_access_required
@require_POST
def dashboard_order_status_view(request, order_id):
    order = get_object_or_404(Order, id=order_id)
    new_status = request.POST.get('status', '')
    if new_status in dict(Order.STATUS_CHOICES):
        order.status = new_status
        order.save(update_fields=['status'])
        messages.success(request, f'{order.order_number} updated to {order.get_status_display()}.')
    return redirect('shop:dashboard_sales')


@admin_access_required
def dashboard_inventory_view(request):
    query = request.GET.get('q', '').strip()
    stock_filter = request.GET.get('filter', 'all').strip()

    coffees = Coffee.objects.select_related('created_by').all()
    if query:
        coffees = coffees.filter(Q(name__icontains=query) | Q(subtitle__icontains=query))
    if stock_filter == 'low':
        coffees = coffees.filter(stock_quantity__gt=0, stock_quantity__lte=F('low_stock_threshold'))
    elif stock_filter == 'out':
        coffees = coffees.filter(stock_quantity=0)
    elif stock_filter in (Coffee.CATEGORY_HOT, Coffee.CATEGORY_ICED):
        coffees = coffees.filter(category=stock_filter)

    summary = {
        'total_products': Coffee.objects.count(),
        'total_units': Coffee.objects.aggregate(u=Sum('stock_quantity'))['u'] or 0,
        'low_stock': Coffee.objects.filter(stock_quantity__gt=0, stock_quantity__lte=F('low_stock_threshold')).count(),
        'out_of_stock': Coffee.objects.filter(stock_quantity=0).count(),
    }

    return render(
        request,
        'shop/admin_inventory.html',
        {
            'active_admin_tab': 'inventory',
            'coffees': coffees,
            'query': query,
            'stock_filter': stock_filter,
            'summary': summary,
        },
    )


@admin_access_required
@require_POST
def dashboard_stock_adjust_view(request, coffee_id):
    coffee = get_object_or_404(Coffee, id=coffee_id)
    if 'delta' in request.POST:
        try:
            delta = int(request.POST['delta'])
            coffee.stock_quantity = max(0, coffee.stock_quantity + delta)
            coffee.save(update_fields=['stock_quantity'])
            messages.success(request, f'{coffee.name} stock updated to {coffee.stock_quantity}.')
        except ValueError:
            messages.error(request, 'Invalid stock change.')
    elif 'stock_quantity' in request.POST:
        try:
            qty = max(0, int(request.POST['stock_quantity']))
            coffee.stock_quantity = qty
            coffee.save(update_fields=['stock_quantity'])
            messages.success(request, f'{coffee.name} stock set to {qty}.')
        except ValueError:
            messages.error(request, 'Enter a valid whole number for stock.')
    elif request.POST.get('toggle_available') == '1':
        coffee.is_available = not coffee.is_available
        coffee.save(update_fields=['is_available'])
        state = 'visible on menu' if coffee.is_available else 'hidden from menu'
        messages.success(request, f'{coffee.name} is now {state}.')

    return redirect('shop:dashboard_inventory')


def _parse_product_post(request, instance=None):
    name = request.POST.get('name', '').strip()
    subtitle = request.POST.get('subtitle', '').strip()
    category = request.POST.get('category', Coffee.CATEGORY_HOT)
    description = request.POST.get('description', '').strip()
    image_path = request.POST.get('image_path', 'shop/images/cappuccino.jpg').strip()
    is_available = request.POST.get('is_available') == 'on'

    errors = []
    if not name:
        errors.append('Product name is required.')
    if not subtitle:
        subtitle = 'Handcrafted Coffee'
    if not description:
        description = f'Freshly crafted {name} brewed to order.'
    if category not in dict(Coffee.CATEGORY_CHOICES):
        category = Coffee.CATEGORY_HOT

    try:
        base_price = Decimal(request.POST.get('base_price', '0').strip())
        if base_price <= 0:
            errors.append('Price must be greater than 0.')
    except (InvalidOperation, ValueError):
        base_price = Decimal('0')
        errors.append('Enter a valid numeric price.')

    try:
        rating = Decimal(request.POST.get('rating', '4.5').strip())
        rating = max(Decimal('1.0'), min(Decimal('5.0'), rating))
    except (InvalidOperation, ValueError):
        rating = Decimal('4.5')

    try:
        stock_quantity = max(0, int(request.POST.get('stock_quantity', '20').strip()))
    except ValueError:
        stock_quantity = 0
        errors.append('Stock quantity must be a whole number.')

    try:
        low_stock_threshold = max(0, int(request.POST.get('low_stock_threshold', '5').strip()))
    except ValueError:
        low_stock_threshold = 5

    data = {
        'name': name,
        'subtitle': subtitle,
        'category': category,
        'description': description,
        'base_price': base_price,
        'rating': rating,
        'stock_quantity': stock_quantity,
        'low_stock_threshold': low_stock_threshold,
        'image_path': image_path,
        'is_available': is_available,
    }
    return data, errors


@admin_access_required
def dashboard_product_create_view(request):
    errors = []
    form_data = {
        'name': '',
        'subtitle': '',
        'category': Coffee.CATEGORY_HOT,
        'description': '',
        'base_price': '95',
        'rating': '4.7',
        'stock_quantity': '25',
        'low_stock_threshold': '5',
        'image_path': 'shop/images/cappuccino.jpg',
        'is_available': True,
    }

    if request.method == 'POST':
        form_data, errors = _parse_product_post(request)
        if not errors:
            coffee = Coffee(
                slug=_unique_slug(form_data['name']),
                created_by=request.user,
                **form_data,
            )
            if 'image' in request.FILES:
                coffee.image = request.FILES['image']
            coffee.save()
            messages.success(request, f'Product "{coffee.name}" created.')
            return redirect('shop:dashboard_inventory')

    return render(
        request,
        'shop/admin_product_form.html',
        {
            'active_admin_tab': 'inventory',
            'mode': 'create',
            'form_data': form_data,
            'errors': errors,
            'categories': Coffee.CATEGORY_CHOICES,
            'preset_images': Coffee.PRESET_IMAGES,
        },
    )


@admin_access_required
def dashboard_product_edit_view(request, coffee_id):
    coffee = get_object_or_404(Coffee, id=coffee_id)
    errors = []
    form_data = {
        'name': coffee.name,
        'subtitle': coffee.subtitle,
        'category': coffee.category,
        'description': coffee.description,
        'base_price': f'{coffee.base_price:.0f}',
        'rating': f'{coffee.rating:.1f}',
        'stock_quantity': str(coffee.stock_quantity),
        'low_stock_threshold': str(coffee.low_stock_threshold),
        'image_path': coffee.image_path,
        'is_available': coffee.is_available,
    }

    if request.method == 'POST':
        form_data, errors = _parse_product_post(request, instance=coffee)
        if not errors:
            for field, val in form_data.items():
                setattr(coffee, field, val)
            if 'image' in request.FILES:
                coffee.image = request.FILES['image']
            elif request.POST.get('clear_uploaded_image') == '1':
                coffee.image = None
            coffee.save()
            messages.success(request, f'Product "{coffee.name}" updated.')
            return redirect('shop:dashboard_inventory')

    return render(
        request,
        'shop/admin_product_form.html',
        {
            'active_admin_tab': 'inventory',
            'mode': 'edit',
            'coffee': coffee,
            'form_data': form_data,
            'errors': errors,
            'categories': Coffee.CATEGORY_CHOICES,
            'preset_images': Coffee.PRESET_IMAGES,
        },
    )


@admin_access_required
@require_POST
def dashboard_product_delete_view(request, coffee_id):
    coffee = get_object_or_404(Coffee, id=coffee_id)
    actor_profile = _get_profile(request.user)
    if not actor_profile.is_owner and coffee.created_by_id and coffee.created_by_id != request.user.id:
        messages.error(request, 'Only the Shop Owner or the product creator can delete this product.')
        return redirect('shop:dashboard_inventory')

    name = coffee.name
    coffee.delete()
    messages.success(request, f'Product "{name}" deleted.')
    return redirect('shop:dashboard_inventory')


@admin_access_required
def dashboard_accounts_view(request):
    actor_profile = _get_profile(request.user)
    error = None
    form_data = {
        'name': '',
        'username': '',
        'email': '',
        'role': UserProfile.ROLE_CUSTOMER,
        'default_address': 'Purok 2, Lanao, Kidapawan City',
    }

    if request.method == 'POST':
        name = request.POST.get('name', '').strip()
        username = request.POST.get('username', '').strip().lower()
        email = request.POST.get('email', '').strip().lower()
        password = request.POST.get('password', '')
        role = request.POST.get('role', UserProfile.ROLE_CUSTOMER)
        default_address = request.POST.get('default_address', '').strip() or 'Purok 2, Lanao, Kidapawan City'

        form_data = {
            'name': name,
            'username': username,
            'email': email,
            'role': role,
            'default_address': default_address,
        }

        allowed_roles = (
            [UserProfile.ROLE_STAFF, UserProfile.ROLE_CUSTOMER]
            if actor_profile.is_owner
            else [UserProfile.ROLE_CUSTOMER]
        )

        if not name or not username or not password:
            error = 'Full name, username, and password are required.'
        elif not re.match(r'^[a-z0-9._-]{3,30}$', username):
            error = 'Username must be 3–30 characters (letters, numbers, dots, underscores, hyphens).'
        elif len(password) < 6:
            error = 'Password must be at least 6 characters long.'
        elif role not in allowed_roles:
            error = 'Only the Shop Owner can create Staff accounts.'
        elif User.objects.filter(username__iexact=username).exists():
            error = f'Username "{username}" is already taken.'
        elif email and User.objects.filter(email__iexact=email).exists():
            error = f'Email "{email}" is already in use.'
        else:
            parts = name.split(None, 1)
            first_name = parts[0]
            last_name = parts[1] if len(parts) > 1 else ''
            is_staff = role == UserProfile.ROLE_STAFF

            new_user = User.objects.create_user(
                username=username,
                email=email,
                password=password,
                first_name=first_name,
                last_name=last_name,
                is_staff=is_staff,
            )
            UserProfile.objects.create(
                user=new_user,
                role=role,
                default_address=default_address,
                created_by=request.user,
            )
            messages.success(request, f'Created {role} account "{username}".')
            return redirect('shop:dashboard_accounts')

    users = (
        User.objects.select_related('profile', 'profile__created_by')
        .annotate(order_count=Count('orders'))
        .order_by('-is_superuser', '-is_staff', 'username')
    )
    for u in users:
        _get_profile(u)

    owner_profile = UserProfile.objects.select_related('user').filter(role=UserProfile.ROLE_OWNER).first()

    return render(
        request,
        'shop/admin_accounts.html',
        {
            'active_admin_tab': 'accounts',
            'users': users,
            'owner_profile': owner_profile,
            'actor_profile': actor_profile,
            'form_data': form_data,
            'error': error,
        },
    )


@admin_access_required
@require_POST
def dashboard_account_action_view(request, user_id):
    actor_profile = _get_profile(request.user)
    target = get_object_or_404(User, id=user_id)
    target_profile = _get_profile(target)
    action = request.POST.get('action', '')

    if target_profile.is_owner:
        messages.error(request, 'The Shop Owner account is protected and cannot be modified or deleted.')
        return redirect('shop:dashboard_accounts')

    if action == 'transfer_ownership':
        if not actor_profile.is_owner:
            messages.error(request, 'Only the current Shop Owner can transfer ownership.')
            return redirect('shop:dashboard_accounts')
        # Promote target to Owner and demote current owner to Staff
        target_profile.role = UserProfile.ROLE_OWNER
        target_profile.save(update_fields=['role'])
        target.is_staff = True
        target.is_superuser = True
        target.save(update_fields=['is_staff', 'is_superuser'])

        actor_profile.role = UserProfile.ROLE_STAFF
        actor_profile.save(update_fields=['role'])
        request.user.is_superuser = False
        request.user.is_staff = True
        request.user.save(update_fields=['is_superuser', 'is_staff'])

        messages.success(request, f'Shop ownership transferred to {target.username}.')
        return redirect('shop:dashboard_accounts')

    if action == 'set_role':
        if not actor_profile.is_owner:
            messages.error(request, 'Only the Shop Owner can change account roles.')
            return redirect('shop:dashboard_accounts')
        new_role = request.POST.get('role', '')
        if new_role in (UserProfile.ROLE_STAFF, UserProfile.ROLE_CUSTOMER):
            target_profile.role = new_role
            target_profile.save(update_fields=['role'])
            target.is_staff = new_role == UserProfile.ROLE_STAFF
            target.save(update_fields=['is_staff'])
            messages.success(request, f'{target.username} is now {target_profile.get_role_display()}.')
        return redirect('shop:dashboard_accounts')

    if action == 'toggle_active':
        if not actor_profile.is_owner and target_profile.created_by_id != request.user.id:
            messages.error(request, 'You can only toggle accounts you created.')
            return redirect('shop:dashboard_accounts')
        if target.id == request.user.id:
            messages.error(request, 'You cannot deactivate your own account.')
            return redirect('shop:dashboard_accounts')
        target.is_active = not target.is_active
        target.save(update_fields=['is_active'])
        state = 'activated' if target.is_active else 'deactivated'
        messages.success(request, f'Account "{target.username}" {state}.')
        return redirect('shop:dashboard_accounts')

    if action == 'delete':
        if not actor_profile.is_owner and target_profile.created_by_id != request.user.id:
            messages.error(request, 'Only the Shop Owner or the account creator can delete this account.')
            return redirect('shop:dashboard_accounts')
        if target.id == request.user.id:
            messages.error(request, 'You cannot delete your own account.')
            return redirect('shop:dashboard_accounts')
        uname = target.username
        target.delete()
        messages.success(request, f'Account "{uname}" deleted.')
        return redirect('shop:dashboard_accounts')

    return redirect('shop:dashboard_accounts')
