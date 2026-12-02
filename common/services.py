#If obj.status is Active, set it to Inactive; otherwise set it to Active. Use obj.Status.ACTIVE / obj.Status.INACTIVE, the same idea as self.model.Status in BaseQuerySet, so it works for any model.
#Save with update_fields listing both status and updated_at.
#Return obj.
#asp type shi serivce

from common.models import BaseModel


def toggle_status(obj: BaseModel) -> BaseModel:
    if obj.status == obj.Status.ACTIVE:
        obj.status = obj.Status.INACTIVE
    else:
        obj.status = obj.Status.ACTIVE
    obj.save(update_fields=['status', 'updated_at'])
    return obj