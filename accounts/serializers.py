from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from accounts import services as accounts_services
from accounts.models import User


class RegisterSerializer(serializers.ModelSerializer):
    email = serializers.EmailField()

    class Meta:
        model = User
        fields = ['id', 'email', 'username', 'password', 'role', 'full_name', 'city', 'street']
        read_only_fields = ['role']
        extra_kwargs = {'password': {'write_only': True}}

    def validate_email(self, value):
        if User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError('This email is already registered.', code='unique')
        return value

    def validate(self, attrs):
        user = User(**{key: value for key, value in attrs.items() if key != 'password'})
        try:
            validate_password(attrs['password'], user=user)
        except DjangoValidationError as exc:
            errors = serializers.as_serializer_error(exc)['non_field_errors']
            raise serializers.ValidationError({'password': errors})
        return attrs


class ProfileSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ['id', 'email', 'username', 'role', 'full_name', 'city', 'street']
        read_only_fields = ['email', 'username', 'role']


class ForgotPasswordSerializer(serializers.Serializer):
    email = serializers.EmailField()


class ResetPasswordSerializer(serializers.Serializer):
    uid = serializers.CharField()
    token = serializers.CharField()
    new_password = serializers.CharField()

    def validate(self, attrs):
        # 1. The link first: the password check below needs to know whose password it is.
        user = accounts_services.user_from_reset_link(attrs['uid'], attrs['token'])
        if user is None:
            raise serializers.ValidationError('This reset link is invalid or has expired.', code='invalid_link')
        # 2. Same validators as register; errors go under 'new_password', not 'non_field_errors'.
        try:
            validate_password(attrs['new_password'], user=user)
        except DjangoValidationError as exc:
            errors = serializers.as_serializer_error(exc)['non_field_errors']
            raise serializers.ValidationError({'new_password': errors})
        attrs['user'] = user                     # handed to the view through validated_data
        return attrs


# ---------- Phase 7: user management ----------

# Output only (= AY Shop's UserDTO). No password hash, no Django staff flags.
class AdminUserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ['id', 'email', 'username', 'full_name', 'city', 'street', 'role', 'is_active', 'date_joined']
        read_only_fields = fields


# INPUT for PATCH /api/admin/users/<id>/role/ (= AY Shop's ChangeRoleRequest).
# SuperAdmin is not a choice: SuperAdmins are made from the command line, never through the API.
class ChangeRoleSerializer(serializers.Serializer):
    ASSIGNABLE_ROLES = [User.Role.CUSTOMER, User.Role.ADMIN]

    role = serializers.ChoiceField(choices=[(role.value, role.label) for role in ASSIGNABLE_ROLES])
