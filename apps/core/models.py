from django.conf import settings
from django.db import models
from django.utils.text import slugify


class StaffRole(models.Model):
    """
    Template Role dengan daftar izin fitur (JSONB di PostgreSQL).
    Seluruh akun yang memakai Role ini otomatis mewarisi izin bawaannya,
    kecuali modul yang di-override manual di StaffAccessProfile.
    """
    name = models.CharField(max_length=100, unique=True, verbose_name="Nama Role")
    slug = models.SlugField(max_length=100, unique=True, verbose_name="Slug Role")
    description = models.TextField(blank=True, verbose_name="Deskripsi")
    permissions = models.JSONField(
        default=list,
        blank=True,
        verbose_name="Hak Akses Bawaan"
    )
    is_system = models.BooleanField(default=False, verbose_name="Role Sistem")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'staff_roles'
        verbose_name = 'Role Staf'
        verbose_name_plural = 'Role Staf'
        ordering = ['name']

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if not self.slug:
            base = slugify(self.name) or 'role'
            slug = base
            counter = 2
            while StaffRole.objects.filter(slug=slug).exclude(pk=self.pk).exists():
                slug = f'{base}-{counter}'
                counter += 1
            self.slug = slug
        super().save(*args, **kwargs)


class StaffAccessProfile(models.Model):
    """
    Profil hak akses multi-cabang per akun staf:
    - Mewarisi permissions dari `role`.
    - Override granular per akun melalui `extra_permissions` (+) dan `revoked_permissions` (-).
    - Cakupan cabang multi-cabang via `branches` M2M atau flag `all_branches`.
    """
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='access_profile',
        verbose_name="Pengguna"
    )
    role = models.ForeignKey(
        StaffRole,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='profiles',
        verbose_name="Role (Template Pewarisan)"
    )
    branches = models.ManyToManyField(
        'branches.Branch',
        blank=True,
        related_name='staff_profiles',
        verbose_name="Cabang yang Dipegang"
    )
    all_branches = models.BooleanField(
        default=False,
        verbose_name="Semua Cabang (Akses Lintas Gerai)"
    )
    extra_permissions = models.JSONField(
        default=list,
        blank=True,
        verbose_name="Izin Tambahan (Override +)"
    )
    revoked_permissions = models.JSONField(
        default=list,
        blank=True,
        verbose_name="Izin Dicabut (Override -)"
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='created_staff_profiles',
        verbose_name="Dibuat Oleh"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'staff_access_profiles'
        verbose_name = 'Profil Akses Staf'
        verbose_name_plural = 'Profil Akses Staf'
        indexes = [
            models.Index(fields=['role', 'all_branches'], name='idx_sprof_role_allb'),
            models.Index(fields=['created_by'], name='idx_sprof_created_by'),
        ]

    def __str__(self):
        return f"Akses: {self.user.username}"
