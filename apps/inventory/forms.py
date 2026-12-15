import os
from PIL import Image
from django import forms
from django.core.exceptions import ValidationError
from .models import DailyStock
from apps.partners.models import Partner
from apps.products.models import Product

ALLOWED_IMAGE_EXTENSIONS = {'.jpg', '.jpeg', '.png', '.webp'}
MAX_PROOF_IMAGE_BYTES = 5 * 1024 * 1024  # 5 MB


class DailyStockIntakeForm(forms.ModelForm):
    """
    Form In-Take Barang Masuk Subuh Kasir POS dengan validasi keamanan unggahan gambar.
    """
    new_product_name = forms.CharField(
        max_length=150,
        required=False,
        widget=forms.TextInput(attrs={
            'class': 'w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm focus:ring-2 focus:ring-brand-500 focus:border-brand-500',
            'placeholder': 'Ketik nama menu baru jika belum ada di daftar...',
        })
    )
    new_product_category = forms.ChoiceField(
        choices=Product.CATEGORY_CHOICES,
        required=False,
        initial='snack',
        widget=forms.Select(attrs={
            'class': 'w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm focus:ring-2 focus:ring-brand-500 focus:border-brand-500',
        })
    )

    class Meta:
        model = DailyStock
        fields = ['partner', 'product', 'stock_in', 'proof_photo']
        widgets = {
            'partner': forms.Select(attrs={
                'class': 'w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm focus:ring-2 focus:ring-brand-500 focus:border-brand-500',
                'id': 'select-partner',
                'required': True,
            }),
            'product': forms.Select(attrs={
                'class': 'w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm focus:ring-2 focus:ring-brand-500 focus:border-brand-500',
                'id': 'select-product',
                'required': False,
            }),
            'stock_in': forms.NumberInput(attrs={
                'class': 'w-full text-center font-black text-2xl rounded-xl border border-slate-300 py-3 text-slate-900 focus:ring-2 focus:ring-brand-500 focus:border-brand-500',
                'min': '1',
                'value': '20',
                'required': True,
                'id': 'input-stock-in',
            }),
            'proof_photo': forms.FileInput(attrs={
                'class': 'hidden',
                'id': 'input-proof-photo',
                'accept': 'image/jpeg,image/png,image/webp',
                'capture': 'environment',
            }),
        }

    def __init__(self, *args, branch=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['product'].required = False
        self.fields['partner'].queryset = Partner.objects.filter(is_active=True).order_by('name')
        if branch:
            self.fields['product'].queryset = Product.objects.filter(branch=branch, is_active=True).order_by('name')
        else:
            self.fields['product'].queryset = Product.objects.filter(is_active=True).order_by('name')

    def clean_proof_photo(self):
        photo = self.cleaned_data.get('proof_photo')
        if not photo:
            return photo

        if photo.size > MAX_PROOF_IMAGE_BYTES:
            raise ValidationError('Ukuran foto bukti maksimal 5 MB.')

        ext = os.path.splitext(photo.name or '')[1].lower()
        if ext not in ALLOWED_IMAGE_EXTENSIONS:
            raise ValidationError('Format foto harus berupa JPG, PNG, atau WebP.')

        try:
            img = Image.open(photo)
            img.verify()
            if (img.format or '').upper() not in {'JPEG', 'PNG', 'WEBP', 'MPO'}:
                raise ValidationError('Konten berkas bukan gambar yang didukung.')
        except ValidationError:
            raise
        except Exception:
            raise ValidationError('Berkas gambar rusak atau tidak valid.')
        finally:
            photo.seek(0)

        return photo
