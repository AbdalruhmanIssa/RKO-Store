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

    # Phase 7: who may manage whom (block, unblock, change role). A higher rank manages a lower
    # one only, never an equal: an Admin manages customers, a SuperAdmin manages admins and
    # customers, nobody manages a SuperAdmin, and nobody manages themselves.
    # A pure rule like Order.can_change_to(); common.permissions.CanManageUser calls it.
    RANKS = {Role.CUSTOMER: 0, Role.ADMIN: 1, Role.SUPERADMIN: 2}

    def outranks(self, other):
        return self.RANKS.get(self.role, 0) > self.RANKS.get(other.role, 0)
