from django.core.exceptions import ValidationError as DjangoValidationError
from django.contrib.auth.password_validation import validate_password  
from rest_framework import serializers
from accounts.models import User



class RegisterSerializer(serializers.ModelSerializer):
    
    email = serializers.EmailField()

    class Meta:
        model = User
        fields = ['id', 'email', 'username', 'password', 'role','full_name','city','street']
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
        fields = ['id', 'email', 'username', 'role','full_name','city','street']
        read_only_fields = ['email', 'username', 'role']


class ForgotPasswordSerializer(serializers.Serializer):
    email = serializers.EmailField()