from decimal import Decimal
from shop.models import UserProfile


def cart_summary(request):
    cart = request.session.get('cart', {})
    item_count = sum(int(entry.get('quantity', 0)) for entry in cart.values())
    subtotal = sum(
        Decimal(str(entry.get('unit_price', '0'))) * int(entry.get('quantity', 0))
        for entry in cart.values()
    )

    is_admin_user = False
    is_owner_user = False
    user_role = None
    user_profile = None

    if request.user.is_authenticated:
        profile, _ = UserProfile.objects.get_or_create(user=request.user)
        if request.user.is_superuser and profile.role != UserProfile.ROLE_OWNER:
            profile.role = UserProfile.ROLE_OWNER
            profile.save(update_fields=['role'])
        is_owner_user = profile.is_owner
        is_admin_user = profile.is_admin_access
        user_role = profile.role
        user_profile = profile

    return {
        'cart_item_count': item_count,
        'cart_subtotal': subtotal,
        'is_admin_user': is_admin_user,
        'is_owner_user': is_owner_user,
        'user_role': user_role,
        'user_profile': user_profile,
    }
