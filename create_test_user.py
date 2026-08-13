#!/usr/bin/env python
import os
import django

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'uniRAG.settings')
django.setup()

from django.contrib.auth.models import User

user, created = User.objects.get_or_create(username='testuser', defaults={'email': 'test@example.com'})
if created:
    user.set_password('testpass123')
    user.save()
    print("Test user created: testuser / testpass123")
else:
    user.set_password('testpass123')
    user.save()
    print("Test user already exists: testuser / testpass123")
