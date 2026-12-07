"""Local setup only; role ADMIN avoids counting the administrator as a customer."""
from getpass import getpass
from pathlib import Path
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

class Command(BaseCommand):
    help = 'Interactively create a local development superuser with role ADMIN.'

    def handle(self, *args, **options):
        db = settings.DATABASES['default']
        if not settings.DEBUG or db['ENGINE'] != 'django.db.backends.sqlite3' or Path(db['NAME']).resolve() != (Path(settings.BASE_DIR)/'db.sqlite3').resolve():
            raise CommandError('This setup command is restricted to the local development database.')
        user_model = get_user_model()
        username = input('Administrator username: ').strip()
        email = input('Administrator email (optional): ').strip()
        if not username or user_model.objects.filter(username=username).exists():
            raise CommandError('Enter a new nonempty username.')
        password = getpass('Password: ')
        if not password or password != getpass('Confirm password: '):
            raise CommandError('Passwords must match and must not be empty.')
        candidate = user_model(username=username, email=email, role='ADMIN')
        try:
            validate_password(password, candidate)
        except ValidationError as exc:
            raise CommandError(' '.join(exc.messages)) from exc
        with transaction.atomic():
            user_model.objects.create_superuser(username=username,email=email,password=password,role='ADMIN')
        self.stdout.write(self.style.SUCCESS('Development administrator created.'))
