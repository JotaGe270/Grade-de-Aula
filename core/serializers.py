from django.db import transaction
from rest_framework import serializers
from rest_framework.authtoken.models import Token

from .models import Course, Professor, Room, ScheduleProposal, Slot, Subject, User


class UserSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, required=False)
    professor_id = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = ["id", "first_name", "email", "role", "is_active", "password", "professor_id"]

    def get_professor_id(self, obj):
        try:
            return obj.professor.id
        except Professor.DoesNotExist:
            return None

    def validate_role(self, value):
        if value == User.Role.PROFESSOR:
            raise serializers.ValidationError("Professores são criados em Professores.")
        return value

    def validate_email(self, value):
        value = value.strip()
        qs = User.objects.filter(email__iexact=value)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("Já existe usuário com este e-mail.")
        return value

    def create(self, validated_data):
        password = validated_data.pop("password", None)
        if not password:
            raise serializers.ValidationError({"password": "Obrigatório."})
        return User.objects.create_user(
            username=validated_data["email"],
            password=password,
            **validated_data,
        )

    def update(self, instance, validated_data):
        password = validated_data.pop("password", None)
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        if "email" in validated_data:
            instance.username = validated_data["email"]
        if validated_data.get("is_active") is False:
            Token.objects.filter(user=instance).delete()
        if password:
            instance.set_password(password)
        instance.save()
        return instance


class CourseSerializer(serializers.ModelSerializer):
    coordinator = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.filter(role=User.Role.COORDINATOR),
        allow_null=True,
        required=False,
    )
    coordinator_name = serializers.CharField(source="coordinator.first_name", read_only=True, default="")

    class Meta:
        model = Course
        fields = ["id", "name", "code", "description", "coordinator", "coordinator_name", "is_active"]


class SubjectSerializer(serializers.ModelSerializer):
    course_name = serializers.CharField(source="course.name", read_only=True)
    professors = serializers.PrimaryKeyRelatedField(many=True, read_only=True)
    preferred_days = serializers.ListField(
        child=serializers.IntegerField(min_value=0, max_value=5),
        required=False,
    )

    class Meta:
        model = Subject
        fields = [
            "id", "name", "code", "course", "course_name", "student_count",
            "weekly_lessons", "lesson_minutes", "preferred_days", "professors", "is_active",
        ]

    def validate_course(self, course):
        user = self.context["request"].user
        if user.role == User.Role.COORDINATOR and course.coordinator_id != user.id:
            raise serializers.ValidationError("Este curso não está sob sua responsabilidade.")
        return course


class ProfessorSerializer(serializers.ModelSerializer):
    full_name = serializers.CharField(source="user.first_name")
    email = serializers.EmailField(source="user.email")
    user_role = serializers.CharField(source="user.role", read_only=True)
    password = serializers.CharField(write_only=True, required=False)
    subjects = serializers.PrimaryKeyRelatedField(
        many=True, queryset=Subject.objects.all(), required=False
    )
    availability_count = serializers.SerializerMethodField()
    availability_slots = serializers.SerializerMethodField()

    class Meta:
        model = Professor
        fields = [
            "id", "full_name", "email", "user_role", "password",
            "institutional_id", "max_weekly_hours", "subjects",
            "availability_count", "availability_slots", "is_active",
        ]

    def get_availability_count(self, obj):
        return obj.availability.count()

    def get_availability_slots(self, obj):
        return [a.slot_id for a in obj.availability.all()]

    def validate_email(self, value):
        value = value.strip()
        qs = User.objects.filter(email__iexact=value)
        if self.instance:
            qs = qs.exclude(pk=self.instance.user_id)
        if qs.exists():
            raise serializers.ValidationError("Já existe usuário com este e-mail.")
        return value

    def validate_subjects(self, subjects):
        if any(not subj.is_active for subj in subjects):
            raise serializers.ValidationError("Disciplina inativa.")
        return subjects

    @transaction.atomic
    def create(self, validated_data):
        user_data = validated_data.pop("user")
        password = validated_data.pop("password", None)
        subjects = validated_data.pop("subjects", [])
        if not password:
            raise serializers.ValidationError({"password": "Obrigatório."})
        user = User.objects.create_user(
            username=user_data["email"],
            email=user_data["email"],
            first_name=user_data["first_name"],
            password=password,
            role=User.Role.PROFESSOR,
        )
        professor = Professor.objects.create(user=user, **validated_data)
        professor.subjects.set(subjects)
        return professor

    @transaction.atomic
    def update(self, instance, validated_data):
        user_data = validated_data.pop("user", {})
        password = validated_data.pop("password", None)
        subjects = validated_data.pop("subjects", None)
        user = instance.user
        if "first_name" in user_data:
            user.first_name = user_data["first_name"]
        if "email" in user_data:
            user.email = user.username = user_data["email"]
        if password:
            user.set_password(password)
        if "is_active" in validated_data:
            user.is_active = validated_data["is_active"]
        user.save()
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        instance.save()
        if subjects is not None:
            instance.subjects.set(subjects)
        return instance


class RoomSerializer(serializers.ModelSerializer):
    class Meta:
        model = Room
        fields = "__all__"


class SlotSerializer(serializers.ModelSerializer):
    class Meta:
        model = Slot
        fields = "__all__"

    def validate(self, data):
        weekday = data.get("weekday", getattr(self.instance, "weekday", None))
        start = data.get("start", getattr(self.instance, "start", None))
        end = data.get("end", getattr(self.instance, "end", None))
        if start and end and end <= start:
            raise serializers.ValidationError("O fim deve ser depois do início.")
        if weekday is not None and start and end:
            qs = Slot.objects.filter(weekday=weekday, start__lt=end, end__gt=start)
            if self.instance:
                qs = qs.exclude(pk=self.instance.pk)
            if qs.exists():
                raise serializers.ValidationError(
                    "Já existe um horário com sobreposição neste dia da semana."
                )
        return data


class ScheduleProposalSerializer(serializers.ModelSerializer):
    createdAt = serializers.DateTimeField(source="created_at", read_only=True)
    by = serializers.CharField(source="by_name", read_only=True)
    course_name = serializers.CharField(source="course.name", read_only=True, default="")

    class Meta:
        model = ScheduleProposal
        fields = [
            "id", "createdAt", "by", "course", "course_name", "scope", "algorithm",
            "status", "total", "alloc", "pending", "slots", "metrics",
        ]
        read_only_fields = [
            "id", "createdAt", "by", "course_name", "scope", "algorithm",
            "status", "total", "alloc", "pending", "slots", "metrics",
        ]
