from pathlib import Path

import qrcode
from django.core.management.base import BaseCommand, CommandError

from pages.models import QRCodeIdentity


class Command(BaseCommand):
    help = 'Створює чисті QR-коди HyenaQR для подальшої активації.'

    def add_arguments(self, parser):
        parser.add_argument('count', type=int)
        parser.add_argument('--base-url', required=True, help='Наприклад: https://ihavea.page')
        parser.add_argument('--output-dir', default='blank_qr_codes')

    def handle(self, *args, **options):
        if options['count'] < 1:
            raise CommandError('Кількість QR-кодів має бути більшою за нуль.')
        base_url = options['base_url'].rstrip('/')
        output_dir = Path(options['output_dir'])
        output_dir.mkdir(parents=True, exist_ok=True)
        for _ in range(options['count']):
            identity = QRCodeIdentity.objects.create()
            url = f'{base_url}/p/{identity.slug}/'
            qrcode.make(url).save(output_dir / f'hyenaqr-{identity.slug}.png')
            self.stdout.write(f'{identity.slug}: {url}')
        self.stdout.write(self.style.SUCCESS(f'Створено QR-кодів: {options["count"]}.'))

