from django.urls import path

from .views import (
    AboutPageView, CartPageView, CartSuccessPageView, CheckoutView, CoursesPageView,
    HomePageView, PerformanceDetailView, PerformancesPageView, ServicesPageView,
    stripe_webhook,
)

urlpatterns = [
    path('', HomePageView.as_view(), name='home'),
    path('about/', AboutPageView.as_view(), name='about'),
    path('performances/', PerformancesPageView.as_view(), name='performances'),
    path('performances/<slug:slug>/', PerformanceDetailView.as_view(), name='performance_detail'),
    path('courses/', CoursesPageView.as_view(), name='courses'),
    path('cart/', CartPageView.as_view(), name='cart'),
    path('cart/checkout/', CheckoutView.as_view(), name='cart_checkout'),
    path('cart/success/', CartSuccessPageView.as_view(), name='cart_success'),
    path('cart/stripe/webhook/', stripe_webhook, name='stripe_webhook'),
    path('services/', ServicesPageView.as_view(), name='services'),
]
