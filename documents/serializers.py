from pathlib import Path

from django.conf import settings
from rest_framework import serializers

from documents import services


# Request: the upload. Only checks the input; reading the file is the service's job.
# C#: an IFormFile parameter plus the [FileExtensions] / size checks of a FluentValidation validator.
class DocumentUploadSerializer(serializers.Serializer):
    # FileField already rejects a missing or empty file (allow_empty_file=False)
    file = serializers.FileField()

    def validate_file(self, file):
        limit = settings.DOCUMENT_MAX_UPLOAD_SIZE
        if file.size > limit:
            raise serializers.ValidationError(
                f'The file is too big. The limit is {limit / 1024 / 1024:g} MB.', code='too_big')

        # 'SCAN.PDF' -> 'pdf'. .doc (Word 97-2003) is a different, binary format: not supported.
        extension = Path(file.name).suffix.lower().lstrip('.')
        if extension not in (services.PDF, services.DOCX):
            raise serializers.ValidationError('Only .pdf and .docx files are supported.', code='unsupported_type')

        # The name is only a claim: check the bytes too, so a renamed file can't get through.
        if services.detect_file_type(file) != extension:
            raise serializers.ValidationError(
                f'The file content does not match its .{extension} extension.', code='type_mismatch')
        return file


# Response: never validated, only used to shape the JSON and to document it in Swagger.
class ExtractedTextSerializer(serializers.Serializer):
    filename = serializers.CharField()
    file_type = serializers.ChoiceField(choices=[services.PDF, services.DOCX])
    page_count = serializers.IntegerField(allow_null=True, help_text='null for .docx (Word has no fixed pages)')
    ocr_used = serializers.BooleanField()
    page_methods = serializers.ListField(
        child=serializers.ChoiceField(choices=[services.TEXT, services.OCR, services.NONE]),
        help_text='PDF only: how each page was read (none = no text found)')
    text = serializers.CharField()
    warnings = serializers.ListField(child=serializers.CharField())
