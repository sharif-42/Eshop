from django.urls import path

from users.rest_apis import views

app_name = 'users'

urlpatterns = [
    path('signup/', views.SignupApiView.as_view(), name='signup'),
    path('login/', views.LoginApiView.as_view(), name='login'),
    path('token/refresh/', views.TokenRefreshApiView.as_view(), name='token-refresh'),
    path('logout/', views.LogoutApiView.as_view(), name='logout'),
    path('password-reset/', views.PasswordResetRequestApiView.as_view(), name='password-reset'),
    path('password-reset/confirm/', views.PasswordResetConfirmApiView.as_view(), name='password-reset-confirm'),
    path('me/', views.MeApiView.as_view(), name='me'),
    path('me/address/', views.MeAddressApiView.as_view(), name='me-address'),
]
