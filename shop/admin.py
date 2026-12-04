from django.contrib import admin
from .models import Coffee, Order, OrderItem, UserProfile


@admin.register(Coffee)
class CoffeeAdmin(admin.ModelAdmin):
    list_display = ('name', 'category', 'base_price', 'stock_quantity', 'is_available', 'created_by')
    list_filter = ('category', 'is_available')
    prepopulated_fields = {'slug': ('name',)}


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0
    readonly_fields = ('coffee', 'coffee_name', 'size', 'quantity', 'unit_price', 'line_total')


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ('order_number', 'customer_name', 'payment_method', 'total', 'status', 'created_at')
    list_filter = ('status', 'payment_method')
    search_fields = ('order_number', 'customer_name', 'delivery_address')
    inlines = [OrderItemInline]


@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    list_display = ('user', 'role', 'default_address', 'phone', 'created_by')
    list_filter = ('role',)
