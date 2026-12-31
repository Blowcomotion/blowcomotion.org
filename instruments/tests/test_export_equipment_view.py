"""
Tests for the equipment-only CSV export admin view.
"""
import csv
from decimal import Decimal
from io import StringIO

from wagtail.images import get_image_model
from wagtail.images.tests.utils import get_test_image_file

from django.contrib.auth.models import User
from django.test import TestCase, override_settings
from django.urls import reverse

from blowcomotion.models import (
    Equipment,
    EquipmentPhoto,
    Instrument,
    LibraryInstrument,
    Member,
)


class ExportEquipmentViewTests(TestCase):
    @override_settings(MEDIA_URL='/media/')
    def test_exports_only_equipment_with_photo_links(self):
        User.objects.create_superuser(username='admin', email='admin@example.com', password='pw')
        self.client.login(username='admin', password='pw')

        LibraryInstrument.objects.create(
            instrument=Instrument.objects.create(name='Trombone'), serial_number='SN1'
        )
        canopy = Equipment.objects.create(
            name='Canopy',
            quantity=2,
            status=Equipment.STATUS_NEEDS_REPAIR,
            notes='=1+1',
            member=Member.objects.create(first_name='Ada', last_name='Lovelace'),
            acquisition_cost=Decimal('0.00'),
        )
        images = [
            get_image_model().objects.create(title=title, file=get_test_image_file(filename=f'{title}.png'))
            for title in ('front', 'back')
        ]
        for order, image in enumerate(images):
            self.addCleanup(image.file.delete, save=False)
            EquipmentPhoto.objects.create(equipment=canopy, image=image, sort_order=order)

        response = self.client.get(reverse('export_equipment'))

        self.assertEqual(response.status_code, 200)
        self.assertIn('attachment; filename="equipment_export_', response['Content-Disposition'])
        rows = list(csv.DictReader(StringIO(response.content.decode(), newline='')))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]['name'], 'Canopy')
        self.assertEqual(rows[0]['quantity'], '2')
        self.assertEqual(rows[0]['status'], 'Needs Repair')
        self.assertNotIn('status_display', rows[0])
        self.assertEqual(rows[0]['notes'], "'=1+1")
        self.assertEqual(rows[0]['member_name'], 'Ada Lovelace')
        self.assertEqual(rows[0]['acquisition_cost'], '0.00')
        self.assertEqual(rows[0]['current_value'], '')
        self.assertEqual(
            rows[0]['photo_urls'].split('\n'),
            [f'http://testserver{image.file.url}' for image in images],
        )
