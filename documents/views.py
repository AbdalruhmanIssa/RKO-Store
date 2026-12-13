from drf_spectacular.utils import extend_schema
from rest_framework.parsers import MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from common.permissions import IsAdminRole
from documents import services
from documents.serializers import DocumentUploadSerializer, ExtractedTextSerializer


# POST /api/admin/documents/extract-text/   (multipart/form-data, field: file)
# A plain APIView: there is no model, so no ViewSet / queryset.
# C#: [HttpPost("extract-text")] public IActionResult Extract([FromForm] IFormFile file)
class ExtractTextView(APIView):
    permission_classes = [IsAdminRole]
    # Only multipart (= [FromForm]): a JSON body can't carry a file, so it gets 415.
    # Also tells Swagger to show a file picker.
    parser_classes = [MultiPartParser]

    @extend_schema(request=DocumentUploadSerializer, responses=ExtractedTextSerializer)
    def post(self, request):
        upload = DocumentUploadSerializer(data=request.data)
        upload.is_valid(raise_exception=True)
        result = services.extract_text(upload.validated_data['file'])
        # 200, not 201: nothing is created
        return Response(ExtractedTextSerializer(result).data)
