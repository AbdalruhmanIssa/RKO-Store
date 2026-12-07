from django.db import models
from django.contrib.auth.models import AbstractUser


class User(AbstractUser):
    
  
   
    class Role(models.TextChoices):
        CUSTOMER = 'customer', 'Customer'
        ADMIN = 'admin', 'Admin'
        SUPERADMIN = 'superadmin', 'Super Admin'
       
    full_name = models.CharField(max_length=255, blank=True)
    city = models.CharField(max_length=100, blank=True)
    street = models.CharField(max_length=255, blank=True)
    
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.CUSTOMER)
    
    email = models.EmailField("email address", unique=True,blank=False)   
    USERNAME_FIELD = "email"      
    REQUIRED_FIELDS = ["username"]
    def __str__(self):
        return self.username
