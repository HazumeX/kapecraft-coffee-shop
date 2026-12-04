from django.urls import path
from . import dashboard_views, views

app_name = 'shop'

urlpatterns = [
    path('', views.welcome, name='welcome'),
    path('login/', views.login_view, name='login'),
    path('signup/', views.signup_view, name='signup'),
    path('logout/', views.logout_view, name='logout'),
    path('forgot-password/', views.forgot_password_view, name='forgot_password'),
    path('menu/', views.menu_view, name='menu'),
    path('coffee/<slug:slug>/', views.coffee_detail_view, name='coffee_detail'),
    path('cart/add/<slug:slug>/', views.cart_add_view, name='cart_add'),
    path('cart/update/<str:item_key>/', views.cart_update_view, name='cart_update'),
    path('checkout/review/', views.review_order_view, name='review_order'),
    path('checkout/payment/', views.payment_view, name='payment'),
    path('order/<str:order_number>/confirmation/', views.order_confirmation_view, name='order_confirmation'),
    path('order/<str:order_number>/reorder/', views.reorder_view, name='reorder'),
    path('orders/', views.orders_view, name='orders'),
    path('profile/', views.profile_view, name='profile'),
    # Custom Admin UI
    path('dashboard/', dashboard_views.dashboard_sales_view, name='dashboard_sales'),
    path('dashboard/orders/<int:order_id>/status/', dashboard_views.dashboard_order_status_view, name='dashboard_order_status'),
    path('dashboard/inventory/', dashboard_views.dashboard_inventory_view, name='dashboard_inventory'),
    path('dashboard/inventory/<int:coffee_id>/stock/', dashboard_views.dashboard_stock_adjust_view, name='dashboard_stock_adjust'),
    path('dashboard/products/new/', dashboard_views.dashboard_product_create_view, name='dashboard_product_create'),
    path('dashboard/products/<int:coffee_id>/edit/', dashboard_views.dashboard_product_edit_view, name='dashboard_product_edit'),
    path('dashboard/products/<int:coffee_id>/delete/', dashboard_views.dashboard_product_delete_view, name='dashboard_product_delete'),
    path('dashboard/accounts/', dashboard_views.dashboard_accounts_view, name='dashboard_accounts'),
    path('dashboard/accounts/<int:user_id>/action/', dashboard_views.dashboard_account_action_view, name='dashboard_account_action'),
]
