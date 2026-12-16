from django.urls import path

from . import views


urlpatterns = [
    path("", views.index, name="index"),
    path("welcome/", views.welcome_page, name="welcome-page"),
    path("register/", views.registration_page, name="register-page"),
    path("login/", views.login_page, name="login-page"),
    path("trips/", views.trips_page, name="trips-page"),
    path("api/v1/auth/register", views.register, name="register"),
    path("api/v1/auth/login", views.login, name="login"),
    path("api/v1/auth/demo", views.demo_login, name="demo-login"),
    path("api/v1/auth/logout", views.logout, name="logout"),
]
