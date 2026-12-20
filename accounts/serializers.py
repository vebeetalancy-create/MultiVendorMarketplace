from rest_framework import serializers
from .models import User, VendorProfile
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer


class AdminRegistrationSerializer(serializers.ModelSerializer):

    password = serializers.CharField(write_only=True)

    class Meta:
        model = User
        fields = ['username', 'email', 'password', 'phone']

    def create(self, validated_data):
        user = User.objects.create_user(
            user_type='admin',
            is_staff=True,
            **validated_data
        )
        return user

class CustomTokenObtainPairSerializer(TokenObtainPairSerializer):

    @classmethod
    def get_token(cls, user):
        token = super().get_token(user)

        token['username'] = user.username
        token['user_type'] = user.user_type

        return token


class CustomerRegistrationSerializer(serializers.ModelSerializer):

    password = serializers.CharField(write_only=True)

    class Meta:
        model = User
        fields = [
            'username',
            'email',
            'password',
            'phone',
        ]

    def create(self, validated_data):
        user = User.objects.create_user(
            user_type='customer',
            **validated_data
        )
        return user



class VendorRegistrationSerializer(serializers.ModelSerializer):

    password = serializers.CharField(write_only=True)

    business_name = serializers.CharField(write_only=True)
    business_description = serializers.CharField(
        required=False,
        allow_blank=True,
        write_only=True
    )
    business_address = serializers.CharField(write_only=True)

    class Meta:
        model = User
        fields = [
            'username',
            'email',
            'password',
            'phone',
            'business_name',
            'business_description',
            'business_address',
        ]

    def create(self, validated_data):

        business_name = validated_data.pop('business_name')
        business_description = validated_data.pop(
            'business_description', ''
        )
        business_address = validated_data.pop('business_address')

        user = User.objects.create_user(
            user_type='vendor',
            **validated_data
        )

        VendorProfile.objects.create(
            user=user,
            business_name=business_name,
            business_description=business_description,
            business_address=business_address,
        )

        return user

