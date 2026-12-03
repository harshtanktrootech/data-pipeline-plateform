from functools import wraps
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.models import User, Group
from django.contrib import messages
from rest_framework import viewsets
from rest_framework.exceptions import ValidationError
from accounts.permissions import IsAdmin
from accounts.serializers import UserSerializer
from audit.services import log_action



VALID_ROLES = ("Admin", "Operator", "Viewer")


def _get_user_role(user):
    group_names = set(user.groups.values_list("name", flat=True))
    if user.is_superuser or "Admin" in group_names:
        return "Admin"
    if "Operator" in group_names:
        return "Operator"
    return "Viewer"


def _is_admin_user(user):
    return user.is_superuser or user.groups.filter(name="Admin").exists()


# ── REST API Views ──

class UserViewSet(viewsets.ModelViewSet):
    """
    REST API ViewSet for User Management & RBAC (Admin only):
      - GET    /api/accounts/users/      -> list
      - POST   /api/accounts/users/      -> create
      - GET    /api/accounts/users/<id>/ -> retrieve
      - PUT    /api/accounts/users/<id>/ -> update
      - PATCH  /api/accounts/users/<id>/ -> partial_update
      - DELETE /api/accounts/users/<id>/ -> destroy
    """
    queryset = User.objects.all().prefetch_related("groups").order_by("-date_joined")
    serializer_class = UserSerializer
    permission_classes = [IsAdmin]

    def perform_create(self, serializer):
        user = serializer.save()
        role = serializer.data.get("role", "Viewer")
        log_action(
            user=self.request.user,
            action="USER_CREATE",
            resource=f"User #{user.id} ({user.username})",
            details=f"Created via REST API with role '{role}' by Admin '{self.request.user.username}'",
        )

    def perform_update(self, serializer):
        target_user = self.get_object()
        new_role = self.request.data.get("role")
        if target_user == self.request.user and new_role and new_role != "Admin":
            raise ValidationError({"role": "Safety Warning: You cannot demote your own Admin account."})

        if (
            target_user.is_superuser
            and new_role
            and new_role != "Admin"
            and User.objects.filter(is_superuser=True).count() <= 1
        ):
            raise ValidationError({"role": "Safety Warning: Cannot demote the only superuser account."})

        user = serializer.save()
        log_action(
            user=self.request.user,
            action="USER_ROLE_UPDATE",
            resource=f"User #{user.id} ({user.username})",
            details=f"Updated via REST API (Role: '{serializer.data.get('role')}') by Admin '{self.request.user.username}'",
        )

    def perform_destroy(self, instance):
        if instance == self.request.user:
            raise ValidationError({"detail": "Safety Warning: You cannot delete your own account."})

        if instance.is_superuser and User.objects.filter(is_superuser=True).count() <= 1:
            raise ValidationError({"detail": "Safety Warning: Cannot delete the only superuser account."})

        username = instance.username
        user_id_val = instance.id
        instance.pipelines.update(created_by=self.request.user)
        instance.delete()

        log_action(
            user=self.request.user,
            action="USER_DELETE",
            resource=f"User #{user_id_val} ({username})",
            details=f"Deleted via REST API by Admin '{self.request.user.username}'",
        )



# ── HTML Authentication Views ──

def register_view(request):
    """
    Public self-registration is disabled.
    Only authenticated Admins can register and manage users via the User Management portal (/users/).
    """
    if request.user.is_authenticated and (request.user.is_superuser or request.user.groups.filter(name="Admin").exists()):
        return redirect("user-management-page")
    messages.info(request, "Public self-registration is disabled. User accounts are created and managed exclusively by Platform Administrators.")
    return redirect("login-page")


def login_view(request):
    if request.user.is_authenticated:
        return redirect("pipeline-list-page")

    if request.method == "POST":
        username = request.POST.get("username", "").strip()
        password = request.POST.get("password", "")

        user = authenticate(request, username=username, password=password)
        if user is not None:
            login(request, user)
            log_action(user, "USER_LOGIN", f"User '{user.username}'", "Logged in via web form")
            messages.success(request, f"Welcome back, {user.username}!")
            return redirect("pipeline-list-page")
        else:
            messages.error(request, "Invalid username or password.")

    return render(request, "accounts/login.html")


def logout_view(request):
    if request.user.is_authenticated:
        log_action(request.user, "USER_LOGOUT", f"User '{request.user.username}'", "Logged out from web interface")
    logout(request)
    messages.info(request, "You have been logged out.")
    return redirect("login-page")


# ── Admin User Management & RBAC Views ──

def admin_only(view_func):
    """
    Decorator that checks if the logged-in user is an Admin or Superuser.
    If not, redirects them to dashboard with an error message.
    """
    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        is_admin = request.user.is_superuser or request.user.groups.filter(name="Admin").exists()
        if not is_admin:
            messages.error(request, "Permission Denied: Only Admins can manage users.")
            return redirect("dashboard")
        return view_func(request, *args, **kwargs)
    return wrapper


@login_required
@admin_only
def user_management_view(request):
    """
    Lists all users with their roles and handles the registration of new users by Admin.
    """
    if request.method == "POST":
        username = request.POST.get("username", "").strip()
        email = request.POST.get("email", "").strip()
        password = request.POST.get("password", "")
        role_name = request.POST.get("role", "Viewer")

        if not username or not password:
            messages.error(request, "Username and password are required.")
            return redirect("user-management-page")

        if role_name not in VALID_ROLES:
            messages.error(request, "Invalid role selected.")
            return redirect("user-management-page")

        if User.objects.filter(username=username).exists():
            messages.error(request, f"Username '{username}' already exists. Please pick another.")
            return redirect("user-management-page")

        # 1. Create User
        new_user = User.objects.create_user(username=username, email=email, password=password)

        # 2. Assign Role Group
        group, _ = Group.objects.get_or_create(name=role_name)
        new_user.groups.add(group)

        if role_name == "Admin":
            new_user.is_staff = True
            new_user.save()

        # 3. Log Audit Action
        log_action(
            user=request.user,
            action="USER_CREATE",
            resource=f"User #{new_user.id} ({new_user.username})",
            details=f"Created with role '{role_name}' by Admin '{request.user.username}'",
        )

        messages.success(request, f"User '{username}' registered successfully with role '{role_name}'!")
        return redirect("user-management-page")

    # GET Request: Fetch users with groups
    role_filter = request.GET.get("role", "").strip()
    users = User.objects.all().prefetch_related("groups").order_by("-date_joined")

    users_data = []
    for u in users:
        group_names = list(u.groups.values_list("name", flat=True))
        if u.is_superuser or "Admin" in group_names:
            role = "Admin"
        elif "Operator" in group_names:
            role = "Operator"
        else:
            role = "Viewer"

        # Apply role filter if selected
        if not role_filter or role == role_filter:
            users_data.append({
                "user": u,
                "role": role,
            })

    return render(
        request,
        "accounts/user_management.html",
        {
            "users_data": users_data,
            "filters": {
                "role": role_filter,
            },
        },
    )


@login_required
@admin_only
def user_role_update_view(request, user_id):
    """
    Updates the role (Admin, Operator, Viewer) of an existing user.
    """
    if request.method == "POST":
        target_user = get_object_or_404(User, id=user_id)
        new_role = request.POST.get("role")

        # Safety Check: Admin cannot demote their own account
        if target_user == request.user and new_role != "Admin":
            messages.error(request, "Safety Warning: You cannot demote your own Admin account.")
            return redirect("user-management-page")

        if new_role not in VALID_ROLES:
            messages.error(request, "Invalid role selected.")
            return redirect("user-management-page")

        if (
            target_user.is_superuser
            and new_role != "Admin"
            and User.objects.filter(is_superuser=True).count() <= 1
        ):
            messages.error(request, "Safety Warning: Cannot demote the only superuser account.")
            return redirect("user-management-page")

        # Determine current role
        current_role = _get_user_role(target_user)

        # Check if the role actually changed
        if new_role == current_role:
            messages.info(request, f"No change made: User '{target_user.username}' is already assigned the '{current_role}' role.")
            return redirect("user-management-page")

        # Reset previous roles and assign the new role
        target_user.groups.clear()
        group, _ = Group.objects.get_or_create(name=new_role)
        target_user.groups.add(group)

        target_user.is_staff = (new_role == "Admin")
        if new_role != "Admin":
            target_user.is_superuser = False
        target_user.save()

        # Log Audit Action ONLY when the role actually changes
        log_action(
            user=request.user,
            action="USER_ROLE_UPDATE",
            resource=f"User #{target_user.id} ({target_user.username})",
            details=f"Role changed from '{current_role}' to '{new_role}' by Admin '{request.user.username}'",
        )

        messages.success(request, f"Role for '{target_user.username}' updated from '{current_role}' to '{new_role}'.")

    return redirect("user-management-page")


@login_required
@admin_only
def user_delete_view(request, user_id):
    """
    Allows Admins to delete a user account safely and logs the action to Audit Log.
    """
    if request.method == "POST":
        target_user = get_object_or_404(User, id=user_id)

        # Safety Check 1: Admin cannot delete their own account
        if target_user == request.user:
            messages.error(request, "Safety Warning: You cannot delete your own account.")
            return redirect("user-management-page")

        # Safety Check 2: Prevent deleting the only superuser
        if target_user.is_superuser and User.objects.filter(is_superuser=True).count() <= 1:
            messages.error(request, "Safety Warning: Cannot delete the only superuser account.")
            return redirect("user-management-page")

        username = target_user.username
        user_id_val = target_user.id
        role = _get_user_role(target_user)

        # Reassign any pipelines created by this user to the requesting Admin
        # so data pipelines are preserved safely
        target_user.pipelines.update(created_by=request.user)

        target_user.delete()

        # Log Audit Action
        log_action(
            user=request.user,
            action="USER_DELETE",
            resource=f"User #{user_id_val} ({username})",
            details=f"User '{username}' (Role: {role}) deleted by Admin '{request.user.username}'",
        )

        messages.success(request, f"User '{username}' has been deleted successfully.")

    return redirect("user-management-page")



