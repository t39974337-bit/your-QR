import re

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = 'Надати staff/superuser права вже існуючому phone-акаунту після явного підтвердження.'

    def add_arguments(self, parser):
        parser.add_argument('phone', help='Номер телефону акаунта, наприклад +380663387161')
        parser.add_argument('--confirm-username', required=True, help='Очікуваний username акаунта phone_<цифри>')

    def handle(self, *args, **options):
        digits = re.sub(r'\D', '', options['phone'])
        if not digits:
            raise CommandError('Номер телефону не містить цифр.')
        username = f'phone_{digits}'
        if options['confirm_username'] != username:
            raise CommandError(f'Перевірка не пройдена: очікувався --confirm-username {username}.')

        User = get_user_model()
        try:
            user = User.objects.get(username=username)
        except User.DoesNotExist as exc:
            raise CommandError(f'Акаунт {username} не знайдено. Спочатку перевірте номер і реєстрацію.') from exc

        self.stdout.write(f'Знайдено акаунт: id={user.pk}, username={user.username}, staff={user.is_staff}, superuser={user.is_superuser}')
        confirmation = input(f'Для підтвердження введіть точно {username}: ').strip()
        if confirmation != username:
            raise CommandError('Надання прав скасовано: підтвердження не збіглося.')

        user.is_staff = True
        user.is_superuser = True
        user.save(update_fields=['is_staff', 'is_superuser'])
        self.stdout.write(self.style.SUCCESS(f'Адміністративні права надано акаунту {username}.'))
