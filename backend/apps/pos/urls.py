from django.urls import path, include
from rest_framework.routers import DefaultRouter
from apps.pos.views import (
    InvoiceViewSet, ExpenseCategoryViewSet, ExpenseViewSet, CashRegisterViewSet
)

router = DefaultRouter()
router.register(r'invoices', InvoiceViewSet, basename='invoice')
router.register(r'bills', InvoiceViewSet, basename='bill')
router.register(r'expense-categories', ExpenseCategoryViewSet, basename='expense-category')
router.register(r'expenses', ExpenseViewSet, basename='expense')
router.register(r'cash-registers', CashRegisterViewSet, basename='cash-register')
router.register(r'', InvoiceViewSet, basename='invoice-root')

urlpatterns = [
    path('retail-products/', InvoiceViewSet.as_view({'get': 'retail_products'}), name='pos-retail-products'),
    path('retail_products/', InvoiceViewSet.as_view({'get': 'retail_products'}), name='pos-retail-products-underscore'),
    path('invoices/retail-products/', InvoiceViewSet.as_view({'get': 'retail_products'}), name='pos-invoices-retail-products-hyphen'),
    path('invoices/retail_products/', InvoiceViewSet.as_view({'get': 'retail_products'}), name='pos-invoices-retail-products-underscore'),
    path('gateways/', InvoiceViewSet.as_view({'get': 'gateways'}), name='pos-gateways'),
    path('invoices/<str:pk>/payment-qr/', InvoiceViewSet.as_view({'get': 'payment_qr', 'post': 'payment_qr'}), name='pos-invoice-payment-qr'),
    path('invoices/<str:pk>/pdf/', InvoiceViewSet.as_view({'get': 'pdf'}), name='pos-invoice-pdf'),
    path('invoices/<str:pk>/record-payment/', InvoiceViewSet.as_view({'post': 'record_payment'}), name='pos-invoice-record-payment'),
    path('invoices/<str:pk>/record_payment/', InvoiceViewSet.as_view({'post': 'record_payment'}), name='pos-invoice-record-payment-underscore'),
    path('<str:pk>/pdf/', InvoiceViewSet.as_view({'get': 'pdf'}), name='pos-direct-pdf'),
    path('<str:pk>/payment-qr/', InvoiceViewSet.as_view({'get': 'payment_qr', 'post': 'payment_qr'}), name='pos-direct-payment-qr'),
    path('<str:pk>/record-payment/', InvoiceViewSet.as_view({'post': 'record_payment'}), name='pos-direct-record-payment'),
    path('<str:pk>/record_payment/', InvoiceViewSet.as_view({'post': 'record_payment'}), name='pos-direct-record-payment-underscore'),
    path('', include(router.urls)),
]
