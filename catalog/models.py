from django.db import models
from common.models import BaseModel
from django.core.validators import MinValueValidator,MaxValueValidator
from decimal import Decimal
from django.db.models import Q
class Category(BaseModel):
    name = models.CharField(max_length=100, unique=True)
    class Meta:#like a configuration for the model, it allows you to specify things like ordering and verbose name
        ordering = ['name']#so that the categories are ordered by name in the admin panel. 
        verbose_name_plural = 'Categories'#other wise it will be Categorys in the admin panel

    def __str__(self):
        return self.name

class Brand(BaseModel):
    name = models.CharField(max_length=100, unique=True)
    main_image= models.ImageField(upload_to='brands/')
    class Meta:
        ordering = ['name']
    def __str__(self):
        return self.name

class Product(BaseModel):
    name = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    # No default: a product must be given a real price
    price = models.DecimalField(max_digits=10, decimal_places=2,
                                validators=[MinValueValidator(Decimal('0.01'))])
    # Percentage 0–100; default 0 = no discount
    discount = models.DecimalField(max_digits=5, decimal_places=2, default=0,
                                   validators=[MinValueValidator(Decimal('0')), MaxValueValidator(Decimal('100'))])
    quantity = models.PositiveIntegerField(default=0)
    main_image = models.ImageField(upload_to='products/')
    # related_name names the REVERSE side: category.products.all() / brand.products.all()
    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name='products')
    brand = models.ForeignKey(Brand, on_delete=models.SET_NULL,
                              null=True, blank=True, related_name='products')

    class Meta:
        ordering = ['name']
        constraints = [
            models.CheckConstraint(condition=Q(price__gt=0), name='product_price_gt_0'),
            models.CheckConstraint(condition=Q(discount__gte=0) & Q(discount__lte=100),
                                   name='product_discount_0_100'),
        ]

    def __str__(self):
        return self.name

# Plain models.Model, not BaseModel: an image is part of its product (no status/timestamps of its own)
class ProductImage(models.Model):
    # FK named after what it points TO (product -> product_id column);
    # related_name names the reverse side: product.images.all()
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name='images')
    image = models.ImageField(upload_to='products/images/')

    class Meta:
        ordering = ['id']

    def __str__(self):
        # self.image.name = the stored path, e.g. 'products/images/front.png'
        return self.image.name
