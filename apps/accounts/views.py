from django.contrib.auth import authenticate, get_user_model, login, logout
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.urls import reverse
from django.contrib.auth.models import User

import os
from django.http import HttpResponse

from django.contrib.auth.tokens import PasswordResetTokenGenerator
from django.utils.http import urlsafe_base64_encode
from django.utils.encoding import force_bytes

from django.utils.http import urlsafe_base64_decode
from django.utils.encoding import force_str

from django.conf import settings
from django.core.mail import send_mail
from django.contrib.auth import update_session_auth_hash
from django.contrib.auth.forms import PasswordChangeForm

from .rate_limit import (
    clear_attempts,
    consume_attempt,
    get_client_ip,
    make_rate_limit_key,
    refund_attempt,
)

GENERIC_PASSWORD_RESET_MESSAGE = (
    "If an account exists with that email, a password reset link will be sent."
)

def auth_view(request):
    if request.user.is_authenticated:
        return redirect("workspace")

    if request.method == "POST":
        form_type = request.POST.get("form_type")

        if form_type == "signup":
            fullname = (request.POST.get("fullname") or "").strip()
            username = (request.POST.get("username") or "").strip()
            email = (request.POST.get("email") or "").strip()
            password = request.POST.get("password") or ""
            confirm = request.POST.get("confirmPassword") or ""

            if not fullname or not username or not email or not password or not confirm:
                return render(
                    request,
                    "accounts/auth.html",
                    {
                        "message": "Please fill in all fields.",
                        "message_type" : "error"
                    }
                )

            if password != confirm:
                return render(
                    request,
                    "accounts/auth.html",
                    {
                        "message": "Passwords do not match.",
                        "message_type" : "error"
                    }
                )

            User = get_user_model()

            if User.objects.filter(username=username).exists():
                return render(
                    request,
                    "accounts/auth.html",
                    {
                        "message": "This username is already taken.",
                        "message_type" : "error"
                    }
                )

            if User.objects.filter(email__iexact=email).exists():
                return render(
                    request,
                    "accounts/auth.html",
                    {
                        "message": "An account with this email already exists.",
                        "message_type" : "error"
                    }
                )

            user = User.objects.create_user(
                username=username,
                email=email,
                password=password
            )

            name_parts = fullname.split()

            user.first_name = (
                name_parts[0]
                if name_parts
                else fullname
            )

            user.last_name = (
                " ".join(name_parts[1:])
                if len(name_parts) > 1
                else ""
            )

            user.save(
                update_fields=[
                    "first_name",
                    "last_name"
                ]
            )

            login(request, user)
            return redirect("workspace")

        elif form_type == "login":

            identifier = (
                request.POST.get("email") or ""
            ).strip()

            password = (
                request.POST.get("password") or ""
            )

            if not identifier or not password:
                return render(
                    request,
                    "accounts/auth.html",
                    {
                        "message": "Please fill in all fields.",
                        "message_type" : "error"
                    }
                )

            max_attempts = int(getattr(settings, "LOGIN_RATE_LIMIT_MAX_ATTEMPTS", 5))
            window_seconds = int(getattr(settings, "LOGIN_RATE_LIMIT_WINDOW_SECONDS", 300))
            client_ip = get_client_ip(request)
            ip_ident_key = make_rate_limit_key("login_ident", client_ip, identifier)
            ip_key = make_rate_limit_key("login_ip", client_ip)
            login_rules = [
                (ip_ident_key, max_attempts, window_seconds),
                (ip_key, max_attempts * 3, window_seconds),
            ]
            # Atomically reserve a rate-limit slot before authenticate() to prevent
            # concurrent brute-force requests from bypassing the configured cap.
            blocked, retry_after = consume_attempt(login_rules)
            if blocked:
                response = render(
                    request,
                    "accounts/auth.html",
                    {
                        "message": "Too many login attempts. Please try again later.",
                        "message_type": "error",
                    },
                    status=429,
                )
                response["Retry-After"] = str(retry_after)
                return response

            User = get_user_model()
            user_obj = None

            if "@" in identifier:
                user_obj = User.objects.filter(
                    email__iexact=identifier
                ).first()
            else:
                user_obj = User.objects.filter(
                    username=identifier
                ).first()

            if user_obj is None:
                return render(
                    request,
                    "accounts/auth.html",
                    {
                        "message": "Invalid email/password",
                        "message_type" : "error"
                    }
                )

            user = authenticate(
                request,
                username=user_obj.username,
                password=password
            )

            if user is None:
                return render(
                    request,
                    "accounts/auth.html",
                    {
                        "message": "Invalid email/password",
                        "message_type" : "error"
                    }
                )

            clear_attempts([ip_ident_key])
            refund_attempt([ip_key])
            login(request, user)
            return redirect("workspace")

    return render(
        request,
        "accounts/auth.html"
    )


@login_required
def logout_view(request):
    logout(request)
    return redirect("login")


def forgot_view(request):

    if request.method == "POST":
        email = (request.POST.get("email") or "").strip()

        if not email:
            return render(
                request,
                "accounts/forgot.html",
                {
                    "message": "Please enter your email address.",
                    "message_type": "error",
                }
            )

        max_attempts = int(
            getattr(settings, "PASSWORD_RESET_RATE_LIMIT_MAX_ATTEMPTS", 5)
        )
        window_seconds = int(
            getattr(settings, "PASSWORD_RESET_RATE_LIMIT_WINDOW_SECONDS", 300)
        )
        client_ip = get_client_ip(request)
        reset_rules = [
            (make_rate_limit_key("reset_ip", client_ip), max_attempts, window_seconds),
            (make_rate_limit_key("reset_email", email), max_attempts, window_seconds),
        ]
        blocked, retry_after = consume_attempt(reset_rules)
        if blocked:
            response = render(
                request,
                "accounts/forgot.html",
                {
                    "message": "Too many password reset requests. Please try again later.",
                    "message_type": "error",
                },
                status=429,
            )
            response["Retry-After"] = str(retry_after)
            return response

        user = User.objects.filter(email__iexact=email).first()

        if user:
            uid = urlsafe_base64_encode(
                force_bytes(user.pk)
            )

            token = PasswordResetTokenGenerator().make_token(user)

            reset_link = request.build_absolute_uri(
                reverse("reset", kwargs={"uidb64": uid, "token": token})
            )

            mail = f"""
                    Hello {user.username},
                    We received a request to reset the password for your account.
                    To create a new password, click the link below:
                    {reset_link}
                    If you did not request a password reset, you can safely ignore this email.
                    Thank you,
                    Team uniRAG
                    """

            send_mail(
                subject="Reset your password",
                message=mail,
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[user.email],
                fail_silently=False,
            )

        return render(
            request,
            "accounts/forgot.html",
            {
                "message": GENERIC_PASSWORD_RESET_MESSAGE,
                "message_type": "success",
            }
        )

    return render(
        request,
        "accounts/forgot.html"
    )


def reset_view(request, uidb64, token):
    if request.method == "POST":
        max_attempts = int(
            getattr(settings, "PASSWORD_RESET_RATE_LIMIT_MAX_ATTEMPTS", 5)
        )
        window_seconds = int(
            getattr(settings, "PASSWORD_RESET_RATE_LIMIT_WINDOW_SECONDS", 300)
        )
        client_ip = get_client_ip(request)
        blocked, retry_after = consume_attempt(
            [(make_rate_limit_key("reset_confirm_ip", client_ip), max_attempts, window_seconds)]
        )
        if blocked:
            response = render(
                request,
                "accounts/resetpass.html",
                {
                    "message": "Too many password reset attempts. Please try again later.",
                    "message_type": "error",
                },
                status=429,
            )
            response["Retry-After"] = str(retry_after)
            return response

    try:
        uid = force_str(urlsafe_base64_decode(uidb64))
        user = User.objects.get(pk=uid)
    except (TypeError, ValueError, OverflowError, User.DoesNotExist):
        user = None

    if user is None or not PasswordResetTokenGenerator().check_token(user, token):
        return HttpResponse("<h2>Invalid or Expired Link ❌</h2>")

    if request.method == "POST":
        newpassword = request.POST.get("password", "")
        confirmpassword = request.POST.get("confirmPassword", "")

        if not newpassword or not confirmpassword:
            return render(
                request,
                "accounts/resetpass.html",
                {
                    "message": "Both password fields are required.",
                    "message_type" : "error"
                }
            )

        if newpassword != confirmpassword:
            return render(
                request,
                "accounts/resetpass.html",
                {
                    "message": "Passwords do not match.",
                    "message_type" : "error"
                }
            )

        user.set_password(newpassword)
        user.save()
        return redirect("login")

    return render(request, "accounts/resetpass.html")


@login_required
def profile_page(request):
    profile_image_exists = False

    if hasattr(request.user, "profile"):
        image = request.user.profile.profile_image

        if image and image.name:
            profile_image_exists = os.path.exists(
                image.path
                
            )
    return render(
        request,
        "workspace/myprofile.html",
        {
            "profile_image_exists": profile_image_exists
        }
    )