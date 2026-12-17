# ~/menu_interface/menu_project/urls.py
from django.urls import path, include
from django.http import HttpResponse

urlpatterns = [
    path('', include('core.urls', namespace='core')),
    path('health/', lambda r: HttpResponse('ok'), name='health'),
]