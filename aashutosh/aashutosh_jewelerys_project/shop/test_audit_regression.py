import io
import os
import tempfile
from decimal import Decimal
from unittest.mock import patch

from PIL import Image
from django.contrib.admin.sites import site as admin_site
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from shop.models import (
    Category,
    MetalRate,
    PopupMessage,
    Product,
    ProductImage,
    Reel,
    SignatureCollection,
    SignatureCollectionItem,
    SubCategory,
    Testimonial,
    Wishlist,
)
from shop.upload_utils import MAX_IMAGE_UPLOAD_SIZE_BYTES


def make_test_image(filename='test.jpg', fmt='JPEG', size=(120, 120), color='gold'):
    buf = io.BytesIO()
    img = Image.new('RGB', size, color=color)
    img.save(buf, format=fmt)
    ext_map = {'JPEG': 'image/jpeg', 'PNG': 'image/png', 'WEBP': 'image/webp'}
    return SimpleUploadedFile(filename, buf.getvalue(), content_type=ext_map.get(fmt, 'image/jpeg'))


class AdminProductCreationReliabilityTests(TestCase):
    def setUp(self):
        self._temp_media = tempfile.TemporaryDirectory()
        self.override = override_settings(MEDIA_ROOT=self._temp_media.name)
        self.override.enable()

        self.admin_user = User.objects.create_superuser('admin_qa', 'admin@example.com', 'StrongPass123!')
        self.staff_denied_user = User.objects.create_user('customer_qa', 'cust@example.com', 'StrongPass123!')
        self.client = Client()
        self.client.force_login(self.admin_user)

        self.category = Category.objects.create(name='Necklaces', sort_order=1)
        self.subcategory = SubCategory.objects.create(category=self.category, name='Bridal Sets', is_featured=True)

        MetalRate.objects.create(
            metal_type='GOLD_22K',
            purity=Decimal('91.60'),
            rate_per_gram=Decimal('8732.00'),
            making_charge=Decimal('500.00'),
            making_type='FIXED',
            gst_percentage=Decimal('3.00'),
            status=True,
        )
        MetalRate.objects.create(
            metal_type='SILVER',
            purity=Decimal('92.50'),
            rate_per_gram=Decimal('112.50'),
            making_charge=Decimal('40.00'),
            making_type='FIXED',
            gst_percentage=Decimal('3.00'),
            status=True,
        )
        MetalRate.objects.create(
            metal_type='PLATINUM_950',
            purity=Decimal('95.00'),
            rate_per_gram=Decimal('3500.00'),
            making_charge=Decimal('600.00'),
            making_type='FIXED',
            gst_percentage=Decimal('3.00'),
            status=True,
        )

    def tearDown(self):
        self.override.disable()
        self._temp_media.cleanup()
        super().tearDown()

    def _base_product_payload(self, **overrides):
        data = {
            'name': 'Royal Kundan Necklace',
            'subcategory': str(self.subcategory.id),
            'description': 'Handcrafted bridal piece',
            'badge': 'NEW',
            'in_stock': 'on',
            'metal_type': 'GOLD',
            'gold_purity': '22K',
            'silver_purity': 'STERLING',
            'platinum_purity': '950',
            'gross_weight': '25.500',
            'net_weight': '22.000',
            'gold_weight': '22.000',
            'silver_weight': '0',
            'platinum_weight': '0',
            'diamond_weight': '0',
            'stone_type': 'NONE',
            'color': 'GOLD',
            'gold_value': '0',
            'silver_value': '0',
            'platinum_value': '0',
            'stone_value': '0',
            'making_per_gram': '0',
            'making_charges': '0',
            'gst': '0',
            'price': '0.00',
            'images-TOTAL_FORMS': '3',
            'images-INITIAL_FORMS': '0',
            'images-MIN_NUM_FORMS': '0',
            'images-MAX_NUM_FORMS': '1000',
        }
        data.update(overrides)
        return data

    def test_repeated_product_creation_and_editing_stress(self):
        """Simulate 20 consecutive admin product creations with multiple images & edits."""
        url = reverse('admin:shop_product_add')
        for idx in range(20):
            metal = ('GOLD', 'SILVER', 'PLATINUM')[idx % 3]
            payload = self._base_product_payload(
                name=f'Automated Stress Product {idx}',
                metal_type=metal,
                net_weight=f'{10 + idx}.250',
                image=make_test_image(f'main_{idx}.jpg'),
                **{
                    'images-0-image': make_test_image(f'gal0_{idx}.png', fmt='PNG'),
                    'images-0-alt_text': f'Angle 1 #{idx}',
                    'images-1-image': make_test_image(f'gal1_{idx}.webp', fmt='WEBP'),
                    'images-1-alt_text': f'Angle 2 #{idx}',
                },
            )
            response = self.client.post(url, payload)
            self.assertEqual(response.status_code, 302, f'Failed on iteration {idx}')

        self.assertEqual(Product.objects.count(), 20)
        self.assertEqual(ProductImage.objects.count(), 40)

        # Edit an existing product and verify persistence
        first_product = Product.objects.get(name='Automated Stress Product 0')
        change_url = reverse('admin:shop_product_change', args=[first_product.pk])
        existing_gallery = list(first_product.images.all())
        edit_payload = self._base_product_payload(
            name='Automated Stress Product 0 Updated',
            net_weight='15.000',
            **{
                'images-TOTAL_FORMS': str(len(existing_gallery) + 1),
                'images-INITIAL_FORMS': str(len(existing_gallery)),
                'images-0-id': str(existing_gallery[0].id),
                'images-0-product': str(first_product.id),
                'images-0-alt_text': 'Updated alt',
                'images-1-id': str(existing_gallery[1].id),
                'images-1-product': str(first_product.id),
                'images-1-DELETE': 'on',
            },
        )
        edit_resp = self.client.post(change_url, edit_payload)
        self.assertEqual(edit_resp.status_code, 302)
        first_product.refresh_from_db()
        self.assertEqual(first_product.name, 'Automated Stress Product 0 Updated')
        self.assertEqual(first_product.images.count(), 1)

    def test_long_unicode_and_duplicate_filenames_stay_under_db_limit(self):
        """Long WhatsApp/phone filenames & duplicate names must never overflow varchar(100)."""
        long_name = 'WhatsApp Image 2026-08-21 at 14.51.23 💖 ' + ('necklace_' * 10) + '.jpeg'
        payload1 = self._base_product_payload(
            name='Long Filename Product 1',
            image=make_test_image(long_name),
            **{'images-0-image': make_test_image(long_name)},
        )
        payload2 = self._base_product_payload(
            name='Long Filename Product 2',
            image=make_test_image(long_name),
            **{'images-0-image': make_test_image(long_name)},
        )
        r1 = self.client.post(reverse('admin:shop_product_add'), payload1)
        r2 = self.client.post(reverse('admin:shop_product_add'), payload2)
        self.assertEqual(r1.status_code, 302)
        self.assertEqual(r2.status_code, 302)

        for prod in Product.objects.all():
            self.assertLessEqual(len(prod.image.name), 100)
        for img in ProductImage.objects.all():
            self.assertLessEqual(len(img.image.name), 100)
        # Ensure filenames are unique (no overwrite)
        paths = list(Product.objects.values_list('image', flat=True))
        self.assertEqual(len(paths), len(set(paths)))

    def test_high_value_product_does_not_crash_decimal_overflow(self):
        """Regression test for DecimalField InvalidOperation crash on large totals."""
        MetalRate.objects.filter(metal_type='GOLD_22K').update(rate_per_gram=Decimal('87320.00'))
        payload = self._base_product_payload(
            name='Heavy High Value Set',
            net_weight='1200.000',
            gold_weight='1200.000',
        )
        resp = self.client.post(reverse('admin:shop_product_add'), payload)
        self.assertEqual(resp.status_code, 302)
        prod = Product.objects.get(name='Heavy High Value Set')
        self.assertGreater(prod.price, Decimal('100000000.00'))
        self.assertEqual(prod.price, prod.total_price)
        prod.full_clean()  # Must pass model validation cleanly

    def test_manual_price_silver_and_platinum_in_admin(self):
        """Manual price override for Silver/Platinum saves silver_value/platinum_value or direct price."""
        silver_payload = self._base_product_payload(
            name='Manual Silver Anklet',
            metal_type='SILVER',
            is_manual_price='on',
            silver_value='4000.00',
            making_charges='500.00',
            stone_value='500.00',
        )
        resp = self.client.post(reverse('admin:shop_product_add'), silver_payload)
        self.assertEqual(resp.status_code, 302)
        silver = Product.objects.get(name='Manual Silver Anklet')
        # Taxable = 5000, GST 3% = 150, Total = 5150
        self.assertEqual(silver.price, Decimal('5150.00'))

        direct_payload = self._base_product_payload(
            name='Direct Manual Price Ring',
            metal_type='PLATINUM',
            is_manual_price='on',
            price='42000.00',
        )
        resp2 = self.client.post(reverse('admin:shop_product_add'), direct_payload)
        self.assertEqual(resp2.status_code, 302)
        direct = Product.objects.get(name='Direct Manual Price Ring')
        self.assertEqual(direct.price, Decimal('42000.00'))

    def test_invalid_product_and_upload_do_not_create_partial_records(self):
        """Blank name, negative values, bad extension, or oversized image must fail cleanly."""
        url = reverse('admin:shop_product_add')

        # 1. Blank name
        r_blank = self.client.post(url, self._base_product_payload(name='   '))
        self.assertEqual(r_blank.status_code, 200)
        self.assertEqual(Product.objects.count(), 0)

        # 2. Negative weight
        r_neg = self.client.post(url, self._base_product_payload(net_weight='-5.000'))
        self.assertEqual(r_neg.status_code, 200)
        self.assertEqual(Product.objects.count(), 0)

        # 3. Unsupported extension (.svg)
        bad_file = SimpleUploadedFile('xss.svg', b'<svg></svg>', content_type='image/svg+xml')
        r_bad = self.client.post(url, self._base_product_payload(image=bad_file))
        self.assertEqual(r_bad.status_code, 200)
        self.assertEqual(Product.objects.count(), 0)

        # 4. Inline gallery error rolls back parent product atomically
        r_inline_err = self.client.post(
            url,
            self._base_product_payload(
                name='Atomic Rollback Test',
                image=make_test_image('ok.jpg'),
                **{'images-0-alt_text': 'Missing image file'},
            ),
        )
        self.assertEqual(r_inline_err.status_code, 200)
        self.assertEqual(Product.objects.count(), 0)
        self.assertEqual(ProductImage.objects.count(), 0)

        # 5. Oversized image validation
        oversized = make_test_image('big.jpg')
        oversized.size = MAX_IMAGE_UPLOAD_SIZE_BYTES + 1
        with self.assertRaises(ValidationError):
            from shop.upload_utils import validate_image_upload
            validate_image_upload(oversized)

        # 6. Spoofed MIME / corrupted bytes image & video validation
        from shop.upload_utils import validate_image_upload, validate_video_upload
        spoofed_img = SimpleUploadedFile('fake.jpg', b'<html><script>alert(1)</script></html>', content_type='text/html')
        with self.assertRaises(ValidationError):
            validate_image_upload(spoofed_img)

        corrupt_img = SimpleUploadedFile('corrupt.jpg', b'not-real-jpeg-bytes', content_type='image/jpeg')
        with self.assertRaises(ValidationError):
            validate_image_upload(corrupt_img)

        spoofed_vid = SimpleUploadedFile('fake.mp4', b'not-a-valid-mp4-header', content_type='video/mp4')
        with self.assertRaises(ValidationError):
            validate_video_upload(spoofed_vid)

        valid_mp4 = SimpleUploadedFile('reel.mp4', b'\x00\x00\x00\x18ftypmp42\x00\x00\x00\x00', content_type='video/mp4')
        validate_video_upload(valid_mp4)

        # 7. Aggregate gallery upload limit rejects >45 MB combined request
        from django.forms import inlineformset_factory
        from shop.admin import ProductImageInlineFormSet
        GalleryFormSet = inlineformset_factory(Product, ProductImage, fields=('image', 'alt_text'), formset=ProductImageInlineFormSet, extra=4)
        parent = Product.objects.create(name='Gallery Limit Parent', subcategory=self.subcategory)
        img_a = make_test_image('g1.jpg')
        img_b = make_test_image('g2.jpg')
        img_c = make_test_image('g3.jpg')
        img_d = make_test_image('g4.jpg')
        for f in (img_a, img_b, img_c, img_d):
            f.size = 12 * 1024 * 1024  # 4 x 12 MB = 48 MB > 45 MB
        fs = GalleryFormSet(
            data={
                'images-TOTAL_FORMS': '4',
                'images-INITIAL_FORMS': '0',
                'images-MIN_NUM_FORMS': '0',
                'images-MAX_NUM_FORMS': '1000',
            },
            files={
                'images-0-image': img_a,
                'images-1-image': img_b,
                'images-2-image': img_c,
                'images-3-image': img_d,
            },
            instance=parent,
            prefix='images',
        )
        self.assertFalse(fs.is_valid())
        self.assertIn('45 MB', ' '.join(fs.non_form_errors()))

    def test_admin_permissions_and_all_admin_changelists(self):
        """Ensure non-staff users cannot access admin and all registered admins render cleanly."""
        anon_client = Client()
        resp_anon = anon_client.get(reverse('admin:shop_product_changelist'))
        self.assertEqual(resp_anon.status_code, 302)

        non_staff_client = Client()
        non_staff_client.force_login(self.staff_denied_user)
        resp_non_staff = non_staff_client.get(reverse('admin:shop_product_changelist'))
        self.assertEqual(resp_non_staff.status_code, 302)

        for model in (Category, SubCategory, Product, MetalRate, Testimonial, Reel, PopupMessage, SignatureCollection, Wishlist):
            changelist_url = reverse(f'admin:{model._meta.app_label}_{model._meta.model_name}_changelist')
            resp = self.client.get(changelist_url)
            self.assertEqual(resp.status_code, 200, f'Changelist failed for {model.__name__}')


class PlatformEndToEndAndSecurityTests(TestCase):
    def setUp(self):
        self._temp_media = tempfile.TemporaryDirectory()
        self.override = override_settings(MEDIA_ROOT=self._temp_media.name)
        self.override.enable()

        self.user = User.objects.create_user('buyer1', 'buyer1@example.com', 'SafePass123!')
        self.other_user = User.objects.create_user('buyer2', 'buyer2@example.com', 'SafePass123!')
        self.client = Client()

        self.category = Category.objects.create(name='Rings')
        self.subcategory = SubCategory.objects.create(category=self.category, name='Gold Rings', is_featured=True)
        MetalRate.objects.create(
            metal_type='GOLD_22K',
            purity=Decimal('91.60'),
            rate_per_gram=Decimal('7000.00'),
            making_charge=Decimal('300.00'),
            making_type='FIXED',
            gst_percentage=Decimal('3.00'),
            status=True,
        )
        self.in_stock_product = Product.objects.create(
            name='Heritage Gold Ring',
            subcategory=self.subcategory,
            metal_type='GOLD',
            gold_purity='22K',
            gold_weight=Decimal('5.000'),
            in_stock=True,
            is_featured=True,
            badge='NEW',
            collection='Royal',
            description='Classic 22K handcrafted ring',
        )
        self.out_of_stock_product = Product.objects.create(
            name='Hidden Out of Stock Ring',
            subcategory=self.subcategory,
            metal_type='GOLD',
            gold_purity='22K',
            gold_weight=Decimal('4.000'),
            in_stock=False,
        )

    def tearDown(self):
        self.override.disable()
        self._temp_media.cleanup()
        super().tearDown()

    def test_product_visibility_sync_and_invalid_filter_resilience(self):
        # Out-of-stock excluded from category_products, shop, all_products, search
        cat_resp = self.client.get(reverse('category_products', args=[self.category.id]))
        self.assertEqual(cat_resp.status_code, 200)
        self.assertContains(cat_resp, 'Heritage Gold Ring')
        self.assertNotContains(cat_resp, 'Hidden Out of Stock Ring')

        # Invalid filter parameters must not crash with 500
        shop_resp = self.client.get(reverse('shop') + '?category=abc&price_min=notanumber&price_max=-50')
        self.assertEqual(shop_resp.status_code, 200)
        self.assertContains(shop_resp, 'Heritage Gold Ring')

    def test_search_across_fields_and_product_detail_properties(self):
        # Search by collection/description
        r_coll = self.client.get(reverse('search') + '?q=Royal')
        self.assertEqual(r_coll.status_code, 200)
        self.assertContains(r_coll, 'Heritage Gold Ring')

        # Product detail shows effective weights, purity, and wishlist state
        self.client.force_login(self.user)
        Wishlist.objects.create(user=self.user, product=self.in_stock_product)
        detail_resp = self.client.get(reverse('product_detail', args=[self.in_stock_product.pk]))
        self.assertEqual(detail_resp.status_code, 200)
        self.assertContains(detail_resp, 'In Wishlist')
        self.assertContains(detail_resp, '5.000 g')
        self.assertContains(detail_resp, '22K')

    def test_wishlist_toggle_auth_and_count_and_post_logout(self):
        toggle_url = reverse('wishlist_toggle', args=[self.in_stock_product.id])
        # Unauthenticated AJAX -> 401
        r_unauth = self.client.post(toggle_url, HTTP_X_REQUESTED_WITH='XMLHttpRequest')
        self.assertEqual(r_unauth.status_code, 401)

        # GET -> 405
        self.client.force_login(self.user)
        r_get = self.client.get(toggle_url)
        self.assertEqual(r_get.status_code, 405)

        # POST add & remove
        r_add = self.client.post(toggle_url, HTTP_X_REQUESTED_WITH='XMLHttpRequest')
        self.assertEqual(r_add.status_code, 200)
        self.assertEqual(r_add.json()['wishlist_count'], 1)
        self.assertTrue(r_add.json()['added'])

        r_rem = self.client.post(toggle_url, HTTP_X_REQUESTED_WITH='XMLHttpRequest')
        self.assertEqual(r_rem.status_code, 200)
        self.assertEqual(r_rem.json()['wishlist_count'], 0)
        self.assertFalse(r_rem.json()['added'])

        # Profile page logout uses POST form & works cleanly
        prof = self.client.get(reverse('profile'))
        self.assertEqual(prof.status_code, 200)
        self.assertContains(prof, f'action="{reverse("logout")}"')
        logout_resp = self.client.post(reverse('logout'))
        self.assertEqual(logout_resp.status_code, 302)

    def test_edit_profile_duplicate_username_and_invalid_email(self):
        self.client.force_login(self.user)
        resp_dup = self.client.post(reverse('edit_profile'), {
            'username': 'buyer2',
            'email': 'buyer1@example.com',
        })
        self.assertEqual(resp_dup.status_code, 302)
        self.user.refresh_from_db()
        self.assertEqual(self.user.username, 'buyer1')

        resp_bad_email = self.client.post(reverse('edit_profile'), {
            'username': 'buyer1',
            'email': 'not-an-email',
        })
        self.assertEqual(resp_bad_email.status_code, 302)
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, 'buyer1@example.com')

    def test_rate_calculator_rejects_negative_and_api_no_cache(self):
        resp_neg = self.client.get(reverse('rate_calculator') + '?metal=GOLD_22K&weight=-5')
        self.assertEqual(resp_neg.status_code, 200)
        self.assertIsNone(resp_neg.context['breakdown'])

        api_resp = self.client.get(reverse('get_metal_prices'))
        self.assertEqual(api_resp.status_code, 200)
        self.assertIn('no-store', api_resp.headers.get('Cache-Control', ''))

    def test_testimonial_upload_validation_and_path_traversal_guard(self):
        bad_img = SimpleUploadedFile('payload.svg', b'<svg></svg>', content_type='image/svg+xml')
        r_bad = self.client.post(reverse('submit_testimonial'), {
            'name': 'Tester',
            'rating': '5',
            'message': 'Nice!',
            'image': bad_img,
        })
        self.assertEqual(r_bad.status_code, 400)

        r_good = self.client.post(reverse('submit_testimonial'), {
            'name': 'Verified Client',
            'rating': '5',
            'message': 'Beautiful craftsmanship!',
            'image': make_test_image('review.png', fmt='PNG'),
        })
        self.assertEqual(r_good.status_code, 200)
        self.assertTrue(r_good.json()['success'])

        # Path traversal attempt on hero static route
        r_trav = self.client.get('/static/hero-section-imgs/../../aashutosh_jewelerys/settings.py')
        self.assertEqual(r_trav.status_code, 404)
