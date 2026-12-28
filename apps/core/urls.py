from django.urls import path
from . import views

app_name = 'core_access'

urlpatterns = [
    path('', views.manage_access_view, name='manage_access'),
    path('api/users/save/', views.api_save_user, name='api_save_user'),
    path('api/users/<int:user_id>/delete/', views.api_delete_user, name='api_delete_user'),
    path('api/roles/save/', views.api_save_role, name='api_save_role'),
    path('api/roles/<int:role_id>/delete/', views.api_delete_role, name='api_delete_role'),
]
