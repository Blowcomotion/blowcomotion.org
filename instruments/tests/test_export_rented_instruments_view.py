"""
Tests for the rented-only library instrument CSV export admin view.
"""
import csv
from io import StringIO

from wagtail.images import get_image_model
from wagtail.images.tests.utils import get_test_image_file

from django.contrib.auth.models import User
from django.test import TestCase, override_settings
from django.urls import reverse

from blowcomotion.models import (
    Instrument,
    LibraryInstrument,
    LibraryInstrumentPhoto,
    Member,
)


class ExportRentedInstrumentsViewTests(TestCase):
    def setUp(self):
        User.objects.create_superuser(username='admin', email='admin@example.com', password='pw')
        self.client.login(username='admin', password='pw')
        self.trombone = Instrument.objects.create(name='Trombone')
        LibraryInstrument.objects.create(instrument=self.trombone, serial_number='AVAILABLE')

    def export(self, url_name):
        response = self.client.get(reverse(url_name))
        self.assertEqual(response.status_code, 200)
        return response, list(csv.DictReader(StringIO(response.content.decode(), newline='')))

    @override_settings(MEDIA_URL='/media/', WAGTAILADMIN_BASE_URL='http://wrong.example')
    def test_exports_only_rented_with_renter_contact(self):
        member = Member.objects.create(
            first_name='Ada', last_name='Lovelace', email='ada@example.com', phone='=HYPERLINK("x")'
        )
        for serial, renter in (('RENTED-1', member), ('RENTED-2', None)):
            LibraryInstrument.objects.create(
                instrument=self.trombone,
                serial_number=serial,
                status=LibraryInstrument.STATUS_RENTED,
                member=renter,
            )

        images = [
            get_image_model().objects.create(title=title, file=get_test_image_file(filename=f'{title}.png'))
            for title in ('bell', 'case')
        ]
        for order, image in enumerate(images):
            self.addCleanup(image.file.delete, save=False)
            LibraryInstrumentPhoto.objects.create(
                library_instrument=LibraryInstrument.objects.get(serial_number='RENTED-1'),
                image=image,
                sort_order=order,
            )

        response, rows = self.export('export_rented_instruments')

        self.assertIn('filename="rented_instruments_export_', response['Content-Disposition'])
        self.assertEqual([row['serial_number'] for row in rows], ['RENTED-1', 'RENTED-2'])
        self.assertEqual(rows[0]['member_email'], 'ada@example.com')
        self.assertEqual(rows[0]['member_phone'], '\'=HYPERLINK("x")')
        self.assertEqual(
            rows[0]['photo_urls'].split('\n'),
            [f'http://testserver{image.file.url}' for image in images],
        )
        self.assertEqual(rows[1]['member_email'], '')
        self.assertEqual(rows[1]['photo_urls'], '')

        _, all_rows = self.export('export_library_instruments')
        self.assertEqual(len(all_rows), 3)
        self.assertNotIn('member_email', all_rows[0])

    def test_no_rentals_still_has_headers(self):
        response, rows = self.export('export_rented_instruments')
        self.assertEqual(rows, [])
        self.assertIn('member_email', response.content.decode())
