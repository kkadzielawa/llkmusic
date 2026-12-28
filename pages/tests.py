from unittest.mock import patch
import json

from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from .forms import CheckoutForm, ContactForm
from .models import AboutProfile, Course, Order, Performance, validate_performance_audio
from .stripe_test_utils import stripe_sdk
from blog.models import Post


@override_settings(PUBLIC_FORM_MIN_SECONDS=0)
class PagesTests(TestCase):
    def test_homepage_status_code(self):
        response = self.client.get('/')
        self.assertEqual(response.status_code, 200)

    def test_homepage_url_by_name(self):
        response = self.client.get(reverse('home'))
        self.assertEqual(response.status_code, 200)

    def test_homepage_uses_correct_template(self):
        response = self.client.get(reverse('home'))
        self.assertTemplateUsed(response, 'home.html')
        self.assertTemplateUsed(response, 'base.html')

    def test_homepage_contains_correct_html(self):
        response = self.client.get(reverse('home'))
        self.assertContains(response, '<h1 id="home-heading">Understand the music.<br><span>Make it your own.</span></h1>', html=False)
        self.assertContains(response, 'associated YouTube channel')
        self.assertContains(response, 'LLKMusicVideos')
        self.assertContains(response, 'fab fa-youtube')
        self.assertContains(response, 'class="youtube-channel-link"', html=False)
        self.assertContains(response, 'What are you working on?')
        self.assertContains(response, 'Start Learning')
        self.assertContains(response, 'Explore Courses')
        self.assertContains(response, 'Watch Performances')
        self.assertContains(response, 'Explore Services')
        self.assertContains(response, 'action="/#contact"')
        self.assertContains(response, 'name="name"')
        self.assertContains(response, 'name="email"')
        self.assertContains(response, 'name="services"')
        self.assertContains(response, 'name="message"')
        self.assertNotContains(response, 'Shopping Cart')
        self.assertContains(response, 'Add to Cart')

    def test_global_navigation_links_to_requested_sections_and_pages(self):
        response = self.client.get(reverse('home'))
        for href, label in [
            ('/learn/', 'Learn'),
            ('/courses/', 'Courses'),
            ('/#tools', 'Tools'),
            ('/#repertoire', 'Repertoire'),
            ('/performances/', 'Performances'),
            ('/services/', 'Services'),
            ('/about/', 'About'),
            ('/#contact', 'Contact'),
        ]:
            self.assertContains(response, f'href="{href}"')
            self.assertContains(response, f'>{label}</a>', html=False)
        for section_id in ('tools', 'repertoire', 'performances', 'about', 'contact'):
            self.assertContains(response, f'id="{section_id}"', html=False)
        self.assertContains(response, 'aria-expanded="false"')
        self.assertContains(response, 'aria-controls="nav-menu"')
        self.assertContains(response, 'class="brand__logo"')

    def test_homepage_features_available_courses_and_only_published_articles(self):
        author = User.objects.create_user(username='music-author', password='unused')
        Course.objects.create(
            slug='featured-foundations', name='Featured Foundations', category='Course',
            description='A real course description.', price='39.00', is_available=True,
        )
        Course.objects.create(
            slug='hidden-foundations', name='Hidden Foundations', category='Course',
            description='Not available.', price='39.00', is_available=False,
        )
        Post.objects.create(
            title='Published lesson', slug='published-lesson', author=author,
            body='<p>Learn how music works from the ground up.</p>', published=True,
        )
        Post.objects.create(
            title='Draft lesson', slug='draft-lesson', author=author,
            body='This should not appear on the homepage.', published=False,
        )

        response = self.client.get(reverse('home'))

        self.assertContains(response, 'Featured Foundations')
        self.assertContains(response, 'Published lesson')
        self.assertNotContains(response, 'Hidden Foundations')
        self.assertNotContains(response, 'Draft lesson')
        self.assertContains(response, 'data-product-id="featured-foundations"')
        self.assertNotContains(response, 'No lessons published yet')

    def test_homepage_labels_unpublished_sections_without_fabricating_content(self):
        response = self.client.get(reverse('home'))
        self.assertContains(response, 'No lessons published yet')
        self.assertContains(response, 'No performances have been published in this portfolio yet')
        self.assertContains(response, 'Practice and reference tools are not published here yet.')
        self.assertContains(response, 'A public repertoire library is not available here yet.')

    @override_settings(
        EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',
        DEFAULT_FROM_EMAIL='LLKMusic <sender@example.com>',
        CONTACT_FORM_RECIPIENTS=['kkadzi25@gmail.com'],
    )
    def test_contact_form_valid_submission_sends_email(self):
        response = self.client.post(reverse('home'), {
            'submission_token': ContactForm().initial['submission_token'],
            'name': 'Miles Davis',
            'email': 'miles@example.com',
            'services': 'learn',
            'message': 'I would like to book a private lesson next month.',
        })

        self.assertRedirects(response, '/#contact', fetch_redirect_response=False)
        self.assertEqual(len(mail.outbox), 1)
        sent_email = mail.outbox[0]
        self.assertEqual(sent_email.to, ['kkadzi25@gmail.com'])
        self.assertEqual(sent_email.reply_to, ['miles@example.com'])
        self.assertIn('Learning Sessions', sent_email.subject)
        self.assertIn('Miles Davis', sent_email.body)
        self.assertIn('miles@example.com', sent_email.body)
        self.assertIn('Learning Sessions', sent_email.body)
        self.assertIn('I would like to book a private lesson next month.', sent_email.body)

    @override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
    def test_contact_form_invalid_submission_does_not_send_email(self):
        response = self.client.post(reverse('home'), {
            'submission_token': ContactForm().initial['submission_token'],
            'name': '',
            'email': 'not-an-email',
            'services': 'learn',
            'message': 'short',
        })

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Please fix the highlighted fields and try again.')
        self.assertEqual(len(mail.outbox), 0)


    @override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
    def test_contact_form_honeypot_submission_does_not_send_email(self):
        response = self.client.post(reverse('home'), {
            'submission_token': ContactForm().initial['submission_token'],
            'name': 'Spam Sender',
            'email': 'spam@example.com',
            'services': 'other',
            'message': 'This message has enough characters to pass validation.',
            'website': 'https://example.com',
        })

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(mail.outbox), 0)

    @override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
    @patch('pages.views.logger.exception')
    @patch('pages.views.EmailMessage.send', side_effect=OSError('SMTP timeout'))
    def test_contact_form_email_failure_returns_error_message(self, mock_send, mock_logger_exception):
        response = self.client.post(reverse('home'), {
            'submission_token': ContactForm().initial['submission_token'],
            'name': 'John Coltrane',
            'email': 'john@example.com',
            'services': 'record',
            'message': 'I would like to discuss a recording session soon.',
        })

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Sorry, your message could not be sent.')
        self.assertEqual(len(mail.outbox), 0)
        mock_send.assert_called_once_with(fail_silently=False)
        mock_logger_exception.assert_called_once_with('Contact form email delivery failed')

    def test_courses_page_status_code(self):
        response = self.client.get(reverse('courses'))
        self.assertEqual(response.status_code, 200)

    def test_courses_page_uses_correct_template(self):
        response = self.client.get(reverse('courses'))
        self.assertTemplateUsed(response, 'courses.html')
        self.assertTemplateUsed(response, 'base.html')

    def test_courses_page_no_longer_shows_cart_panel(self):
        response = self.client.get(reverse('courses'))
        self.assertContains(response, 'LLKMusic Courses')
        self.assertContains(response, 'Add to Cart')
        self.assertContains(response, 'data-product-id="blues-foundations"')
        self.assertContains(response, 'data-product-id="jazz-chords"')
        self.assertContains(response, 'data-product-id="private-session"')
        self.assertNotContains(response, 'Shopping Cart')
        self.assertNotContains(response, 'cart-items')

    def test_courses_page_renders_available_admin_courses(self):
        Course.objects.create(
            slug='bebop-lines',
            name='Bebop Line Builder',
            category='Course',
            description='Build bebop language over common progressions.',
            price='59.00',
            display_order=5,
        )

        response = self.client.get(reverse('courses'))

        self.assertContains(response, 'Bebop Line Builder')
        self.assertContains(response, 'data-product-id="bebop-lines"')
        self.assertContains(response, 'data-product-price="59.00"')

    def test_courses_page_hides_unavailable_courses(self):
        Course.objects.create(
            slug='archived-course',
            name='Archived Course',
            category='Course',
            description='This should not be visible.',
            price='29.00',
            is_available=False,
        )

        response = self.client.get(reverse('courses'))

        self.assertNotContains(response, 'Archived Course')
        self.assertNotContains(response, 'data-product-id="archived-course"')

    def test_cart_page_status_code(self):
        response = self.client.get(reverse('cart'))
        self.assertEqual(response.status_code, 200)

    def test_cart_page_uses_correct_template(self):
        response = self.client.get(reverse('cart'))
        self.assertTemplateUsed(response, 'cart.html')
        self.assertTemplateUsed(response, 'base.html')

    def test_cart_page_contains_cart_only_copy(self):
        response = self.client.get(reverse('cart'))
        self.assertContains(response, 'Review your selected items')
        self.assertContains(response, 'Shopping Cart')
        self.assertContains(response, 'Pay with Stripe')
        self.assertContains(response, reverse('cart_checkout'))
        self.assertNotContains(response, 'Add to Cart')

    def test_services_page_status_code(self):
        response = self.client.get(reverse('services'))
        self.assertEqual(response.status_code, 200)

    def test_services_page_uses_correct_template(self):
        response = self.client.get(reverse('services'))
        self.assertTemplateUsed(response, 'services.html')
        self.assertTemplateUsed(response, 'base.html')

    def test_services_page_contains_service_copy(self):
        response = self.client.get(reverse('services'))
        self.assertContains(response, 'Cover Band Performances')
        self.assertContains(response, 'Recording Sessions')
        self.assertContains(response, 'Mixing and Mastering')


@override_settings(
    EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',
    DEFAULT_FROM_EMAIL='LLKMusic <sender@example.com>',
    CONTACT_FORM_RECIPIENTS=['orders@example.com'],
    PUBLIC_FORM_MIN_SECONDS=0,
    STRIPE_SECRET_KEY='sk_test_checkout_unit_tests',
    STRIPE_WEBHOOK_SECRET='whsec_checkout_unit_tests',
)
class CheckoutTests(TestCase):
    @patch('pages.views._stripe_sdk')
    def test_valid_checkout_creates_pending_order_and_returns_hosted_session(self, mock_stripe_sdk):
        mock_stripe_sdk.return_value = stripe_sdk()
        response = self.client.post(
            reverse('cart_checkout'),
            data=json.dumps({
                'submission_token': CheckoutForm().initial['submission_token'],
                'customer': {
                    'name': 'Wes Montgomery',
                    'email': 'wes@example.com',
                    'notes': 'I prefer evenings.',
                },
                'items': [
                    {'id': 'blues-foundations', 'quantity': 2},
                    {'id': 'private-session', 'quantity': 1},
                ],
            }),
            content_type='application/json',
        )

        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data['checkout_url'], 'https://checkout.stripe.test/cs_test_checkout_123')

        order = Order.objects.get()
        self.assertEqual(order.customer_name, 'Wes Montgomery')
        self.assertEqual(order.customer_email, 'wes@example.com')
        self.assertEqual(order.subtotal, 173)
        self.assertEqual(order.status, Order.STATUS_PENDING)
        self.assertEqual(order.stripe_session_id, 'cs_test_checkout_123')
        self.assertEqual(order.items.count(), 2)
        self.assertEqual(len(mail.outbox), 0)
        stripe_call = mock_stripe_sdk.return_value.v1.checkout.sessions.create.call_args
        create_params = stripe_call.kwargs['params']
        self.assertEqual(create_params['mode'], 'payment')
        self.assertEqual(create_params['line_items'][0]['price_data']['unit_amount'], 4900)
        self.assertEqual(create_params['line_items'][0]['quantity'], 2)
        self.assertEqual(create_params['line_items'][1]['price_data']['unit_amount'], 7500)
        self.assertEqual(create_params['line_items'][1]['quantity'], 1)
        self.assertEqual(stripe_call.kwargs['options']['idempotency_key'], str(order.order_number))

    def test_checkout_rejects_unknown_product(self):
        response = self.client.post(
            reverse('cart_checkout'),
            data=json.dumps({
                'submission_token': CheckoutForm().initial['submission_token'],
                'customer': {
                    'name': 'Visitor',
                    'email': 'visitor@example.com',
                },
                'items': [
                    {'id': 'unknown-product', 'quantity': 1},
                ],
            }),
            content_type='application/json',
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(Order.objects.count(), 0)
        self.assertEqual(len(mail.outbox), 0)

    def test_checkout_rejects_missing_customer_email(self):
        response = self.client.post(
            reverse('cart_checkout'),
            data=json.dumps({
                'submission_token': CheckoutForm().initial['submission_token'],
                'customer': {
                    'name': 'Visitor',
                    'email': 'not-an-email',
                },
                'items': [
                    {'id': 'jazz-chords', 'quantity': 1},
                ],
            }),
            content_type='application/json',
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(Order.objects.count(), 0)

    @patch('pages.views._stripe_sdk')
    def test_checkout_merges_duplicate_products(self, mock_stripe_sdk):
        mock_stripe_sdk.return_value = stripe_sdk()
        response = self.client.post(
            reverse('cart_checkout'),
            data=json.dumps({
                'submission_token': CheckoutForm().initial['submission_token'],
                'customer': {
                    'name': 'Grant Green',
                    'email': 'grant@example.com',
                },
                'items': [
                    {'id': 'jazz-chords', 'quantity': 1},
                    {'id': 'jazz-chords', 'quantity': 2},
                ],
            }),
            content_type='application/json',
        )

        self.assertEqual(response.status_code, 200)
        order = Order.objects.get()
        self.assertEqual(order.subtotal, 105)
        item = order.items.get()
        self.assertEqual(item.product_id, 'jazz-chords')
        self.assertEqual(item.quantity, 3)
        self.assertEqual(item.line_total, 105)
        self.assertEqual(response.json()['checkout_url'], 'https://checkout.stripe.test/cs_test_checkout_123')
        self.assertEqual(
            mock_stripe_sdk.return_value.v1.checkout.sessions.create.call_args.kwargs[
                'params'
            ]['line_items'][0]['quantity'],
            3,
        )

    @patch('pages.views._stripe_sdk')
    def test_checkout_accepts_admin_created_course(self, mock_stripe_sdk):
        mock_stripe_sdk.return_value = stripe_sdk()
        Course.objects.create(
            slug='solo-guitar',
            name='Solo Guitar Arranging',
            category='Course',
            description='Arrange melody, bass, and inner voices for solo guitar.',
            price='64.00',
        )

        response = self.client.post(
            reverse('cart_checkout'),
            data=json.dumps({
                'submission_token': CheckoutForm().initial['submission_token'],
                'customer': {
                    'name': 'Emily Remler',
                    'email': 'emily@example.com',
                },
                'items': [
                    {'id': 'solo-guitar', 'quantity': 2},
                ],
            }),
            content_type='application/json',
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['checkout_url'], 'https://checkout.stripe.test/cs_test_checkout_123')
        order = Order.objects.get()
        self.assertEqual(order.subtotal, 128)
        self.assertEqual(order.items.get().product_name, 'Solo Guitar Arranging')

    def test_checkout_rejects_unavailable_course(self):
        Course.objects.create(
            slug='draft-course',
            name='Draft Course',
            category='Course',
            description='Not ready yet.',
            price='40.00',
            is_available=False,
        )

        response = self.client.post(
            reverse('cart_checkout'),
            data=json.dumps({
                'submission_token': CheckoutForm().initial['submission_token'],
                'customer': {
                    'name': 'Visitor',
                    'email': 'visitor@example.com',
                },
                'items': [
                    {'id': 'draft-course', 'quantity': 1},
                ],
            }),
            content_type='application/json',
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(Order.objects.count(), 0)

    def test_checkout_rejects_duplicate_products_over_quantity_limit(self):
        response = self.client.post(
            reverse('cart_checkout'),
            data=json.dumps({
                'submission_token': CheckoutForm().initial['submission_token'],
                'customer': {
                    'name': 'Visitor',
                    'email': 'visitor@example.com',
                },
                'items': [
                    {'id': 'private-session', 'quantity': 20},
                    {'id': 'private-session', 'quantity': 1},
                ],
            }),
            content_type='application/json',
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(Order.objects.count(), 0)

    def test_checkout_rejects_invalid_json(self):
        response = self.client.post(
            reverse('cart_checkout'),
            data='{',
            content_type='application/json',
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(Order.objects.count(), 0)

    def test_checkout_rejects_non_object_json(self):
        response = self.client.post(
            reverse('cart_checkout'),
            data=json.dumps([]),
            content_type='application/json',
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(Order.objects.count(), 0)


@override_settings(SECURE_SSL_REDIRECT=False, ALLOWED_HOSTS=['testserver', 'www.llkmusic.com'])
class SEOTests(TestCase):
    def test_course_content_cannot_close_json_ld_script(self):
        course = Course.objects.first()
        course.name = '</script><script>alert("xss")</script>'
        course.save()
        response = self.client.get(reverse('courses'))
        self.assertNotContains(response, '</script><script>alert("xss")</script>')
        self.assertContains(response, '\\u003C/script\\u003E')
        self.assertEqual(json.loads(response.context['json_ld'])['itemListElement'][0]['name'], course.name)

    def test_homepage_has_search_metadata(self):
        response = self.client.get(reverse('home'))
        self.assertContains(
            response,
            '<title>LLKMusic | Music Education, Blues &amp; Jazz</title>',
            html=False,
        )
        self.assertContains(response, 'name="description"', html=False)
        self.assertContains(response, 'Konrad Kadzielawa', html=False)
        self.assertContains(response, 'associated YouTube channel', html=False)
        self.assertContains(response, 'llkmusicvideos', html=False)
        self.assertContains(response, 'blues &amp; jazz Chicago', html=False)
        self.assertContains(response, 'property="og:site_name" content="LLKMusic"', html=False)
        self.assertContains(response, '<link rel="canonical" href="https://www.llkmusic.com/">', html=False)
        self.assertRegex(
            response.content.decode(),
            r'rel="icon" href="/static/img/logo(?:\.[0-9a-f]+)?\.jpg" type="image/jpeg"',
        )
        self.assertContains(response, 'application/ld+json')
        self.assertContains(response, '"@type": "WebSite"')
        self.assertContains(response, '"alternateName": ["LLK Music", "llkmusic", "LLKMusicVideos", "llkmusicvideos"]', html=False)

    def test_robots_txt_lists_sitemap(self):
        response = self.client.get(reverse('robots_txt'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'User-agent: *')
        self.assertContains(response, 'Sitemap:')
        self.assertContains(response, f'https://www.llkmusic.com{reverse("sitemap_xml")}')

    def test_sitemap_contains_public_pages_and_excludes_cart(self):
        public_performance = Performance.objects.create(
            title='Sitemap performance', slug='sitemap-performance', published=True,
        )
        Performance.objects.create(title='Draft performance', slug='draft-sitemap-performance')
        response = self.client.get(reverse('sitemap_xml'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'https://www.llkmusic.com/')
        self.assertContains(response, 'https://www.llkmusic.com/learn/')
        self.assertContains(response, f'https://www.llkmusic.com{reverse("about")}')
        self.assertContains(response, f'https://www.llkmusic.com{reverse("performances")}')
        self.assertContains(response, f'https://www.llkmusic.com{public_performance.get_absolute_url()}')
        self.assertNotContains(response, 'draft-sitemap-performance')
        self.assertContains(response, f'https://www.llkmusic.com{reverse("blog:post_list")}')
        self.assertContains(response, f'https://www.llkmusic.com{reverse("courses")}')
        self.assertContains(response, f'https://www.llkmusic.com{reverse("services")}')
        self.assertNotContains(response, reverse('cart'))

    def test_cart_page_is_noindex(self):
        response = self.client.get(reverse('cart'))
        self.assertContains(response, 'name="robots" content="noindex, nofollow"', html=False)


class MusicianPortfolioTests(TestCase):
    def create_performance(self, **overrides):
        values = {
            'title': 'Chicago Blues Set',
            'slug': 'chicago-blues-set',
            'description': 'A published performance description.',
            'genre': 'Blues',
            'instruments': 'Guitar',
            'performance_type': Performance.TYPE_SOLO,
            'youtube_video_url': 'https://www.youtube.com/watch?v=abcdefghijk',
            'published': True,
        }
        values.update(overrides)
        return Performance.objects.create(**values)

    def test_about_page_renders_existing_bio_and_philosophy_and_hides_unfilled_sections(self):
        response = self.client.get(reverse('about'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'I’m Konrad Kadzielawa, a Chicago-based blues and jazz musician.')
        self.assertContains(response, 'I started playing guitar at 14')
        self.assertContains(response, 'My approach starts with understanding why music works.')
        self.assertContains(response, 'Instruments &amp; genres')
        self.assertContains(response, 'Guitar')
        self.assertContains(response, 'Piano')
        self.assertContains(response, 'Public profiles')
        self.assertNotContains(response, 'Influences</h2>')
        self.assertNotContains(response, 'Performance experience</p>')
        self.assertContains(response, 'property="og:type" content="profile"', html=False)
        self.assertRegex(
            response.content.decode(),
            r'/static/img/personal_pic(?:\.[0-9a-f]+)?\.jpg',
        )

    def test_about_profile_and_performance_are_editable_in_admin(self):
        staff = User.objects.create_superuser(username='portfolio-editor', password='test-pass')
        self.client.force_login(staff)

        profile = AboutProfile.objects.first()
        profile_response = self.client.get(reverse('admin:pages_aboutprofile_change', args=[profile.pk]))
        performance_response = self.client.get(reverse('admin:pages_performance_add'))

        self.assertEqual(profile_response.status_code, 200)
        self.assertContains(profile_response, 'name="influences"')
        self.assertContains(profile_response, 'name="performance_experience"')
        self.assertEqual(performance_response.status_code, 200)
        self.assertContains(performance_response, 'name="youtube_video_url"')
        self.assertContains(performance_response, 'name="audio_file"')
        self.assertContains(performance_response, 'name="educational_articles"')

    def test_performance_index_hides_drafts_and_filter_matches_genre_and_type(self):
        self.create_performance()
        self.create_performance(
            title='Jazz Band', slug='jazz-band', genre='Jazz', performance_type=Performance.TYPE_BAND,
        )
        self.create_performance(
            title='Unpublished take', slug='unpublished-take', published=False,
        )

        response = self.client.get(reverse('performances'))
        filtered = self.client.get(reverse('performances'), {'genre': 'Jazz', 'type': Performance.TYPE_BAND})

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Chicago Blues Set')
        self.assertContains(response, 'Jazz Band')
        self.assertNotContains(response, 'Unpublished take')
        self.assertContains(filtered, 'Jazz Band')
        self.assertNotContains(filtered, 'Chicago Blues Set')

    def test_performance_index_and_homepage_do_not_invent_entries(self):
        response = self.client.get(reverse('performances'))
        homepage = self.client.get(reverse('home'))

        self.assertContains(response, 'No performances have been published in this portfolio yet')
        self.assertContains(homepage, 'No performances have been published in this portfolio yet')
        self.assertNotContains(response, 'Chicago Blues Set')

    def test_homepage_only_features_published_performances_marked_featured(self):
        self.create_performance(title='Featured blues', slug='featured-blues', featured=True)
        self.create_performance(title='Not featured', slug='not-featured')
        self.create_performance(title='Draft feature', slug='draft-feature', featured=True, published=False)

        response = self.client.get(reverse('home'))

        self.assertContains(response, 'Featured blues')
        self.assertNotContains(response, 'Not featured')
        self.assertNotContains(response, 'Draft feature')

    def test_performance_detail_has_safe_embed_audio_and_published_related_lessons(self):
        author = User.objects.create_user(username='lesson-author', password='unused')
        public_post = Post.objects.create(
            title='A published lesson', slug='published-performance-lesson', author=author,
            body='<p>Lesson copy.</p>', published=True,
        )
        draft_post = Post.objects.create(
            title='A draft lesson', slug='draft-performance-lesson', author=author,
            body='Draft copy.', published=False,
        )
        performance = self.create_performance(
            audio_file='performances/audio/blues-set.mp3',
            recorded_on='2025-03-10', repertoire_title='Blues Study', repertoire_credit='Konrad Kadzielawa',
        )
        performance.educational_articles.add(public_post, draft_post)

        response = self.client.get(performance.get_absolute_url())

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'youtube-nocookie.com/embed/abcdefghijk')
        self.assertContains(response, 'title="Chicago Blues Set video"', html=False)
        self.assertContains(response, '<audio controls preload="none">', html=False)
        self.assertContains(response, 'A published lesson')
        self.assertNotContains(response, 'A draft lesson')
        self.assertContains(response, 'Blues Study')
        self.assertContains(response, 'property="og:type" content="video.other"', html=False)

    def test_draft_performance_detail_is_not_public(self):
        performance = self.create_performance(published=False)
        response = self.client.get(performance.get_absolute_url())
        self.assertEqual(response.status_code, 404)

    def test_youtube_urls_only_generate_embed_for_secure_valid_video_urls(self):
        performance = self.create_performance(youtube_video_url='https://youtu.be/abcdefghijk')
        self.assertEqual(performance.youtube_embed_url, 'https://www.youtube-nocookie.com/embed/abcdefghijk?rel=0')

        for unsafe_url in (
            'http://www.youtube.com/watch?v=abcdefghijk',
            'https://youtube.com/watch?v=bad',
            'https://youtube.com.evil.example/watch?v=abcdefghijk',
            'javascript:alert(1)',
        ):
            performance.youtube_video_url = unsafe_url
            with self.subTest(url=unsafe_url):
                self.assertEqual(performance.youtube_embed_url, '')
                with self.assertRaises(ValidationError):
                    performance.full_clean()

    def test_audio_upload_validation_rejects_wrong_format_and_accepts_mp3_header(self):
        validate_performance_audio(SimpleUploadedFile('example.mp3', b'ID3\x04\x00sample audio'))
        with self.assertRaises(ValidationError):
            validate_performance_audio(SimpleUploadedFile('example.mp3', b'not an mp3'))
        with self.assertRaises(ValidationError):
            validate_performance_audio(SimpleUploadedFile('example.exe', b'ID3payload'))
