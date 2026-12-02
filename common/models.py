from django.db import models


# FIX 1: the QuerySet lives at module level, not nested inside BaseModel.
# Why: a nested class can't see its sibling nested classes by name (Python
# doesn't look up names in the enclosing class body), and Django never looks
# for querysets inside a model. Module level = like a top-level C# class.
#
# FIX 2: it subclasses models.QuerySet and is named like one (CapWords).
# A QuerySet is the lazy query (= IQueryable<T>); methods on it are chainable
# filters (= IQueryable extension methods). It is NOT a manager.
class BaseQuerySet(models.QuerySet):
    def active(self):
        # self.model is the concrete model this query is for (Category, Brand...).
        # Status is inherited by every child, so self.model.Status works for all.
        return self.filter(status=self.model.Status.ACTIVE)


class BaseModel(models.Model):
    # FIX 3: choices class first, then fields (Django model style guide order:
    # choices -> fields -> managers -> Meta -> __str__ -> other methods).
    class Status(models.TextChoices):
        ACTIVE = 'active', 'Active'
        INACTIVE = 'inactive', 'Inactive'

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.ACTIVE)

    # FIX 4: the manager is a class attribute named `objects` on the model.
    # Before, `objects = ...` was a local variable inside get_queryset, so
    # Category kept Django's plain default Manager (no .active()) -> the
    # "'Manager' object has no attribute 'active'" failure.
    # as_manager() builds a Manager (= DbSet<T>) that exposes BaseQuerySet's
    # methods, so both Category.objects.active() and
    # Category.objects.filter(...).active() work.
    # Managers on an abstract model are inherited, so Brand/Product get it too.
    #
    # REMOVED: `class BaseModelManager(models.Model)`. Anything that subclasses
    # models.Model is a database table, so makemigrations wanted to create a
    # "common_basemodelmanager" table. A custom manager would subclass
    # models.Manager instead, but as_manager() means we don't need one at all.
    #
    # Note: we do NOT override get_queryset to hide inactive rows (the EF
    # HasQueryFilter habit). The admin must still see inactive categories to
    # re-activate them; customer views call .active() explicitly.
    objects = BaseQuerySet.as_manager()

    class Meta:
        abstract = True
