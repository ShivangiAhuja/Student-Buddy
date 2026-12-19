"""Disposable fixture data only. Refuse any normal/production settings profile."""
import os
import sys
from pathlib import Path
from uuid import UUID
from unittest.mock import patch

if os.getenv('DJANGO_SETTINGS_MODULE') != 'config.integration' or os.getenv('STUDENT_BUDDY_INTEGRATION_SERVICES') != '1':
    raise SystemExit('Disposable integration settings are required.')
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))

import django
django.setup()
from django.contrib.auth import get_user_model
from problems.models import Problem
from conversations.models import Conversation
from ai_engine.provider import Completion
from ai_engine.services import mentor_turn

user, created = get_user_model().objects.get_or_create(username='integration-demo', defaults={'email': 'integration@example.invalid'})
if created:
    user.set_password('Integration!Only42-Maple')
    user.save()
problem, _ = Problem.objects.get_or_create(url='https://leetcode.com/problems/two-sum/',
                                         defaults={'title': 'Two Sum', 'statement': 'Disposable fixture statement.'})
conversation, _ = Conversation.objects.get_or_create(owner=user, problem=problem, language='Python')
if not conversation.messages.exists():
    with patch('ai_engine.services.provider.generate', return_value=Completion('Disposable mentor response.', 10, 5)):
        mentor_turn(user, {'request_id': UUID('11111111-1111-4111-8111-111111111111'), 'conversation_id': conversation.pk,
                          'language': 'Python', 'hint_level': 1, 'user_thought': 'Disposable question', 'code': ''})
print('Disposable authentication, conversation and usage fixtures ready.')
