"""Role guards for views. Anonymous users go to the login page, wrong roles get 403."""
from functools import wraps

from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied


def _role_required(check):
    def decorator(view):
        @wraps(view)
        def wrapper(request, *args, **kwargs):
            if not request.user.is_authenticated:
                return redirect_to_login(request.get_full_path())
            if not check(request.user):
                raise PermissionDenied
            return view(request, *args, **kwargs)

        return wrapper

    return decorator


student_required = _role_required(lambda u: u.is_student)
teacher_required = _role_required(lambda u: u.is_teacher)
admin_required = _role_required(lambda u: u.is_admin_role)
