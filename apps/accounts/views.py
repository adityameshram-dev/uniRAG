from django.contrib.auth import authenticate, get_user_model, login, logout
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.contrib.auth.models import User
import os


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
                        "message": "Please fill in all fields."
                    }
                )


            if password != confirm:

                return render(
                    request,
                    "accounts/auth.html",
                    {
                        "message": "Passwords do not match."
                    }
                )


            User = get_user_model()


            if User.objects.filter(username=username).exists():

                return render(
                    request,
                    "accounts/auth.html",
                    {
                        "message": "This username is already taken."
                    }
                )


            if User.objects.filter(email__iexact=email).exists():

                return render(
                    request,
                    "accounts/auth.html",
                    {
                        "message": "An account with this email already exists."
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
                        "message": "Please fill in all fields."
                    }
                )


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
                        "message": "Invalid email/password"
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
                        "message": "Invalid email/password"
                    }
                )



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

    message = None


    if request.method == "POST":

        email = (
            request.POST.get("email") or ""
        ).strip()



        if not email:

            message = (
                "Please enter your email address."
            )


        else:

            try:

                User.objects.get(
                    email=email
                )

                message = "User Found"


            except User.DoesNotExist:

                message = (
                    "If an account exists with this email, "
                    "we have sent a password reset link."
                )



    return render(
        request,
        "accounts/forgot.html",
        {
            "message": message
        }
    )

def reset_view(request):
    return render(request,"accounts/resetpass.html")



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