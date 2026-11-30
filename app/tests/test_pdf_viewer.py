from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit, parse_qs
import hashlib
import json

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, SimpleTestCase, Client, override_settings
from django.utils import timezone

from accounts.models import User
from billing.models import Subscription
from cards.blocks import upload_pdf
from cards.models import Asset
from cards.services import create_card, publish_card, unpublish_card
from workspaces.models import Workspace, Membership


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class PDFViewerTests(TestCase):
    def setUp(self):
        folder=TemporaryDirectory();self.addCleanup(folder.cleanup)
        settings=override_settings(PRIVATE_MEDIA_ROOT=Path(folder.name));settings.enable();self.addCleanup(settings.disable)
        self.user=User.objects.create_user('pdf-reader@example.test','password',email_verified_at=timezone.now())
        self.workspace=Workspace.objects.create(owner=self.user)
        Membership.objects.create(user=self.user,workspace=self.workspace)
        Subscription.objects.create(workspace=self.workspace,status='active',paid_until=timezone.now()+timedelta(days=5))
        self.card=create_card(self.user)
        self.pdf=upload_pdf(self.user,self.card.pk,1,SimpleUploadedFile('document.pdf',b'%PDF-1.4\n%%EOF'))
        self.card.refresh_from_db()
        self.preview=f'/app/cards/{self.card.pk}/assets/{self.pdf.pk}'
        self.public=f'/c/{self.card.public_id}/assets/{self.pdf.pk}'
        self.client.force_login(self.user)

    def test_open_reader_raw_pdf_and_explicit_download(self):
        response=self.client.get(self.preview)
        self.assertEqual(response.status_code,302)
        target=urlsplit(response['Location'])
        self.assertTrue(target.path.endswith('/web/viewer.html'))
        self.assertEqual(parse_qs(target.query)['file'],[self.preview+'?raw=1'])
        for suffix,disposition in [('?raw=1','inline'),('?download=1','attachment')]:
            response=self.client.get(self.preview+suffix)
            self.assertEqual(response['Content-Type'],'application/pdf')
            self.assertTrue(response['Content-Disposition'].startswith(disposition))
            self.assertEqual(b''.join(response.streaming_content),b'%PDF-1.4\n%%EOF')
        self.assertEqual(Client().get(self.preview).status_code,302)  # Sign-in required.

    def test_public_reader_rechecks_visibility_for_raw_and_download(self):
        publish_card(self.user,self.card.pk,self.card.draft_version)
        visitor=Client()
        self.assertEqual(visitor.get(self.public).status_code,302)
        response=visitor.get(self.public+'?raw=1')
        self.assertEqual(response.status_code,200)
        self.assertTrue(b''.join(response.streaming_content).startswith(b'%PDF'))
        unpublish_card(self.user,self.card.pk)
        for suffix in ['', '?raw=1', '?download=1']:
            self.assertEqual(visitor.get(self.public+suffix).status_code,404)

    def test_unreferenced_pdf_cannot_be_opened_via_reader_or_raw(self):
        unused=Asset.objects.create(workspace=self.workspace,kind='pdf',object_key='not-used.pdf',bytes=10,width=0,height=0)
        publish_card(self.user,self.card.pk,self.card.draft_version)
        for prefix in [f'/app/cards/{self.card.pk}/assets/', f'/c/{self.card.public_id}/assets/']:
            for suffix in ['', '?raw=1', '?download=1']:
                self.assertEqual(self.client.get(prefix+str(unused.pk)+suffix).status_code,404)

    def test_card_file_links_open_reader_without_forcing_download(self):
        self.card.draft.update(buttonLayout='tiles',buttons=[{'kind':'file','label':'Документ','value':''}])
        self.card.save()
        publish_card(self.user,self.card.pk,self.card.draft_version)
        response=Client().get(f'/c/{self.card.public_id}')
        self.assertContains(response,'data-local-file')
        self.assertNotContains(response,' download')


class PDFViewerAssetsTests(SimpleTestCase):
    def test_pinned_local_viewer_has_top_print_download_and_disabled_pdf_scripts(self):
        static=Path(__file__).resolve().parents[1]/'static'
        folder=static/'vendor'/'pdfjs-6.5.438'
        manifest=json.loads((folder/'SOURCES.json').read_text(encoding='utf-8'))
        for item in manifest['files']:
            self.assertEqual(hashlib.sha256((folder/item['file']).read_bytes()).hexdigest(),item['local_sha256'],item['file'])
        html=(folder/'web/viewer.html').read_text(encoding='utf-8')
        self.assertIn('visiooo-pdf-actions',html)
        self.assertIn('id="printButton"',html)
        self.assertIn('id="downloadButton"',html)
        self.assertIn("connect-src 'self'",html)
        self.assertIn('pdf-viewer-config.js',html)
        self.assertTrue((folder/'LICENSE').is_file())
        self.assertTrue((folder/'web/locale/ru/viewer.ftl').is_file())
