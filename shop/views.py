from decimal import Decimal
import re

from django.contrib import messages
from django.contrib.auth import (
    authenticate,
    get_user_model,
    login,
    logout,
    update_session_auth_hash,
)
from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .models import Coffee, Order, OrderItem, UserProfile

User = get_user_model()

DEFAULT_ADDRESS = 'Purok 2, Lanao, Kidapawan City'
SHIPPING_FEE = Decimal('0.00')


def _get_cart(request) -> dict:
    return request.session.get('cart', {})


def _save_cart(request, cart: dict) -> None:
    request.session['cart'] = cart
    request.session.modified = True


def _hydrate_cart(request):
    cart = _get_cart(request)
    if not cart:
        return [], Decimal('0.00'), SHIPPING_FEE, Decimal('0.00')

    coffee_ids = {int(entry['coffee_id']) for entry in cart.values()}
    coffees_by_id = Coffee.objects.in_bulk(coffee_ids)

    items = []
    subtotal = Decimal('0.00')
    cleaned_cart = {}

    for key, entry in cart.items():
        coffee = coffees_by_id.get(int(entry['coffee_id']))
        if not coffee:
            continue
        size = entry.get('size', 'S')
        if size not in Coffee.SIZE_UPCHARGES:
            size = 'S'
        qty = max(1, int(entry.get('quantity', 1)))
        unit_price = coffee.price_for_size(size)
        line_total = unit_price * qty
        subtotal += line_total
        cleaned_cart[key] = {
            'coffee_id': coffee.id,
            'size': size,
            'quantity': qty,
            'unit_price': str(unit_price),
        }
        items.append({
            'key': key,
            'coffee': coffee,
            'size': size,
            'quantity': qty,
            'unit_price': unit_price,
            'line_total': line_total,
        })

    if cleaned_cart != cart:
        _save_cart(request, cleaned_cart)

    total = subtotal + SHIPPING_FEE
    return items, subtotal, SHIPPING_FEE, total


def _get_delivery_address(request) -> str:
    if 'delivery_address' in request.session and request.session['delivery_address'].strip():
        return request.session['delivery_address']
    profile, _ = UserProfile.objects.get_or_create(
        user=request.user,
        defaults={'default_address': DEFAULT_ADDRESS},
    )
    return profile.default_address


def welcome(request):
    return render(request, 'shop/welcome.html')


def login_view(request):
    if request.user.is_authenticated:
        return redirect('shop:menu')

    error = None
    identifier = ''

    if request.method == 'POST':
        identifier = request.POST.get('username', '').strip()
        password = request.POST.get('password', '')

        username = identifier
        if '@' in identifier:
            matched = User.objects.filter(email__iexact=identifier).first()
            if matched:
                username = matched.username

        user = authenticate(request, username=username, password=password)
        if user is not None:
            login(request, user)
            messages.success(request, f'Welcome back, {user.first_name or user.username}!')
            next_url = request.GET.get('next') or 'shop:menu'
            return redirect(next_url)
        error = 'Invalid username or password. Try demo account christian / coffee123.'

    return render(request, 'shop/login.html', {'error': error, 'identifier': identifier})


def signup_view(request):
    if request.user.is_authenticated:
        return redirect('shop:menu')

    error = None
    form_data = {'name': '', 'email': ''}

    if request.method == 'POST':
        name = request.POST.get('name', '').strip()
        email = request.POST.get('email', '').strip().lower()
        password = request.POST.get('password', '')
        form_data = {'name': name, 'email': email}

        if not name or not email or not password:
            error = 'Please fill in your name, email, and password.'
        elif len(password) < 6:
            error = 'Password must be at least 6 characters long.'
        elif User.objects.filter(email__iexact=email).exists():
            error = 'An account with this email already exists. Please log in.'
        else:
            base_username = re.sub(r'[^a-z0-9]+', '', email.split('@')[0].lower()) or 'coffeeuser'
            username = base_username
            suffix = 1
            while User.objects.filter(username=username).exists():
                username = f'{base_username}{suffix}'
                suffix += 1

            parts = name.split(None, 1)
            first_name = parts[0]
            last_name = parts[1] if len(parts) > 1 else ''

            user = User.objects.create_user(
                username=username,
                email=email,
                password=password,
                first_name=first_name,
                last_name=last_name,
            )
            UserProfile.objects.create(user=user, default_address=DEFAULT_ADDRESS)
            login(request, user)
            messages.success(request, f'Account created! Welcome to KapeCraft, {first_name}.')
            return redirect('shop:menu')

    return render(request, 'shop/signup.html', {'error': error, 'form_data': form_data})


@require_POST
def logout_view(request):
    logout(request)
    messages.info(request, 'You have been signed out.')
    return redirect('shop:welcome')


def forgot_password_view(request):
    sent = False
    email = ''
    if request.method == 'POST':
        email = request.POST.get('email', '').strip()
        if email:
            sent = True
    return render(request, 'shop/forgot_password.html', {'sent': sent, 'email': email})


@login_required
def menu_view(request):
    query = request.GET.get('q', '').strip()
    category = request.GET.get('category', 'all').strip()

    coffees = Coffee.objects.filter(is_available=True)
    if category in (Coffee.CATEGORY_HOT, Coffee.CATEGORY_ICED):
        coffees = coffees.filter(category=category)
    if query:
        coffees = coffees.filter(
            Q(name__icontains=query)
            | Q(subtitle__icontains=query)
            | Q(description__icontains=query)
        )

    display_name = request.user.first_name or request.user.username

    return render(
        request,
        'shop/menu.html',
        {
            'coffees': coffees,
            'query': query,
            'active_category': category,
            'display_name': display_name,
        },
    )


@login_required
def coffee_detail_view(request, slug):
    coffee = get_object_or_404(Coffee, slug=slug, is_available=True)
    size_options = [
        {'code': 'S', 'label': 'Small', 'price': int(coffee.price_for_size('S'))},
        {'code': 'M', 'label': 'Medium', 'price': int(coffee.price_for_size('M'))},
        {'code': 'L', 'label': 'Large', 'price': int(coffee.price_for_size('L'))},
    ]
    return render(
        request,
        'shop/product_detail.html',
        {
            'coffee': coffee,
            'size_options': size_options,
        },
    )


@login_required
@require_POST
def cart_add_view(request, slug):
    coffee = get_object_or_404(Coffee, slug=slug, is_available=True)
    if coffee.is_out_of_stock:
        messages.error(request, f'{coffee.name} is currently out of stock.')
        return redirect('shop:menu')

    size = request.POST.get('size', 'S').upper()
    if size not in Coffee.SIZE_UPCHARGES:
        size = 'S'
    try:
        quantity = max(1, min(20, int(request.POST.get('quantity', 1))))
    except ValueError:
        quantity = 1

    cart = _get_cart(request)
    key = f'{coffee.id}:{size}'
    unit_price = coffee.price_for_size(size)

    existing_qty = int(cart[key]['quantity']) if key in cart else 0
    new_qty = min(20, coffee.stock_quantity, existing_qty + quantity)

    cart[key] = {
        'coffee_id': coffee.id,
        'size': size,
        'quantity': max(1, new_qty),
        'unit_price': str(unit_price),
    }

    _save_cart(request, cart)

    action = request.POST.get('action', 'add')
    if action == 'order_now':
        return redirect('shop:review_order')

    messages.success(request, f'Added {quantity}× {coffee.name} ({size}) to your bag.')
    next_url = request.POST.get('next')
    if next_url and next_url.startswith('/'):
        return redirect(next_url)
    return redirect('shop:menu')


@login_required
@require_POST
def cart_update_view(request, item_key):
    cart = _get_cart(request)
    if item_key in cart:
        action = request.POST.get('action', '')
        if action == 'increment':
            cart[item_key]['quantity'] = min(20, int(cart[item_key]['quantity']) + 1)
        elif action == 'decrement':
            new_qty = int(cart[item_key]['quantity']) - 1
            if new_qty <= 0:
                del cart[item_key]
            else:
                cart[item_key]['quantity'] = new_qty
        elif action == 'remove':
            del cart[item_key]
        _save_cart(request, cart)
    return redirect('shop:review_order')


@login_required
def review_order_view(request):
    items, subtotal, shipping_fee, total = _hydrate_cart(request)
    address = _get_delivery_address(request)

    if request.method == 'POST':
        new_address = request.POST.get('delivery_address', '').strip()
        if not new_address:
            messages.error(request, 'Please provide a delivery address.')
        else:
            request.session['delivery_address'] = new_address
            profile, _ = UserProfile.objects.get_or_create(user=request.user)
            profile.default_address = new_address
            profile.save(update_fields=['default_address'])
            if request.POST.get('proceed') == '1':
                if not items:
                    messages.error(request, 'Your bag is empty.')
                    return redirect('shop:menu')
                return redirect('shop:payment')
            messages.success(request, 'Delivery address updated.')
            return redirect('shop:review_order')

    return render(
        request,
        'shop/review_order.html',
        {
            'items': items,
            'subtotal': subtotal,
            'shipping_fee': shipping_fee,
            'total': total,
            'delivery_address': address,
        },
    )


@login_required
def payment_view(request):
    items, subtotal, shipping_fee, total = _hydrate_cart(request)
    if not items:
        messages.info(request, 'Add a coffee to your bag before checking out.')
        return redirect('shop:menu')

    address = _get_delivery_address(request)
    error = None
    selected_method = Order.PAYMENT_CARD
    form_values = {
        'card_number': '',
        'card_exp': '',
        'card_cvv': '',
        'card_name': request.user.get_full_name() or request.user.username,
        'gcash_number': '',
    }

    if request.method == 'POST':
        selected_method = request.POST.get('payment_method', Order.PAYMENT_CARD)
        for field in form_values:
            form_values[field] = request.POST.get(field, '').strip()

        payment_ref = ''
        if selected_method == Order.PAYMENT_CARD:
            digits = re.sub(r'\D', '', form_values['card_number'])
            exp = form_values['card_exp']
            cvv = re.sub(r'\D', '', form_values['card_cvv'])
            card_name = form_values['card_name']
            if len(digits) < 12 or len(digits) > 19:
                error = 'Please enter a valid 16-digit card number.'
            elif not re.match(r'^(0[1-9]|1[0-2])/\d{2}$', exp):
                error = 'Enter expiry in MM/YY format (e.g. 08/28).'
            elif len(cvv) not in (3, 4):
                error = 'Enter a valid 3 or 4 digit CVV.'
            elif len(card_name) < 2:
                error = 'Please enter the name on the card.'
            else:
                payment_ref = f'Card •••• {digits[-4:]}'
        elif selected_method == Order.PAYMENT_GCASH:
            phone = re.sub(r'\D', '', form_values['gcash_number'])
            if len(phone) < 10:
                error = 'Please enter a valid 11-digit GCash mobile number (e.g. 09171234567).'
            else:
                payment_ref = f'GCash •••• {phone[-4:]}'
        elif selected_method == Order.PAYMENT_COD:
            payment_ref = 'Cash on Delivery'
        else:
            error = 'Please select a valid payment method.'

        if not error:
            customer_name = request.user.get_full_name() or request.user.username
            order = Order.objects.create(
                user=request.user,
                customer_name=customer_name,
                delivery_address=address,
                payment_method=selected_method,
                payment_reference=payment_ref,
                subtotal=subtotal,
                shipping_fee=shipping_fee,
                total=total,
            )
            for item in items:
                OrderItem.objects.create(
                    order=order,
                    coffee=item['coffee'],
                    coffee_name=item['coffee'].name,
                    size=item['size'],
                    quantity=item['quantity'],
                    unit_price=item['unit_price'],
                    line_total=item['line_total'],
                )
                coffee = item['coffee']
                coffee.stock_quantity = max(0, coffee.stock_quantity - item['quantity'])
                coffee.save(update_fields=['stock_quantity'])

            _save_cart(request, {})
            return redirect('shop:order_confirmation', order_number=order.order_number)

    return render(
        request,
        'shop/payment.html',
        {
            'items': items,
            'subtotal': subtotal,
            'shipping_fee': shipping_fee,
            'total': total,
            'delivery_address': address,
            'selected_method': selected_method,
            'form_values': form_values,
            'error': error,
        },
    )


def _can_access_order(request, order: Order) -> bool:
    profile, _ = UserProfile.objects.get_or_create(user=request.user)
    if profile.is_admin_access:
        return True
    return order.user_id == request.user.id


@login_required
def order_confirmation_view(request, order_number):
    order = get_object_or_404(Order.objects.prefetch_related('items__coffee'), order_number=order_number)
    if not _can_access_order(request, order):
        messages.error(request, 'You can only view orders that belong to your account.')
        return redirect('shop:orders')
    return render(request, 'shop/order_confirmation.html', {'order': order})


@login_required
def orders_view(request):
    orders = Order.objects.filter(user=request.user).prefetch_related('items__coffee')
    return render(request, 'shop/orders.html', {'orders': orders})


@login_required
@require_POST
def reorder_view(request, order_number):
    order = get_object_or_404(Order.objects.prefetch_related('items__coffee'), order_number=order_number)
    if not _can_access_order(request, order):
        messages.error(request, 'You can only reorder from your own orders.')
        return redirect('shop:orders')

    cart = _get_cart(request)
    added_any = False
    for item in order.items.all():
        if not item.coffee or not item.coffee.is_available or item.coffee.is_out_of_stock:
            continue
        key = f'{item.coffee.id}:{item.size}'
        unit_price = item.coffee.price_for_size(item.size)
        existing = int(cart[key]['quantity']) if key in cart else 0
        cart[key] = {
            'coffee_id': item.coffee.id,
            'size': item.size,
            'quantity': min(20, item.coffee.stock_quantity, existing + item.quantity),
            'unit_price': str(unit_price),
        }
        added_any = True
    _save_cart(request, cart)
    if added_any:
        messages.success(request, f'Added items from {order.order_number} back to your bag.')
        return redirect('shop:review_order')
    messages.info(request, 'Those items are currently unavailable.')
    return redirect('shop:menu')


@login_required
def profile_view(request):
    profile, _ = UserProfile.objects.get_or_create(
        user=request.user,
        defaults={'default_address': DEFAULT_ADDRESS},
    )
    errors = []

    if request.method == 'POST':
        first_name = request.POST.get('first_name', '').strip()
        last_name = request.POST.get('last_name', '').strip()
        username = request.POST.get('username', '').strip().lower()
        email = request.POST.get('email', '').strip().lower()
        default_address = request.POST.get('default_address', '').strip() or DEFAULT_ADDRESS
        phone = request.POST.get('phone', '').strip()
        new_password = request.POST.get('new_password', '')
        confirm_password = request.POST.get('confirm_password', '')

        if not first_name:
            errors.append('First name is required.')
        if not re.match(r'^[a-z0-9._-]{3,30}$', username):
            errors.append('Username must be 3–30 characters (letters, numbers, dots, underscores, hyphens).')
        elif User.objects.filter(username__iexact=username).exclude(id=request.user.id).exists():
            errors.append(f'Username "{username}" is already taken.')
        if email and User.objects.filter(email__iexact=email).exclude(id=request.user.id).exists():
            errors.append(f'Email "{email}" is already in use.')

        if new_password or confirm_password:
            if len(new_password) < 6:
                errors.append('New password must be at least 6 characters long.')
            elif new_password != confirm_password:
                errors.append('New password and confirmation do not match.')

        if 'avatar' in request.FILES:
            uploaded = request.FILES['avatar']
            if uploaded.size > 5 * 1024 * 1024:
                errors.append('Profile picture must be smaller than 5 MB.')

        if not errors:
            user = request.user
            user.first_name = first_name
            user.last_name = last_name
            user.username = username
            user.email = email
            if new_password:
                user.set_password(new_password)
            user.save()
            if new_password:
                update_session_auth_hash(request, user)

            profile.default_address = default_address
            profile.phone = phone
            if 'avatar' in request.FILES:
                profile.avatar = request.FILES['avatar']
            elif request.POST.get('remove_avatar') == '1':
                profile.avatar = None
            profile.save()

            request.session['delivery_address'] = profile.default_address
            messages.success(request, 'Your account has been updated.')
            return redirect('shop:profile')

    return render(
        request,
        'shop/profile.html',
        {
            'profile': profile,
            'errors': errors,
        },
    )
