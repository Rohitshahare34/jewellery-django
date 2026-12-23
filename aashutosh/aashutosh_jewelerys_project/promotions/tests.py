import tempfile
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth.models import User
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from promotions.models import Campaign, PromotionalCoupon


class PromotionsRegressionTests(TestCase):
    def setUp(self):
        self._temp_media = tempfile.TemporaryDirectory()
        self.override = override_settings(MEDIA_ROOT=self._temp_media.name)
        self.override.enable()

        self.admin_user = User.objects.create_superuser('promo_admin', 'pa@example.com', 'StrongPass123!')
        self.client = Client()
        self.now = timezone.now()

    def tearDown(self):
        self.override.disable()
        self._temp_media.cleanup()
        super().tearDown()

    def test_campaign_admin_renders_cleanly(self):
        campaign = Campaign.objects.create(
            name='Diwali Test Campaign',
            headline='Festive Shine',
            is_active=True,
            start_date=self.now - timedelta(days=1),
            end_date=self.now + timedelta(days=2),
        )
        self.client.force_login(self.admin_user)
        r_list = self.client.get(reverse('admin:promotions_campaign_changelist'))
        self.assertEqual(r_list.status_code, 200)
        r_change = self.client.get(reverse('admin:promotions_campaign_change', args=[campaign.pk]))
        self.assertEqual(r_change.status_code, 200)

    def test_homepage_golden_rule_when_promotions_off(self):
        Campaign.objects.create(name='Disabled Offer', is_active=False, show_hero_override=True, hero_display_type='CAMPAIGN')
        resp = self.client.get(reverse('home'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'id="heroCarousel"')
        self.assertNotContains(resp, 'promo-hero-override')

    def test_coupon_validation_api_edge_cases(self):
        PromotionalCoupon.objects.create(
            code='GOLD10',
            discount_type='PERCENT',
            discount_value=Decimal('10.00'),
            minimum_order_amount=Decimal('1000.00'),
            is_active=True,
            valid_from=self.now - timedelta(days=1),
            valid_to=self.now + timedelta(days=5),
        )
        url = reverse('promotions:validate_coupon_api')

        r_ok = self.client.post(url, {'code': 'gold10', 'cart_total': '5000'})
        self.assertEqual(r_ok.status_code, 200)
        self.assertTrue(r_ok.json()['valid'])
        self.assertEqual(r_ok.json()['discount_amount'], 500.0)

        r_bad_total = self.client.post(url, {'code': 'GOLD10', 'cart_total': '-100'})
        self.assertEqual(r_bad_total.status_code, 400)

        r_nan_total = self.client.post(url, {'code': 'GOLD10', 'cart_total': 'abc'})
        self.assertEqual(r_nan_total.status_code, 400)

        r_missing = self.client.post(url, {'code': 'NONEXISTENT', 'cart_total': '5000'})
        self.assertEqual(r_missing.status_code, 404)
