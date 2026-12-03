from django.db import models
from common.models import BaseModel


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