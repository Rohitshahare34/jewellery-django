from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.contrib.auth.models import User
from django.urls import reverse
from .upload_utils import SafeUploadPath, validate_image_upload, validate_video_upload


def _to_decimal(value, default=Decimal('0')):
    """Convert numeric/string values safely to finite Decimal."""
    if value is None or value == '':
        return default
    try:
        dec = value if isinstance(value, Decimal) else Decimal(str(value))
        if not dec.is_finite():
            return default
        return dec
    except (InvalidOperation, ValueError, TypeError):
        return default


def _quantize_money(value):
    """Round monetary Decimal to 2 decimal places."""
    return _to_decimal(value).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)


# -----------------------------
# CATEGORY MODEL
# -----------------------------
class Category(models.Model):
    name = models.CharField(max_length=100, blank=True, null=True)
    image = models.ImageField(
        upload_to=SafeUploadPath('categories'),
        max_length=255,
        blank=True,
        null=True,
        validators=[validate_image_upload],
    )
    sort_order = models.IntegerField(default=0, help_text="Order of display (lower numbers first)")

    class Meta:
        verbose_name_plural = "Categories"
        ordering = ['sort_order', 'name']

    def __str__(self):
        return self.name

    def image_url(self):
        """Return a valid image URL even if no image is uploaded."""
        if self.image:
            return self.image.url
        return '/static/shop/images/placeholder.jpg'

    def get_absolute_url(self):
        """URL for this category's subcategories page."""
        return reverse("category_subcategories", args=[str(self.id)])


# -----------------------------
# SUBCATEGORY MODEL
# -----------------------------
class SubCategory(models.Model):
    category = models.ForeignKey(Category, related_name='subcategories', on_delete=models.SET_NULL, blank=True, null=True)
    name = models.CharField(max_length=100, blank=True, null=True)
    image = models.ImageField(
        upload_to=SafeUploadPath('subcategory_images'),
        max_length=255,
        blank=True,
        null=True,
        validators=[validate_image_upload],
    )
    is_featured = models.BooleanField(default=False, help_text="Show in 'Recommended for you' section")
    sort_order = models.IntegerField(default=0, help_text="Order of display (lower numbers first)")

    class Meta:
        verbose_name_plural = "Subcategories"
        ordering = ['sort_order', 'name']

    def __str__(self):
        cat_name = self.category.name if self.category else "No Category"
        subcat_name = self.name if self.name else "Unnamed SubCategory"
        return f"{cat_name} - {subcat_name}"

    def image_url(self):
        """Return subcategory image or fallback placeholder."""
        if self.image:
            return self.image.url
        return '/static/shop/images/placeholder.jpg'

    def get_absolute_url(self):
        """URL to view all products under this subcategory."""
        return reverse("subcategory_products", args=[str(self.id)])

    @property
    def product_count(self):
        """Return count of products under this subcategory."""
        return self.jewellery_items.count()



# -----------------------------
# PRODUCT MODEL
# -----------------------------
class Product(models.Model):
    BADGE_CHOICES = [
        ('NEW', 'New Arrival'),
        ('SALE', 'On Sale'),
        ('BEST', 'Best Seller'),
        ('TRENDING', 'Trending'),
        ('NONE', 'None'),
    ]

    STONE_CHOICES = [
        ('NONE', 'None'),
        ('MOISSANITE', 'Moissanite'),
        ('LAB_GROWN', 'Lab Grown'),
        ('AMERICAN', 'American Diamond'),
        ('DIAMOND', 'Diamond'),
        ('RUBY', 'Ruby'),
        ('EMERALD', 'Emerald'),
        ('SAPPHIRE', 'Sapphire'),
        ('PEARL', 'Pearl'),
        ('AMETHYST', 'Amethyst'),
        ('OTHER', 'Other'),
    ]

    COLOR_CHOICES = [
        ('GOLD', 'Gold'),
        ('SILVER', 'Silver'),
        ('ROSE_GOLD', 'Rose Gold'),
        ('PLATINUM', 'Platinum'),
        ('MULTI', 'Multi-color'),
    ]

    METAL_CHOICES = [
        ('GOLD', 'Gold'),
        ('SILVER', 'Silver'),
        ('PLATINUM', 'Platinum'),
    ]

    # Purity choices separated for clarity:
    GOLD_PURITY_CHOICES = [
        ('9K', '9K'),
        ('10K', '10K'),
        ('14K', '14K'),
        ('18K', '18K'),
        ('22K', '22K'),
        ('24K', '24K'),
        ('OTHER', 'Other'),
    ]

    SILVER_PURITY_CHOICES = [
        ('STERLING', 'Sterling (925)'),
        ('999', '999 Fine Silver'),
        ('70', 'Silver (70%)'),
        ('50', 'Silver (50%)'),
        ('OTHER', 'Other'),
    ]

    PLATINUM_PURITY_CHOICES = [
        ('950', '950 Platinum'),
        ('900', '900 Platinum'),
        ('OTHER', 'Other'),
    ]

    # --- Basic Info ---
    name = models.CharField(max_length=200, blank=True, null=True)
    subcategory = models.ForeignKey(
        'SubCategory',  # quoted in case SubCategory defined later in file
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="jewellery_items"
    )
    price = models.DecimalField(max_digits=14, decimal_places=2, default=0, blank=True, null=True)
    description = models.TextField(blank=True, null=True)
    image = models.ImageField(
        upload_to=SafeUploadPath('jewellery'),
        max_length=255,
        blank=True,
        null=True,
        validators=[validate_image_upload],
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    is_featured = models.BooleanField(default=False)
    badge = models.CharField(max_length=20, choices=BADGE_CHOICES, default='NONE', blank=True, null=True)
    stone_type = models.CharField(max_length=20, choices=STONE_CHOICES, default='NONE', blank=True, null=True)
    color = models.CharField(max_length=20, choices=COLOR_CHOICES, default='GOLD', blank=True, null=True)
    in_stock = models.BooleanField(default=True)
    occasion = models.CharField(max_length=100, blank=True, null=True)
    collection = models.CharField(max_length=100, blank=True, null=True)

    # --- Metal & Stone Details ---
    metal_type = models.CharField(max_length=20, choices=METAL_CHOICES, default='GOLD', blank=True, null=True)

    # Weights
    gross_weight = models.DecimalField(max_digits=10, decimal_places=3, default=0, blank=True, null=True, help_text="Gross weight in grams")
    net_weight = models.DecimalField(max_digits=10, decimal_places=3, default=0, blank=True, null=True, help_text="Net metal weight in grams")

    # Gold-specific fields
    gold_purity = models.CharField(
        max_length=10,
        choices=GOLD_PURITY_CHOICES,
        default='22K',
        blank=True,
        null=True,
        help_text="Gold purity (only relevant when metal_type is Gold)"
    )
    gold_weight = models.DecimalField(max_digits=10, decimal_places=3, default=0, blank=True, null=True)

    # Silver-specific fields
    silver_purity = models.CharField(
        max_length=20,
        choices=SILVER_PURITY_CHOICES,
        default='STERLING',
        blank=True,
        null=True,
        help_text="Silver purity (only relevant when metal_type is Silver)"
    )
    silver_weight = models.DecimalField(max_digits=10, decimal_places=3, default=0, blank=True, null=True)

    # Platinum-specific fields (optional)
    platinum_purity = models.CharField(
        max_length=10,
        choices=PLATINUM_PURITY_CHOICES,
        default='950',
        blank=True,
        null=True,
        help_text="Platinum purity (only relevant when metal_type is Platinum)"
    )
    platinum_weight = models.DecimalField(max_digits=10, decimal_places=3, default=0, blank=True, null=True)

    # Shared stone fields
    diamond_weight = models.DecimalField(max_digits=10, decimal_places=3, default=0, blank=True, null=True)
    diamond_clarity = models.CharField(max_length=50, blank=True, null=True)
    diamond_color = models.CharField(max_length=50, blank=True, null=True)

    # --- Price Breakdown ---
    # Keep both metal value fields — only one will usually be non-zero depending on metal_type
    gold_value = models.DecimalField(max_digits=14, decimal_places=2, default=0, blank=True, null=True)
    silver_value = models.DecimalField(max_digits=14, decimal_places=2, default=0, blank=True, null=True)
    platinum_value = models.DecimalField(max_digits=14, decimal_places=2, default=0, blank=True, null=True)

    stone_value = models.DecimalField(max_digits=14, decimal_places=2, default=0, blank=True, null=True)
    making_per_gram = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=0,
        blank=True,
        null=True,
        verbose_name="Making Charge Per Gram (₹/g)",
        help_text="Making charges per gram in ₹. Enter manually for Gold, Silver, and Platinum products."
    )
    making_charges = models.DecimalField(max_digits=14, decimal_places=2, default=0, blank=True, null=True)
    gst = models.DecimalField(max_digits=14, decimal_places=2, default=0, blank=True, null=True)

    # --- Auto Total ---
    is_manual_price = models.BooleanField(
        default=False,
        verbose_name="Manual Price Override",
        help_text="Check this to manually enter pricing values (Metal Value, Making Charges, GST) and prevent automatic updates based on daily rates."
    )
    total_price = models.DecimalField(max_digits=14, decimal_places=2, default=0, editable=False)

    # Fields derived by recalculate_price() when a metal rate or product is saved.
    RATE_DERIVED_FIELDS = (
        'gold_value',
        'silver_value',
        'platinum_value',
        'making_charges',
        'gst',
        'total_price',
        'price',
    )

    class Meta:
        ordering = ['-created_at']
        verbose_name_plural = "Products"
        db_table = 'shop_jewellery'

    def __str__(self):
        return self.name or "Unnamed Product"

    def clean(self):
        super().clean()
        non_negative_fields = (
            'gross_weight', 'net_weight', 'gold_weight', 'silver_weight',
            'platinum_weight', 'diamond_weight', 'gold_value', 'silver_value',
            'platinum_value', 'stone_value', 'making_per_gram', 'making_charges',
            'gst', 'price',
        )
        errors = {}
        for field_name in non_negative_fields:
            val = getattr(self, field_name, None)
            if val is not None and _to_decimal(val) < Decimal('0'):
                errors[field_name] = "Value cannot be negative."
        if errors:
            raise ValidationError(errors)

    def recalculate_price(self, save=False):
        """
        Recalculates metal value, making charges, gst, and total price.
        Formula:
          1. Taxable Amount = Metal Value + Stone Value + Making Charges
          2. GST (3%) = Taxable Amount * (gst_percentage / 100)
          3. Total Estimated Price = Taxable Amount + GST
        """
        weight = (
            _to_decimal(self.net_weight)
            or _to_decimal(self.gross_weight)
            or _to_decimal(self.gold_weight)
            or _to_decimal(self.silver_weight)
            or _to_decimal(self.platinum_weight)
            or Decimal('0')
        )
        if weight < Decimal('0'):
            weight = Decimal('0')

        # 1. Determine Making Charges (Check manual making_per_gram first, then manual making_charges, then rate default)
        manual_making_per_gram = _to_decimal(self.making_per_gram)
        manual_making_charges = _to_decimal(self.making_charges)

        if manual_making_per_gram > Decimal('0'):
            self.making_charges = _quantize_money(manual_making_per_gram * weight)
        elif manual_making_charges > Decimal('0'):
            self.making_charges = _quantize_money(manual_making_charges)

        rate = None
        if self.metal_type == 'GOLD':
            purity_code = f"GOLD_{self.gold_purity}" if self.gold_purity else "GOLD_22K"
            try:
                rate = MetalRate.objects.get(metal_type=purity_code)
            except MetalRate.DoesNotExist:
                pass
        elif self.metal_type == 'SILVER':
            purity_code = f"SILVER_{self.silver_purity}" if self.silver_purity else "SILVER"
            try:
                rate = MetalRate.objects.get(metal_type=purity_code)
            except MetalRate.DoesNotExist:
                try:
                    rate = MetalRate.objects.get(metal_type='SILVER')
                except MetalRate.DoesNotExist:
                    pass
        elif self.metal_type == 'PLATINUM':
            purity_code = f"PLATINUM_{self.platinum_purity}" if self.platinum_purity else "PLATINUM"
            try:
                rate = MetalRate.objects.get(metal_type=purity_code)
            except MetalRate.DoesNotExist:
                pass

        # 2. Determine Metal Value
        if self.is_manual_price:
            metal_value = (
                _to_decimal(self.gold_value)
                + _to_decimal(self.silver_value)
                + _to_decimal(self.platinum_value)
            )
        else:
            if rate and rate.rate_per_gram:
                metal_value = _quantize_money(_to_decimal(rate.rate_per_gram) * weight)
                if self.metal_type == 'GOLD':
                    self.gold_value = metal_value
                    self.silver_value = Decimal('0.00')
                    self.platinum_value = Decimal('0.00')
                elif self.metal_type == 'SILVER':
                    self.silver_value = metal_value
                    self.gold_value = Decimal('0.00')
                    self.platinum_value = Decimal('0.00')
                elif self.metal_type == 'PLATINUM':
                    self.platinum_value = metal_value
                    self.gold_value = Decimal('0.00')
                    self.silver_value = Decimal('0.00')
            else:
                metal_value = (
                    _to_decimal(self.gold_value)
                    + _to_decimal(self.silver_value)
                    + _to_decimal(self.platinum_value)
                )

            # Calculate making charge from rate IF not manually specified by product
            if manual_making_per_gram <= Decimal('0') and manual_making_charges <= Decimal('0'):
                if rate and rate.making_charge:
                    rate_making = _to_decimal(rate.making_charge)
                    if rate.making_type == 'FIXED':
                        self.making_charges = _quantize_money(rate_making * weight)
                    else:
                        self.making_charges = _quantize_money((metal_value * rate_making) / Decimal('100'))

        # 3. Calculate GST and Total Price using exact client formula:
        stone_val = _to_decimal(self.stone_value)
        making_val = _to_decimal(self.making_charges)
        taxable_amount = metal_value + stone_val + making_val

        gst_percentage = _to_decimal(rate.gst_percentage, Decimal('3.0')) if (rate and rate.gst_percentage) else Decimal('3.0')

        # If manual price and no breakdown fields are populated, keep direct manual price
        existing_manual_gst = _to_decimal(self.gst)
        existing_manual_price = _to_decimal(self.price)
        if self.is_manual_price and taxable_amount == Decimal('0') and existing_manual_gst == Decimal('0') and existing_manual_price > Decimal('0'):
            self.total_price = _quantize_money(existing_manual_price)
            self.price = self.total_price
        else:
            if self.is_manual_price and existing_manual_gst > Decimal('0'):
                calculated_gst = _quantize_money(existing_manual_gst)
            else:
                calculated_gst = _quantize_money((taxable_amount * gst_percentage) / Decimal('100'))
                self.gst = calculated_gst

            self.total_price = _quantize_money(taxable_amount + calculated_gst)
            self.price = self.total_price

        if save:
            if not self.pk:
                super().save()
            else:
                super().save(update_fields=list(self.RATE_DERIVED_FIELDS))

    def save(self, *args, **kwargs):
        """
        Automatically calculate total_price and keep price synced.
        """
        self.recalculate_price(save=False)
        super().save(*args, **kwargs)

    @property
    def purity(self):
        """Return active purity string for display in cards and quick view."""
        if self.metal_type == 'GOLD':
            return self.gold_purity or ''
        if self.metal_type == 'SILVER':
            return self.get_silver_purity_display() if self.silver_purity else ''
        if self.metal_type == 'PLATINUM':
            return self.get_platinum_purity_display() if self.platinum_purity else ''
        return ''

    @property
    def weight(self):
        """Return primary display weight in grams."""
        for w in (self.net_weight, self.gross_weight, self.gold_weight, self.silver_weight, self.platinum_weight):
            if w and _to_decimal(w) > Decimal('0'):
                return w
        return Decimal('0')

    @property
    def effective_gross_weight(self):
        if self.gross_weight and _to_decimal(self.gross_weight) > Decimal('0'):
            return self.gross_weight
        return self.weight

    @property
    def effective_net_weight(self):
        if self.net_weight and _to_decimal(self.net_weight) > Decimal('0'):
            return self.net_weight
        for w in (self.gold_weight, self.silver_weight, self.platinum_weight, self.gross_weight):
            if w and _to_decimal(w) > Decimal('0'):
                return w
        return Decimal('0')

    @property
    def effective_making_per_gram(self):
        """Returns manually set making_per_gram, or calculates it from making_charges / weight."""
        if self.making_per_gram and float(self.making_per_gram) > 0:
            return float(self.making_per_gram)
        weight = float(self.net_weight or self.gross_weight or self.gold_weight or self.silver_weight or self.platinum_weight or 0)
        making = float(self.making_charges or 0)
        if weight > 0 and making > 0:
            return making / weight
        return 0

    def get_badge_color(self):
        colors = {
            'NEW': 'success',
            'SALE': 'danger',
            'BEST': 'warning',
            'TRENDING': 'info',
        }
        return colors.get(self.badge, 'secondary')

    def image_url(self):
        if self.image:
            return self.image.url
        return '/static/shop/images/placeholder.jpg'

    def get_absolute_url(self):
        """Direct link to jewellery detail page."""
        return reverse("product_detail", args=[str(self.id)])


# -----------------------------
# PRODUCT IMAGE MODEL
# -----------------------------
class ProductImage(models.Model):
    product = models.ForeignKey(Product, related_name='images', on_delete=models.CASCADE)
    image = models.ImageField(
        upload_to=SafeUploadPath('jewellery/gallery'),
        max_length=255,
        validators=[validate_image_upload],
    )
    alt_text = models.CharField(max_length=255, blank=True, null=True)

    class Meta:
        db_table = 'shop_jewelleryimage'

    def __str__(self):
        prod_name = self.product.name if self.product else "No Product"
        return f"Image for {prod_name}"





# -----------------------------
# WISHLIST MODEL
# -----------------------------
class Wishlist(models.Model):
    user = models.ForeignKey(User, on_delete=models.SET_NULL, blank=True, null=True, related_name="wishlist")
    product = models.ForeignKey(Product, on_delete=models.SET_NULL, blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('user', 'product')
        ordering = ['-created_at']

    def __str__(self):
        u_name = self.user.username if self.user else "Anonymous"
        p_name = self.product.name if self.product else "No Product"
        return f"{u_name} - {p_name}"

    def added_time(self):
        return self.created_at.strftime("%b %d, %Y")



# -----------------------------
# METAL RATE MODEL (Today's Rates)
# -----------------------------
class MetalRate(models.Model):
    METAL_CHOICES = [
        ("GOLD_24K", "24K Gold"),
        ("GOLD_22K", "22K Gold"),
        ("GOLD_18K", "18K Gold"),
        ("GOLD_14K", "14K Gold"),
        ("GOLD_9K", "9K Gold"),
        ("SILVER", "92.5 Silver Jewellery"),
        ("SILVER_70", "70% Silver Jewellery"),
        ("SILVER_50", "50% Silver Jewellery"),
    ]
    MAKING_CHOICES = [
        ("FIXED", "Fixed (₹/g)"),
        ("PERCENTAGE", "Percentage (%)"),
    ]
    
    metal_type = models.CharField(
        max_length=50, 
        unique=True,
        blank=True,
        null=True,
        help_text="Enter metal rate code (e.g. GOLD_24K, GOLD_22K, GOLD_18K, GOLD_14K, GOLD_9K, SILVER_999, SILVER_STERLING, SILVER, PLATINUM)."
    )
    purity = models.DecimalField(
        max_digits=5, 
        decimal_places=2, 
        default=0.0,
        blank=True,
        null=True
    )
    rate_per_gram = models.DecimalField(
        max_digits=12, 
        decimal_places=2, 
        default=0.0,
        blank=True,
        null=True
    )
    making_charge = models.DecimalField(
        max_digits=10, 
        decimal_places=2, 
        default=0.0
    )
    making_type = models.CharField(
        max_length=20, 
        choices=MAKING_CHOICES, 
        default="FIXED"
    )
    gst_percentage = models.DecimalField(
        max_digits=5, 
        decimal_places=2, 
        default=3.0
    )
    status = models.BooleanField(default=True, help_text="Show this metal rate block on frontend")
    show_making_charge = models.BooleanField(default=True, help_text="Show making charge value on frontend")
    show_gst = models.BooleanField(default=True, help_text="Show GST calculation on frontend")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        verbose_name_plural = "Metal Rates"
        ordering = ["metal_type"]

    def __str__(self):
        return f"{self.get_metal_type_display()} - ₹{self.rate_per_gram}/g"

    @classmethod
    def get_ordered_rates(cls, qs=None):
        """
        Returns MetalRate queryset ordered logically:
        All Gold rates sorted by purity descending (24K -> 22K -> 20K -> 18K -> 14K -> 12K -> 9K),
        followed by Silver rates, Platinum, and any others.
        """
        from django.db.models import Q, Case, When, Value, IntegerField
        if qs is None:
            qs = cls.objects.filter(status=True)
        return qs.annotate(
            metal_category=Case(
                When(Q(metal_type__icontains='GOLD'), then=Value(1)),
                When(Q(metal_type__icontains='SILVER'), then=Value(2)),
                When(Q(metal_type__icontains='PLATINUM'), then=Value(3)),
                default=Value(4),
                output_field=IntegerField(),
            )
        ).order_by('metal_category', '-purity')
    
    def get_metal_type_display(self):
        if not self.metal_type:
            return ""
        # Return the display name from choices if available
        for choice in self.METAL_CHOICES:
            if choice[0] == self.metal_type:
                return choice[1]
        
        # Parse dynamically (e.g. GOLD_14K -> 14K Gold, SILVER_999 -> 999 Silver)
        parts = self.metal_type.split('_')
        if len(parts) == 2:
            metal, purity = parts
            return f"{purity} {metal.capitalize()}"
        return self.metal_type.replace('_', ' ').title()

    def get_matching_products(self):
        """
        Products whose prices depend on this MetalRate row.

        Gold rates (GOLD_22K, GOLD_18K, ...) match Gold products of that purity.
        Silver rates match Silver products: a generic SILVER row updates all
        Silver products; SILVER_<purity> updates only that purity.
        Manual-price products are excluded so daily rates cannot overwrite them.
        """
        if not self.metal_type:
            return Product.objects.none()

        if self.metal_type.startswith('GOLD_'):
            purity = self.metal_type.replace('GOLD_', '')
            qs = Product.objects.filter(metal_type='GOLD', gold_purity=purity)
        elif self.metal_type.startswith('SILVER'):
            purity = self.metal_type.replace('SILVER_', '')
            if purity == 'SILVER':
                qs = Product.objects.filter(metal_type='SILVER')
            else:
                qs = Product.objects.filter(metal_type='SILVER', silver_purity=purity)
        elif self.metal_type.startswith('PLATINUM'):
            purity = self.metal_type.replace('PLATINUM_', '')
            if purity == 'PLATINUM':
                qs = Product.objects.filter(metal_type='PLATINUM')
            else:
                qs = Product.objects.filter(metal_type='PLATINUM', platinum_purity=purity)
        else:
            return Product.objects.none()

        return qs.exclude(is_manual_price=True)

    def recalculate_matching_products(self):
        """
        Recalculate prices for matching products and persist ONLY derived price fields.

        Production safety:
        - Never delete, create, flush, or replace products/categories/media.
        - Never UPDATE columns outside Product.RATE_DERIVED_FIELDS.
        - Existing product rows keep the same primary keys.
        """
        derived_fields = list(Product.RATE_DERIVED_FIELDS)
        allowed = frozenset(Product.RATE_DERIVED_FIELDS)
        if frozenset(derived_fields) != allowed:
            raise ValueError("Refusing product update: field list is not the rate-derived allowlist.")

        batch = []
        batch_size = 250
        for product in self.get_matching_products().iterator(chunk_size=batch_size):
            product.recalculate_price(save=False)
            batch.append(product)
            if len(batch) >= batch_size:
                Product.objects.bulk_update(batch, derived_fields, batch_size=batch_size)
                batch = []
        if batch:
            Product.objects.bulk_update(batch, derived_fields, batch_size=batch_size)

    def clean(self):
        super().clean()
        errors = {}
        for field_name in ('purity', 'rate_per_gram', 'making_charge', 'gst_percentage'):
            val = getattr(self, field_name, None)
            if val is not None and _to_decimal(val) < Decimal('0'):
                errors[field_name] = "Value cannot be negative."
        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        with transaction.atomic():
            super().save(*args, **kwargs)
            self.recalculate_matching_products()





# -----------------------------
# POPUP MESSAGE MODEL
# -----------------------------
class PopupMessage(models.Model):
    title = models.CharField(max_length=255, blank=True, null=True)
    message = models.TextField(blank=True, null=True)
    poster_image = models.ImageField(upload_to=SafeUploadPath('popup_posters'), max_length=255, blank=True, null=True, help_text="Upload discount poster image", validators=[validate_image_upload])
    status = models.BooleanField(default=True)
    show_on_refresh = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    # Layout Customizations
    show_title = models.BooleanField(default=True, help_text="Toggle title visibility")
    show_message = models.BooleanField(default=True, help_text="Toggle message text visibility")
    show_poster_image = models.BooleanField(default=True, help_text="Toggle poster image visibility")
    show_rates_grid = models.BooleanField(default=True, help_text="Toggle daily rates grid inside popup")
    
    # Custom Action Buttons & Links
    show_shop_button = models.BooleanField(default=True, help_text="Toggle Shop button visibility")
    shop_button_text = models.CharField(max_length=50, default="Shop", help_text="Text for Shop button")
    shop_button_url = models.CharField(max_length=255, default="/shop/", help_text="URL path for Shop button")
    
    show_rates_button = models.BooleanField(default=True, help_text="Toggle Rates button visibility")
    rates_button_text = models.CharField(max_length=50, default="Rates", help_text="Text for Rates button")
    rates_button_url = models.CharField(max_length=255, default="/live-rates/", help_text="URL path for Rates button")
    
    show_calc_button = models.BooleanField(default=True, help_text="Toggle Calculator button visibility")
    calc_button_text = models.CharField(max_length=50, default="Calc", help_text="Text for Calculator button")
    calc_button_url = models.CharField(max_length=255, default="#live-calculator", help_text="URL path/anchor for Calculator button")
    
    class Meta:
        verbose_name_plural = "Popup Messages"
        ordering = ["-created_at"]

    def __str__(self):
        return self.title or "Untitled Popup Message"


# -----------------------------
# TESTIMONIAL MODEL
# -----------------------------
class Testimonial(models.Model):
    name = models.CharField(max_length=100, blank=True, null=True)
    rating = models.PositiveIntegerField(default=5, blank=True, null=True)
    message = models.TextField(blank=True, null=True)
    designation = models.CharField(max_length=100, blank=True, default="Verified Buyer")
    image = models.ImageField(upload_to=SafeUploadPath('testimonials'), max_length=255, blank=True, null=True, help_text="Optional product/customer image uploaded with feedback", validators=[validate_image_upload])
    created_at = models.DateTimeField(auto_now_add=True)
    is_approved = models.BooleanField(default=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        name_display = self.name if self.name else "Anonymous"
        return f"{name_display} - {self.rating} stars"


# -----------------------------
# SIGNATURE COLLECTION SECTION MODEL
# -----------------------------
class SignatureCollection(models.Model):
    title = models.CharField(max_length=200, blank=True, null=True, help_text="Section title for Signature Collection")
    subtitle = models.TextField(blank=True, null=True, help_text="Section subtitle/description")
    is_active = models.BooleanField(default=True, help_text="Show this section on homepage")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name_plural = "Signature Collections"
        ordering = ['-created_at']

    def __str__(self):
        return self.title or "Signature Collection Section"


class SignatureCollectionItem(models.Model):
    collection = models.ForeignKey(SignatureCollection, related_name='items', on_delete=models.CASCADE)
    title = models.CharField(max_length=200, blank=True, null=True, help_text="Item title")
    description = models.TextField(blank=True, null=True, help_text="Short description for this item")
    image = models.ImageField(upload_to=SafeUploadPath('signature_collection'), max_length=255, blank=True, null=True, help_text="Image for this signature collection item", validators=[validate_image_upload])
    sort_order = models.IntegerField(default=0, help_text="Order of display (lower numbers first)")
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ['sort_order', '-id']

    def __str__(self):
        return self.title or f"Signature Item {self.id}"

    def image_url(self):
        if self.image:
            return self.image.url
        return '/static/shop/images/placeholder.jpg'


# -----------------------------
# REEL MODEL
# -----------------------------
class Reel(models.Model):
    title = models.CharField(max_length=200, blank=True)
    video = models.FileField(upload_to=SafeUploadPath('reels'), max_length=255, blank=True, null=True, validators=[validate_video_upload])
    cover_image = models.ImageField(upload_to=SafeUploadPath('reels/covers'), max_length=255, blank=True, null=True, validators=[validate_image_upload])
    created_at = models.DateTimeField(auto_now_add=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return self.title or f"Reel {self.id}"


