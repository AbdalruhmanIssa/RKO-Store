from django.db import models
from common.models import BaseModel, BaseQuerySet
from django.core.validators import MinValueValidator,MaxValueValidator
from decimal import ROUND_HALF_UP, Decimal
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


# Module level and ABOVE Product (Python runs top to bottom; Product uses it below).
# Subclasses BaseQuerySet, so .active() is inherited and still chainable.
class ProductQuerySet(BaseQuerySet):
    def visible(self):
        # What customers may see: the product AND its category are active,
        # and the brand is either missing or active.
        return (self.active()
                .filter(category__status=Category.Status.ACTIVE)
                # brand is nullable: a plain brand__status filter would drop brandless products
                # (SQL: NULL = 'active' is not true), so allow "no brand" explicitly
                .filter(Q(brand__isnull=True) | Q(brand__status=Brand.Status.ACTIVE)))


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
    # Phase 6: the average review rate (0.00 = no reviews yet) and the number of reviews.
    # Stored, not computed per request: lists stay at a fixed query count, and ?ordering=-rate
    # is a plain ORDER BY. Only reviews/services.py writes them, after each review change.
    # (= a denormalized column you'd keep in step from a service in EF Core.)
    rate = models.DecimalField(max_digits=3, decimal_places=2, default=0,
                               validators=[MinValueValidator(Decimal('0')), MaxValueValidator(Decimal('5'))])
    reviews_count = models.PositiveIntegerField(default=0)
    # Replaces the `objects` inherited from BaseModel: keeps .active(), adds .visible()
    objects = ProductQuerySet.as_manager()

    class Meta:
        ordering = ['name']
        constraints = [
            models.CheckConstraint(condition=Q(price__gt=0), name='product_price_gt_0'),
            models.CheckConstraint(condition=Q(discount__gte=0) & Q(discount__lte=100),
                                   name='product_discount_0_100'),
            models.CheckConstraint(condition=Q(rate__gte=0) & Q(rate__lte=5), name='product_rate_0_5'),
        ]

    def __str__(self):
        return self.name

    # @property = C# get-only property (public decimal FinalPrice => ...).
    # Computed per instance from self's values; not a DB column, so no filter(final_price=...).
    @property
    def final_price(self):
        # ROUND_HALF_UP, like Postgres ROUND(): the cart computes this same price in the DB.
        # Python's default is banker's rounding (5.005 -> 5.00, Postgres says 5.01).
        return (self.price * (100 - self.discount) / 100).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)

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
