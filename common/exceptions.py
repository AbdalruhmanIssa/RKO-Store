from django.db.models import ProtectedError
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import exception_handler


# Registered in settings.REST_FRAMEWORK['EXCEPTION_HANDLER'].
# C#: an IExceptionFilter / UseExceptionHandler that maps exception types to status codes.
def api_exception_handler(exc, context):
    # on_delete=PROTECT blocked the delete (e.g. a category that still has products)
    if isinstance(exc, ProtectedError):
        count = len(exc.protected_objects)  # the rows that block the delete
        return Response(
            {'detail': f'Cannot delete: {count} related record(s) still use it.'},
            status=status.HTTP_400_BAD_REQUEST,
        )
    # Everything else (ValidationError, NotFound, PermissionDenied...): DRF's normal handling
    return exception_handler(exc, context)
