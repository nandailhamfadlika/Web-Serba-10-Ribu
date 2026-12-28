from django.contrib import admin
from .models import Branch

@admin.register(Branch)
class BranchAdmin(admin.ModelAdmin):
    list_display = ('name', 'slug', 'ownership_type', 'owner_name', 'latitude', 'longitude', 'opening_hours', 'is_active')
    search_fields = ('name', 'address', 'owner_name')
    list_filter = ('is_active', 'ownership_type')
    prepopulated_fields = {'slug': ('name',)}
