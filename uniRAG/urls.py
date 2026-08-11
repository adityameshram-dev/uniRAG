"""
URL configuration for uniRAG project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/6.0/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.contrib import admin
from django.urls import include, path
from django.conf import settings
from django.conf.urls.static import static
from apps.accounts.views import auth_view, logout_view, forgot_view, reset_view

urlpatterns = [
    path('admin/', admin.site.urls),
    path('', auth_view, name='login'),
    path('workspace/', include('apps.workspace.urls')),
    path('api/chat/', include('apps.chat.urls')),
    path('logout/', logout_view, name='logout'),
    path('forgot-password/',forgot_view, name='forgot'),
    path("reset-password/<uidb64>/<token>/",reset_view, name='reset'),
]

if settings.DEBUG:
    urlpatterns += static(settings.STATIC_URL, document_root=settings.STATICFILES_DIRS[0])
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)


# path( 'URL', View function, nickname)
