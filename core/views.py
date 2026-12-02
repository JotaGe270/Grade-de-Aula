from django.db import models, transaction
from django.db.models import ProtectedError
from rest_framework import serializers, viewsets
from rest_framework.authtoken.models import Token
from rest_framework.decorators import (
    action,
    api_view,
    authentication_classes,
    permission_classes,
)
from rest_framework.exceptions import APIException, MethodNotAllowed, PermissionDenied
from rest_framework.permissions import AllowAny, BasePermission, IsAuthenticated, SAFE_METHODS
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Availability, Course, Professor, Room, ScheduleProposal, Slot, Subject, User
from .serializers import (
    CourseSerializer,
    ProfessorSerializer,
    RoomSerializer,
    ScheduleProposalSerializer,
    SlotSerializer,
    SubjectSerializer,
    UserSerializer,
)
from .services.professor_service import get_or_create_active_professor
from .services.schedule_service import (
    ScheduleServiceError,
    generate_schedule_proposal,
    publish_schedule_proposal,
)

M, C, P = User.Role.MANAGER, User.Role.COORDINATOR, User.Role.PROFESSOR
ALL = (M, C, P)


class RolePerm(BasePermission):
    """Permissão no servidor: cada ViewSet declara read_roles / write_roles."""

    def has_permission(self, request, view):
        user = request.user
        if not (user and user.is_authenticated and user.is_active):
            return False
        allowed = view.read_roles if request.method in SAFE_METHODS else view.write_roles
        return user.role in allowed


class Conflict(APIException):
    status_code = 409
    default_detail = "Há registros vinculados a este item."


class MgrOrCoord(BasePermission):
    def has_permission(self, request, view):
        user = request.user
        return bool(user and user.is_authenticated and user.is_active and user.role in (M, C))


class Base(viewsets.ModelViewSet):
    permission_classes = [RolePerm]
    read_roles, write_roles = ALL, (M,)

    def perform_destroy(self, instance):
        # DELETE = exclusão definitiva; desativar é PATCH {is_active: false}
        try:
            instance.delete()
        except ProtectedError as exc:
            raise Conflict(
                "Há registros vinculados a este item. Remova os vínculos antes, ou apenas desative-o."
            ) from exc


def _me(user):
    return {
        "id": user.id,
        "name": user.first_name or user.email,
        "email": user.email,
        "role": user.role,
    }


@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
def login_view(request):
    email = request.data.get("email", "")
    password = request.data.get("password", "")
    user = User.objects.filter(email__iexact=email).first()
    if not (user and user.is_active and user.check_password(password)):
        return Response({"detail": "E-mail ou senha inválidos."}, status=400)
    token, _ = Token.objects.get_or_create(user=user)
    return Response({"token": token.key, "user": _me(user)})


@api_view(["POST"])
def logout_view(request):
    Token.objects.filter(user=request.user).delete()
    return Response(status=204)


@api_view(["GET"])
def me_view(request):
    return Response(_me(request.user))


@api_view(["POST"])
def change_password(request):
    current_pw = request.data.get("current", "")
    new_pw = request.data.get("new", "")
    if not request.user.check_password(current_pw):
        return Response({"current": "Senha atual incorreta."}, status=400)
    if not new_pw:
        return Response({"new": "Informe a nova senha."}, status=400)
    request.user.set_password(new_pw)
    request.user.save()
    return Response({"detail": "Senha alterada."})


class MyProfile(APIView):
    """Professor (ou Coordenador que também leciona) edita seus dados básicos."""

    def patch(self, request):
        professor = get_or_create_active_professor(request.user, select_user=True)
        if not professor:
            return Response({"detail": "Apenas professores."}, status=403)

        name = request.data.get("full_name")
        inst_id = request.data.get("institutional_id")
        if name is not None:
            if not str(name).strip():
                return Response({"full_name": "Informe o nome."}, status=400)
            professor.user.first_name = str(name).strip()
            professor.user.save(update_fields=["first_name"])
        if inst_id is not None:
            professor.institutional_id = str(inst_id).strip()[:30]
            professor.save(update_fields=["institutional_id"])
        return Response({
            "full_name": professor.user.first_name,
            "institutional_id": professor.institutional_id,
        })


class UserViewSet(Base):
    serializer_class = UserSerializer
    search_fields = ["first_name", "email"]
    read_roles = write_roles = (M,)
    queryset = User.objects.select_related("professor").order_by("first_name")

    def perform_destroy(self, instance):
        if instance.pk == self.request.user.pk:
            raise serializers.ValidationError("Você não pode excluir a si mesmo.")
        instance.delete()


class CourseViewSet(Base):
    serializer_class = CourseSerializer
    search_fields = ["name", "period", "code"]
    write_roles = (C,)

    def get_queryset(self):
        qs = Course.objects.select_related("coordinator").prefetch_related("allowed_slots").order_by("name", "period")
        user = self.request.user
        return qs.filter(coordinator=user) if user.role == C else qs

    def perform_create(self, serializer):
        user = self.request.user
        serializer.save(coordinator=user) if user.role == C else serializer.save()

    def perform_update(self, serializer):
        user = self.request.user
        serializer.save(coordinator=user) if user.role == C else serializer.save()

    @action(detail=True, methods=["get", "put"], url_path="slots", permission_classes=[MgrOrCoord])
    def slots(self, request, pk=None):
        """Consulta ou define os horários permitidos (slots) da turma/curso."""
        course = self.get_object()
        if request.method == "GET":
            return Response({"slots": sorted(course.allowed_slots.values_list("id", flat=True))})
        if request.user.role == C and course.coordinator_id != request.user.id:
            raise PermissionDenied("Você só pode configurar horários de cursos sob sua coordenação.")
        ids = request.data.get("slots")
        if not isinstance(ids, list) or not all(isinstance(i, int) and not isinstance(i, bool) for i in ids):
            return Response({"slots": "Envie uma lista de ids."}, status=400)
        valid = set(Slot.objects.filter(id__in=ids, is_active=True).values_list("id", flat=True))
        if valid != set(ids):
            return Response({"slots": "Há horários inválidos ou inativos."}, status=400)
        course.allowed_slots.set(valid)
        return Response({"slots": sorted(valid)})


class SubjectViewSet(Base):
    serializer_class = SubjectSerializer
    search_fields = ["name", "nickname", "code", "course__name", "course__period"]
    write_roles = (C,)

    def get_queryset(self):
        qs = Subject.objects.select_related("course").prefetch_related("professors").order_by("name")
        user = self.request.user
        if self.request.query_params.get("mine") == "1":
            qs = qs.filter(professors__user=user)
        elif user.role == C:
            qs = qs.filter(course__coordinator=user)
        elif user.role == P:
            qs = qs.filter(professors__user=user)
        course_id = self.request.query_params.get("course")
        if course_id:
            qs = qs.filter(course_id=course_id)
        return qs


class ProfessorViewSet(Base):
    serializer_class = ProfessorSerializer
    search_fields = ["user__first_name", "nickname", "user__email", "institutional_id"]
    write_roles = (M,)  # contas de professor: só o gestor; coordenador atribui disciplinas e disponibilidade

    def get_queryset(self):
        qs = (
            Professor.objects.select_related("user")
            .prefetch_related("subjects", "availability")
            .order_by("user__first_name")
        )
        user = self.request.user
        if self.request.query_params.get("me") == "1":
            return qs.filter(user=user)
        return qs.filter(user=user) if user.role == P else qs

    def perform_destroy(self, instance):
        instance.user.delete()  # remove também o perfil de professor e sua disponibilidade

    @action(detail=True, methods=["get", "put"], url_path="availability", permission_classes=[IsAuthenticated])
    @transaction.atomic
    def availability(self, request, pk=None):
        professor = self.get_object()
        if request.method == "GET":
            return Response({"slots": sorted(professor.availability.values_list("slot_id", flat=True))})
        if request.user.role not in (M, C):
            raise PermissionDenied("Apenas gestor ou coordenador podem alterar a disponibilidade de outro docente.")
        if not professor.is_active:
            return Response({"detail": "Professor inativo."}, status=400)
        ids = request.data.get("slots")
        if not isinstance(ids, list) or not all(isinstance(i, int) and not isinstance(i, bool) for i in ids):
            return Response({"slots": "Envie uma lista de ids."}, status=400)
        valid = set(Slot.objects.filter(id__in=ids, is_active=True).values_list("id", flat=True))
        if valid != set(ids):
            return Response({"slots": "Há horários inválidos ou inativos."}, status=400)
        professor.availability.exclude(slot_id__in=valid).delete()
        existing = set(professor.availability.values_list("slot_id", flat=True))
        Availability.objects.bulk_create(
            [Availability(professor=professor, slot_id=slot_id) for slot_id in valid - existing]
        )
        return Response({"slots": sorted(valid)})

    @action(detail=True, methods=["put"], url_path="subjects", permission_classes=[MgrOrCoord])
    def assign(self, request, pk=None):
        """Coordenador atribui disciplinas (só as dos seus cursos) ao professor; vínculos fora do escopo são preservados."""
        professor = self.get_object()
        if not professor.is_active:
            return Response({"detail": "Professor inativo."}, status=400)
        ids = request.data.get("subjects")
        if not isinstance(ids, list) or not all(isinstance(i, int) for i in ids):
            return Response({"subjects": "Envie uma lista de ids."}, status=400)

        scope = Subject.objects.filter(is_active=True)
        if request.user.role == C:
            scope = scope.filter(course__coordinator=request.user)

        chosen = set(scope.filter(id__in=ids).values_list("id", flat=True))
        if chosen != set(ids):
            return Response(
                {"subjects": "Há disciplinas inativas ou fora dos seus cursos."}, status=400
            )
        current = set(professor.subjects.filter(id__in=scope.values("id")).values_list("id", flat=True))
        professor.subjects.remove(*(current - chosen))
        professor.subjects.add(*(chosen - current))
        return Response({"subjects": sorted(professor.subjects.values_list("id", flat=True))})


class RoomViewSet(Base):
    serializer_class = RoomSerializer
    queryset = Room.objects.order_by("name")
    search_fields = ["name", "room_type"]
    read_roles = write_roles = (C,)


class SlotViewSet(Base):
    serializer_class = SlotSerializer
    queryset = Slot.objects.all()

    def perform_update(self, serializer):
        instance = serializer.save()
        if not instance.is_active:
            Availability.objects.filter(slot=instance).delete()
            instance.allowed_courses.clear()


class MyAvailability(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        professor = get_or_create_active_professor(request.user)
        if not professor:
            return Response({"detail": "Apenas professores."}, status=403)
        return Response({"slots": list(professor.availability.values_list("slot_id", flat=True))})

    @transaction.atomic
    def put(self, request):
        professor = get_or_create_active_professor(request.user)
        if not professor:
            return Response({"detail": "Apenas professores."}, status=403)
        ids = request.data.get("slots")
        if not isinstance(ids, list) or not all(isinstance(i, int) for i in ids):
            return Response({"slots": "Envie uma lista de ids."}, status=400)
        valid = set(Slot.objects.filter(id__in=ids, is_active=True).values_list("id", flat=True))
        if valid != set(ids):
            return Response({"slots": "Há horários inválidos ou inativos."}, status=400)
        professor.availability.exclude(slot_id__in=valid).delete()
        existing = set(professor.availability.values_list("slot_id", flat=True))
        Availability.objects.bulk_create(
            [Availability(professor=professor, slot_id=slot_id) for slot_id in valid - existing]
        )
        return Response({"slots": sorted(valid)})


@api_view(["GET"])
def dashboard(request):
    user = request.user
    if user.role == M:
        cards = [
            ("Coordenadores", User.objects.filter(role=C, is_active=True).count()),
            ("Professores ativos", Professor.objects.filter(is_active=True, user__role=P).count()),
            ("Horários (slots)", Slot.objects.filter(is_active=True).count()),
        ]
    elif user.role == C:
        subs = Subject.objects.filter(course__coordinator=user, is_active=True)
        cards = [
            ("Meus cursos", Course.objects.filter(coordinator=user, is_active=True).count()),
            ("Disciplinas", subs.count()),
            ("Professores ativos", Professor.objects.filter(is_active=True, user__role=P).count()),
            (
                "Professores com disponibilidade",
                Professor.objects.filter(
                    is_active=True, user__role=P, availability__isnull=False
                ).distinct().count(),
            ),
        ]
    else:
        professor = Professor.objects.filter(user=user).first()
        cards = [
            ("Disciplinas habilitadas", professor.subjects.filter(is_active=True).count() if professor else 0),
            ("Horários marcados como disponíveis", professor.availability.count() if professor else 0),
            ("Carga semanal máxima (h)", professor.max_weekly_hours if professor else 0),
        ]
    return Response({"cards": [{"label": label, "value": value} for label, value in cards]})


class ScheduleViewSet(Base):
    """Gerencia propostas de grade horária geradas pelo motor Híbrido (SA + Tabu Search) por curso."""

    serializer_class = ScheduleProposalSerializer
    read_roles, write_roles = ALL, (M, C)

    def get_queryset(self):
        user = self.request.user
        qs = ScheduleProposal.objects.select_related("course").all()
        if user.role == P:
            return qs.filter(status=ScheduleProposal.Status.PUBLISHED)
        if user.role == C:
            qs = qs.filter(
                models.Q(course__isnull=True, created_by=user)
                | models.Q(course__coordinator=user)
                | models.Q(status=ScheduleProposal.Status.PUBLISHED)
            )
        course_id = self.request.query_params.get("course_id")
        if course_id:
            qs = qs.filter(course_id=course_id)
        return qs

    def create(self, request, *args, **kwargs):
        raise MethodNotAllowed(request.method)

    def update(self, request, *args, **kwargs):
        raise MethodNotAllowed(request.method)

    def partial_update(self, request, *args, **kwargs):
        raise MethodNotAllowed(request.method)

    def _check_coord_ownership(self, proposal):
        user = self.request.user
        if user.role != C:
            return
        if proposal.course_id is not None:
            if not proposal.course or proposal.course.coordinator_id != user.id:
                raise PermissionDenied("Você só pode gerenciar propostas de cursos sob sua coordenação.")
        elif proposal.created_by_id != user.id:
            raise PermissionDenied("Você só pode gerenciar propostas criadas por você.")

    def perform_destroy(self, instance):
        self._check_coord_ownership(instance)
        super().perform_destroy(instance)

    @action(detail=False, methods=["post"], url_path="generate")
    def generate(self, request):
        try:
            proposal = generate_schedule_proposal(
                user=request.user,
                course_id=request.data.get("course_id"),
                algorithm=request.data.get("algorithm") or "hybrid",
                seed=request.data.get("seed"),
            )
        except ScheduleServiceError as exc:
            return Response(exc.payload, status=exc.status_code)
        return Response(ScheduleProposalSerializer(proposal).data, status=201)

    @action(detail=True, methods=["post"], url_path="publish")
    def publish(self, request, pk=None):
        proposal = self.get_object()
        self._check_coord_ownership(proposal)
        try:
            published = publish_schedule_proposal(proposal)
        except ScheduleServiceError as exc:
            return Response(exc.payload, status=exc.status_code)
        return Response(ScheduleProposalSerializer(published).data)
