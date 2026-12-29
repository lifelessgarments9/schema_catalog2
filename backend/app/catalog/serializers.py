from rest_framework import serializers

from app.catalog.models import Category, Device


class CategorySerializer(serializers.ModelSerializer):
    specifications = serializers.SlugRelatedField(many=True,read_only=True,slug_field="name")

    class Meta:
        model = Category
        fields = ["id", "name", "specifications"]


class DeviceSerializer(serializers.ModelSerializer):
    category_name = serializers.CharField(source="category.name", read_only=True)
    image = serializers.ImageField(required=False)
    documentation = serializers.FileField(required=False)

    class Meta:
        model = Device
        exclude = ("embedding", "doc_text")
