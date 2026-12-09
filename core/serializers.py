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


def _fmt_minutes(minutes):
    minutes = max(0, int(minutes))
    hours, rem = divmod(minutes, 60)
    if rem:
        return f"{hours}h {rem}min" if hours else f"{rem}min"
    return f"{hours}h"


class CourseSerializer(serializers.ModelSerializer):
    coordinator = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.filter(role=User.Role.COORDINATOR),
        allow_null=True,
        required=False,
    )
    coordinator_name = serializers.CharField(source="coordinator.first_name", read_only=True, default="")
    period_label = serializers.CharField(read_only=True)
    display_name = serializers.CharField(read_only=True)
    allowed_slots = serializers.PrimaryKeyRelatedField(
        many=True, queryset=Slot.objects.all(), required=False
    )
    allowed_slots_count = serializers.SerializerMethodField()
    used_weekly_minutes = serializers.SerializerMethodField()
    remaining_weekly_minutes = serializers.SerializerMethodField()

    class Meta:
        model = Course
        fields = [
            "id", "name", "period", "period_label", "display_name", "code", "description",
            "coordinator", "coordinator_name", "allowed_slots", "allowed_slots_count",
            "max_weekly_hours", "used_weekly_minutes", "remaining_weekly_minutes", "is_active",
        ]

    def get_allowed_slots_count(self, obj):
        return obj.allowed_slots.count()

    def get_used_weekly_minutes(self, obj):
        return obj.used_weekly_minutes()

    def get_remaining_weekly_minutes(self, obj):
        return max(0, obj.max_weekly_minutes - obj.used_weekly_minutes())

    def validate_allowed_slots(self, slots):
        if any(not sl.is_active for sl in slots):
            raise serializers.ValidationError("Há horários inativos na seleção.")
        return slots

    def validate(self, data):
        if self.instance and "max_weekly_hours" in data:
            new_limit_mins = data["max_weekly_hours"] * 60
            used_mins = self.instance.used_weekly_minutes()
            if new_limit_mins < used_mins:
                raise serializers.ValidationError(
                    f"O limite semanal de {data['max_weekly_hours']}h é menor que a carga já cadastrada "
                    f"nas disciplinas ativas deste curso ({_fmt_minutes(used_mins)})."
                )
        return data


class SubjectSerializer(serializers.ModelSerializer):
    course_name = serializers.CharField(source="course.display_name", read_only=True)
    course_period = serializers.IntegerField(source="course.period", read_only=True)
    course_period_label = serializers.CharField(source="course.period_label", read_only=True)
    professors = serializers.PrimaryKeyRelatedField(many=True, read_only=True)
    preferred_days = serializers.ListField(
        child=serializers.IntegerField(min_value=0, max_value=5),
        required=False,
    )

    class Meta:
        model = Subject
        fields = [
            "id", "name", "nickname", "code", "course", "course_name", "course_period", "course_period_label",
            "student_count", "weekly_lessons", "min_consecutive", "max_consecutive",
            "lesson_minutes", "preferred_days", "professors", "is_active",
        ]

    def validate_course(self, course):
        user = self.context["request"].user
        if user.role == User.Role.COORDINATOR and course.coordinator_id != user.id:
            raise serializers.ValidationError("Este curso não está sob sua responsabilidade.")
        return course

    def validate(self, data):
        weekly = data.get("weekly_lessons", getattr(self.instance, "weekly_lessons", 1))
        min_c = data.get("min_consecutive", getattr(self.instance, "min_consecutive", 1))
        max_c = data.get("max_consecutive", getattr(self.instance, "max_consecutive", None))
        if min_c is not None and weekly is not None and min_c > weekly:
            raise serializers.ValidationError(
                {"min_consecutive": "O mínimo de aulas unidas não pode exceder as aulas por semana."}
            )
        if max_c is not None and min_c is not None and max_c < min_c:
            raise serializers.ValidationError(
                {"max_consecutive": "O máximo de aulas unidas deve ser maior ou igual ao mínimo."}
            )

        course = data.get("course", getattr(self.instance, "course", None))
        is_active = data.get("is_active", getattr(self.instance, "is_active", True))
        lesson_mins = data.get("lesson_minutes", getattr(self.instance, "lesson_minutes", 50))
        if course is not None and is_active and weekly is not None and lesson_mins is not None:
            exclude_id = self.instance.pk if self.instance else None
            used_mins = course.used_weekly_minutes(exclude_subject_id=exclude_id)
            subj_mins = weekly * lesson_mins
            limit_mins = course.max_weekly_minutes
            if used_mins + subj_mins > limit_mins:
                remaining_mins = max(0, limit_mins - used_mins)
                if remaining_mins == 0:
                    raise serializers.ValidationError(
                        f"Limite semanal do curso {course.display_name} atingido "
                        f"({_fmt_minutes(used_mins)} de {course.max_weekly_hours}h). "
                        f"Não é possível adicionar mais disciplinas."
                    )
                raise serializers.ValidationError(
                    f"Limite semanal do curso {course.display_name} excedido: esta disciplina soma "
                    f"{_fmt_minutes(subj_mins)}, mas restam apenas {_fmt_minutes(remaining_mins)} "
                    f"disponíveis ({_fmt_minutes(used_mins)} de {course.max_weekly_hours}h já utilizadas)."
                )
        return data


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
            "id", "full_name", "nickname", "email", "user_role", "password",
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
    course_name = serializers.CharField(source="course.display_name", read_only=True, default="")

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
