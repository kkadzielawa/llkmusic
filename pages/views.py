import logging
import json
import uuid
from decimal import Decimal

from django.conf import settings
from django.contrib import messages
from django.core.mail import EmailMessage
from django.db import IntegrityError, OperationalError, transaction
from django.db.models import Q
from django.http import HttpResponse, HttpResponseBadRequest, JsonResponse
from django.urls import reverse
from django.templatetags.static import static
from django.utils import timezone
from django.utils.crypto import salted_hmac
from django.utils.html import strip_tags
from django.utils.text import Truncator
from django.views import View
from django.views.generic import DetailView, FormView, ListView, TemplateView
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from llkmusic.structured_data import serialize_json_ld
from blog.models import Post

from .abuse import (
    MAX_PUBLIC_SUBMISSION_BYTES, SubmissionRejected, claim_submission,
    limit_public_request, release_duplicate_submission, release_submission,
)
from .catalog import MAX_CART_QUANTITY
from .forms import CheckoutForm, ContactForm
from .models import AboutProfile, Course, Order, OrderItem, Performance


logger = logging.getLogger(__name__)


def stripe_is_configured():
    return (
        settings.STRIPE_SECRET_KEY.startswith(('sk_test_', 'sk_live_'))
        and settings.STRIPE_WEBHOOK_SECRET.startswith('whsec_')
    )


class SEOContextMixin:
    page_title = 'LLKMusic'
    page_description = (
        'LLKMusic by Konrad Kadzielawa shares blues and jazz guitar lessons, '
        'courses, blog posts, the associated YouTube channel llkmusicvideos, '
        'and Chicago music services.'
    )
    page_keywords = (
        'LLKMusic, Konrad Kadzielawa, llkmusicvideos, LLKMusicVideos, '
        'blues & jazz Chicago, Chicago blues guitar, Chicago jazz guitar, '
        'guitar lessons Chicago, guitar courses, music blog'
    )
    og_type = 'website'
    robots_content = 'index, follow'

    def get_json_ld(self):
        return None

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.setdefault('page_title', self.page_title)
        context.setdefault('page_description', self.page_description)
        context.setdefault('page_keywords', self.page_keywords)
        context.setdefault('og_type', self.og_type)
        context.setdefault('robots_content', self.robots_content)
        json_ld = self.get_json_ld()
        if json_ld:
            context['json_ld'] = serialize_json_ld(json_ld)
        return context


class HomePageView(SEOContextMixin, FormView):
    template_name = 'home.html'
    form_class = ContactForm
    page_title = 'LLKMusic | Music Education, Blues & Jazz'
    page_description = (
        'Learn music from first principles with Chicago musician and educator '
        'Konrad Kadzielawa. Explore blues and jazz, practical musicianship, '
        'improvisation, courses, performances, and music services.'
    )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        try:
            context['featured_courses'] = list(Course.objects.filter(is_available=True)[:3])
        except OperationalError:
            context['featured_courses'] = []
        try:
            context['featured_posts'] = list(
                Post.objects.filter(published=True).select_related('author')[:3]
            )
        except OperationalError:
            # Keep the public homepage available during a fresh or partial setup.
            context['featured_posts'] = []
        try:
            context['featured_performances'] = list(
                Performance.objects.filter(published=True, featured=True)[:3]
            )
        except OperationalError:
            context['featured_performances'] = []
        return context

    def get_json_ld(self):
        home_url = f'{settings.SITE_URL}{reverse("home")}'
        learn_url = f'{settings.SITE_URL}{reverse("learn")}'
        blog_url = f'{settings.SITE_URL}{reverse("blog:post_list")}'
        courses_url = f'{settings.SITE_URL}{reverse("courses")}'
        services_url = f'{settings.SITE_URL}{reverse("services")}'
        performances_url = f'{settings.SITE_URL}{reverse("performances")}'
        about_url = f'{settings.SITE_URL}{reverse("about")}'
        person_id = f'{home_url}#konrad-kadzielawa'
        organization_id = f'{home_url}#organization'
        return {
            '@context': 'https://schema.org',
            '@graph': [
                {
                    '@type': 'Person',
                    '@id': person_id,
                    'name': 'Konrad Kadzielawa',
                    'alternateName': ['kkadzielawa', 'LLKMusic', 'llkmusicvideos'],
                    'url': home_url,
                    'image': f'{settings.SITE_URL}{static("img/logo.jpg")}',
                    'jobTitle': 'Blues and jazz musician, guitarist, and music educator',
                    'homeLocation': {
                        '@type': 'Place',
                        'name': 'Chicago, Illinois',
                    },
                    'knowsAbout': [
                        'Blues guitar',
                        'Jazz guitar',
                        'Chicago blues',
                        'Improvisation',
                        'Ear training',
                        'Guitar lessons',
                    ],
                    'sameAs': [
                        'https://www.linkedin.com/in/konradkadzielawa/',
                        'https://www.youtube.com/@llkmusicvideos',
                        'https://twitter.com/kkadzielawa',
                        'https://www.instagram.com/konradkadzielawa/',
                    ],
                },
                {
                    '@type': 'Organization',
                    '@id': organization_id,
                    'name': 'LLKMusic',
                    'alternateName': ['LLK Music', 'llkmusic', 'LLKMusicVideos', 'llkmusicvideos'],
                    'description': self.page_description,
                    'url': home_url,
                    'logo': f'{settings.SITE_URL}{static("img/logo.jpg")}',
                    'founder': {'@id': person_id},
                    'areaServed': {
                        '@type': 'City',
                        'name': 'Chicago',
                    },
                    'sameAs': [
                        'https://www.youtube.com/@llkmusicvideos',
                        'https://www.instagram.com/konradkadzielawa/',
                        'https://www.linkedin.com/in/konradkadzielawa/',
                    ],
                },
                {
                    '@type': 'WebSite',
                    '@id': f'{home_url}#website',
                    'name': 'LLKMusic',
                    'alternateName': ['llkmusic', 'LLKMusicVideos', 'llkmusicvideos'],
                    'url': home_url,
                    'publisher': {'@id': organization_id},
                    'inLanguage': 'en-US',
                    'about': {'@id': person_id},
                },
                *[
                    {
                        '@type': 'SiteNavigationElement',
                        'name': name,
                        'url': url,
                    }
                    for name, url in [
                        ('Learn', learn_url),
                        ('All Lessons', blog_url),
                        ('Courses', courses_url),
                        ('Tools', f'{home_url}#tools'),
                        ('Repertoire', f'{home_url}#repertoire'),
                        ('Performances', performances_url),
                        ('Services', services_url),
                        ('About', about_url),
                        ('Contact', f'{home_url}#contact'),
                    ]
                ],
            ],
        }

    def get_success_url(self):
        return f'{reverse("home")}#contact'

    def get_initial(self):
        initial = super().get_initial()
        requested_service = self.request.GET.get('service')
        allowed_services = {value for value, _ in ContactForm.SERVICE_CHOICES}
        if requested_service in allowed_services:
            initial['services'] = requested_service
        return initial

    def post(self, request, *args, **kwargs):
        try:
            limit_public_request(request)
        except SubmissionRejected as error:
            return self.submission_rejected(self.get_form(), error)
        return super().post(request, *args, **kwargs)

    def submission_rejected(self, form, error):
        form.add_error(None, str(error))
        response = self.render_to_response(self.get_context_data(form=form), status=error.status)
        if error.retry_after:
            response['Retry-After'] = error.retry_after
        return response

    def form_valid(self, form):
        cleaned_data = form.cleaned_data
        try:
            claims = claim_submission(
                'contact', cleaned_data['submission_token'],
                {key: cleaned_data[key] for key in ('name', 'services', 'message')}
                | {'email': cleaned_data['email'].casefold()},
                cleaned_data['email'],
            )
        except SubmissionRejected as error:
            return self.submission_rejected(form, error)
        service_label = dict(ContactForm.SERVICE_CHOICES)[cleaned_data['services']]
        email = EmailMessage(
            subject=f'LLKMusic contact form: {service_label}',
            body=(
                f'Name: {cleaned_data["name"]}\n'
                f'Email: {cleaned_data["email"]}\n'
                f'Interested in: {service_label}\n\n'
                f'Message:\n{cleaned_data["message"]}'
            ),
            from_email=settings.DEFAULT_FROM_EMAIL,
            to=settings.CONTACT_FORM_RECIPIENTS,
            reply_to=[cleaned_data['email']],
        )

        try:
            email.send(fail_silently=False)
        except Exception:
            release_submission(claims)
            logger.exception('Contact form email delivery failed')
            messages.error(
                self.request,
                'Sorry, your message could not be sent. Please try again later.',
            )
            return self.render_to_response(self.get_context_data(form=form))

        messages.success(self.request, 'Thanks for reaching out. Your message has been sent.')
        return super().form_valid(form)

    def form_invalid(self, form):
        if form.errors.get('submission_token'):
            form.refresh_submission_token()
        messages.error(self.request, 'Please fix the highlighted fields and try again.')
        return super().form_invalid(form)


class AboutPageView(SEOContextMixin, TemplateView):
    template_name = 'about.html'
    page_title = 'About Konrad Kadzielawa | LLKMusic'
    page_description = (
        'Meet Konrad Kadzielawa, a Chicago-based blues and jazz musician, and learn '
        'about the first-principles approach behind LLKMusic.'
    )
    og_type = 'profile'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        profile = AboutProfile.objects.first()
        context['profile'] = profile or AboutProfile()
        if profile and profile.portrait:
            context['og_image'] = f'{settings.SITE_URL}{profile.portrait.url}'
        else:
            context['og_image'] = f'{settings.SITE_URL}{static("img/personal_photo.png")}'
        return context

    def get_json_ld(self):
        profile = AboutProfile.objects.first() or AboutProfile()
        about_url = f'{settings.SITE_URL}{reverse("about")}'
        image_url = (
            f'{settings.SITE_URL}{profile.portrait.url}' if profile.portrait
            else f'{settings.SITE_URL}{static("img/personal_photo.png")}'
        )
        return {
            '@context': 'https://schema.org',
            '@type': 'Person',
            'name': profile.name,
            'description': ' '.join(filter(None, [profile.biography, profile.musical_background])),
            'url': about_url,
            'image': image_url,
            'sameAs': [url for _, url in profile.profile_links],
            'knowsAbout': profile.genre_list + profile.instrument_list,
        }


class PerformancesPageView(SEOContextMixin, ListView):
    template_name = 'performances/index.html'
    context_object_name = 'performances'
    page_title = 'Performances | LLKMusic'
    page_description = (
        'Watch and listen to published blues, jazz, acoustic, improvisation, and band '
        'performances from LLKMusic.'
    )
    paginate_by = 12

    def get_queryset(self):
        queryset = Performance.objects.filter(published=True)
        genre = self.request.GET.get('genre', '').strip()
        kind = self.request.GET.get('type', '').strip()
        if genre and Performance.objects.filter(published=True, genre__iexact=genre).exists():
            queryset = queryset.filter(genre__iexact=genre)
            self.selected_genre = genre
        else:
            self.selected_genre = ''
        valid_types = {choice[0] for choice in Performance.PERFORMANCE_TYPE_CHOICES}
        self.selected_type = kind if kind in valid_types else ''
        if self.selected_type:
            queryset = queryset.filter(performance_type=self.selected_type)
        return queryset.prefetch_related('educational_articles')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['genres'] = list(
            Performance.objects.filter(published=True).exclude(genre='')
            .order_by('genre').values_list('genre', flat=True).distinct()
        )
        context['performance_types'] = Performance.PERFORMANCE_TYPE_CHOICES
        context['selected_genre'] = getattr(self, 'selected_genre', '')
        context['selected_type'] = getattr(self, 'selected_type', '')
        return context

    def get_json_ld(self):
        performances_url = f'{settings.SITE_URL}{reverse("performances")}'
        performances = Performance.objects.filter(published=True)
        genre = getattr(self, 'selected_genre', '')
        kind = getattr(self, 'selected_type', '')
        if genre:
            performances = performances.filter(genre__iexact=genre)
        if kind:
            performances = performances.filter(performance_type=kind)
        return {
            '@context': 'https://schema.org',
            '@type': 'CollectionPage',
            'name': self.page_title,
            'description': self.page_description,
            'url': performances_url,
            'mainEntity': {
                '@type': 'ItemList',
                'itemListElement': [
                    {
                        '@type': 'ListItem',
                        'position': position,
                        'url': f'{settings.SITE_URL}{performance.get_absolute_url()}',
                        'name': performance.title,
                    }
                    for position, performance in enumerate(performances[:50], start=1)
                ],
            },
        }


class PerformanceDetailView(SEOContextMixin, DetailView):
    template_name = 'performances/detail.html'
    context_object_name = 'performance'
    slug_field = 'slug'

    def get_queryset(self):
        return Performance.objects.filter(published=True).prefetch_related('educational_articles')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        performance = self.object
        context['page_title'] = f'{performance.title} | LLKMusic Performances'
        context['page_description'] = Truncator(
            strip_tags(performance.description or f'{performance.title} performance from LLKMusic.')
        ).chars(200)
        context['og_type'] = 'video.other' if performance.youtube_embed_url else 'article'
        if performance.thumbnail:
            context['og_image'] = f'{settings.SITE_URL}{performance.thumbnail.url}'
        elif performance.youtube_embed_url:
            video_id = performance.youtube_embed_url.split('/embed/', 1)[-1].split('?', 1)[0]
            context['og_image'] = f'https://i.ytimg.com/vi/{video_id}/hqdefault.jpg'
        else:
            context['og_image'] = f'{settings.SITE_URL}{static("img/logo.jpg")}'
        context['related_articles'] = performance.educational_articles.filter(published=True)
        return context

    def get_json_ld(self):
        performance = self.object
        data = {
            '@context': 'https://schema.org',
            '@type': 'VideoObject' if performance.youtube_embed_url else 'CreativeWork',
            'name': performance.title,
            'description': strip_tags(performance.description or performance.title),
            'url': f'{settings.SITE_URL}{performance.get_absolute_url()}',
            'inLanguage': 'en-US',
        }
        if performance.youtube_embed_url:
            data['embedUrl'] = performance.youtube_embed_url
            data['contentUrl'] = performance.youtube_video_url
        if performance.recorded_on:
            data['dateCreated'] = performance.recorded_on.isoformat()
        if performance.thumbnail:
            data['thumbnailUrl'] = f'{settings.SITE_URL}{performance.thumbnail.url}'
        if performance.genre:
            data['genre'] = performance.genre
        if performance.audio_file:
            data['associatedMedia'] = {
                '@type': 'AudioObject',
                'contentUrl': f'{settings.SITE_URL}{performance.audio_file.url}',
                'name': f'{performance.title} audio',
            }
        return data


class CoursesPageView(SEOContextMixin, TemplateView):
    template_name = 'courses.html'
    page_title = 'Blues and Jazz Guitar Courses | LLKMusic Chicago'
    page_description = (
        'Explore LLKMusic courses from Konrad Kadzielawa for blues guitar '
        'foundations, jazz chords, private lessons, improvisation, and practice.'
    )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['products'] = Course.objects.filter(is_available=True)
        return context

    def get_json_ld(self):
        courses_url = f'{settings.SITE_URL}{reverse("courses")}'
        products = Course.objects.filter(is_available=True)
        return {
            '@context': 'https://schema.org',
            '@type': 'OfferCatalog',
            'name': 'LLKMusic blues and jazz guitar courses',
            'url': courses_url,
            'description': self.page_description,
            'provider': {
                '@type': 'Person',
                'name': 'Konrad Kadzielawa',
                'url': settings.SITE_URL,
            },
            'itemListElement': [
                {
                    '@type': 'Offer',
                    'name': product.name,
                    'description': product.description,
                    'price': str(product.price),
                    'priceCurrency': 'USD',
                    'availability': 'https://schema.org/InStock',
                    'url': courses_url,
                }
                for product in products
            ],
        }


class CartPageView(SEOContextMixin, TemplateView):
    template_name = 'cart.html'
    page_title = 'Shopping Cart | LLKMusic'
    page_description = 'Review selected LLKMusic courses, song packs, and private lesson options.'
    robots_content = 'noindex, nofollow'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['checkout_form'] = CheckoutForm()
        context['stripe_checkout_enabled'] = bool(
            stripe_is_configured()
        )
        return context


class CartSuccessPageView(SEOContextMixin, TemplateView):
    template_name = 'checkout_success.html'
    page_title = 'Payment Status | LLKMusic'
    page_description = 'Check the status of your LLKMusic course checkout.'
    robots_content = 'noindex, nofollow'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['payment_confirmed'] = False
        session_id = self.request.GET.get('session_id', '')
        if not settings.STRIPE_SECRET_KEY.startswith(('sk_test_', 'sk_live_')) or not session_id.startswith('cs_') or len(session_id) > 255:
            return context

        try:
            stripe = _stripe_sdk()
            session = _stripe_object_to_dict(
                stripe.v1.checkout.sessions.retrieve(session_id),
            )
            order = _order_for_stripe_session(session)
            context['payment_confirmed'] = bool(
                order
                and _is_paid_checkout(session, order)
            )
        except Exception:
            logger.exception('Could not confirm Stripe Checkout return')
        return context


class CheckoutView(View):
    http_method_names = ['post']

    def post(self, request, *args, **kwargs):
        if not stripe_is_configured():
            return JsonResponse(
                {'error': 'Online checkout is not ready yet. Please contact me to place an order.'},
                status=503,
            )
        try:
            limit_public_request(request)
        except SubmissionRejected as error:
            return self.submission_rejected(error)
        if len(request.body) > MAX_PUBLIC_SUBMISSION_BYTES:
            return JsonResponse({'error': 'Checkout data is too large.'}, status=413)
        try:
            payload = json.loads(request.body.decode('utf-8'))
        except (ValueError, RecursionError):
            return JsonResponse({'error': 'Invalid checkout data.'}, status=400)
        if not isinstance(payload, dict):
            return JsonResponse({'error': 'Invalid checkout data.'}, status=400)

        customer = payload.get('customer')
        if not isinstance(customer, dict):
            return JsonResponse({'error': 'Invalid customer data.'}, status=400)
        if any(not isinstance(customer.get(field, ''), str) for field in ('name', 'email', 'notes')):
            return JsonResponse({'error': 'Invalid customer data.'}, status=400)
        form = CheckoutForm(customer | {
            'website': payload.get('website', ''),
            'submission_token': payload.get('submission_token', ''),
        })
        if not form.is_valid():
            errors = form.errors
            error = (
                errors.get('submission_token', [''])[0]
                or 'Please enter your name and a valid email, and keep notes under 2,000 characters.'
            )
            return JsonResponse({'error': error, 'submission_token': form.new_submission_token()}, status=400)

        try:
            order_items = self._build_order_items(payload.get('items') or [])
        except ValueError as error:
            return JsonResponse({'error': str(error)}, status=400)

        subtotal = sum(item['line_total'] for item in order_items)
        if subtotal > Decimal('999999.99'):
            return JsonResponse({'error': 'Order total is too large. Please contact me to arrange it.'}, status=400)

        normalized_order = {
            'name': form.cleaned_data['name'],
            'email': form.cleaned_data['email'].casefold(),
            'notes': form.cleaned_data['notes'],
            'items': sorted((item['product'].slug, item['quantity']) for item in order_items),
        }
        checkout_fingerprint = salted_hmac(
            'pages.stripe-checkout',
            json.dumps(normalized_order, sort_keys=True),
            algorithm='sha256',
        ).hexdigest()

        order = Order.objects.filter(
            checkout_fingerprint=checkout_fingerprint,
            status=Order.STATUS_PENDING,
        ).order_by('-created_at').first()
        try:
            claim_submission(
                'checkout', form.cleaned_data['submission_token'],
                normalized_order,
                form.cleaned_data['email'],
            )
        except SubmissionRejected as error:
            if error.status != 409:
                return self.submission_rejected(error)
            # Reuse an open session after a retry, browser back action, or an
            # ambiguous network response. Stripe's idempotency key below makes
            # another create call safe when Stripe has not returned a session ID.
            if not order:
                return self.submission_rejected(error)

        if order is None:
            order = self._create_order(
                form.cleaned_data, subtotal, order_items, checkout_fingerprint,
            )

        stripe = _stripe_sdk()
        if order.stripe_session_id:
            try:
                session = _stripe_object_to_dict(
                    stripe.v1.checkout.sessions.retrieve(order.stripe_session_id),
                )
            except Exception:
                logger.exception('Could not retrieve existing Stripe Checkout session')
                return JsonResponse(
                    {'error': 'Could not resume secure checkout. Please try again shortly.'},
                    status=502,
                )
            if session.get('status') == 'open' and session.get('url'):
                return JsonResponse({
                    'checkout_url': session['url'],
                    'submission_token': form.new_submission_token(),
                })
            if _is_paid_checkout(session, order):
                if not _complete_paid_order(session):
                    return JsonResponse(
                        {'error': 'Payment was received. Order confirmation is retrying; please do not pay again.'},
                        status=502,
                    )
                return JsonResponse({
                    'already_paid': True,
                    'message': 'This order has already been paid.',
                    'submission_token': form.new_submission_token(),
                })
            if session.get('status') == 'expired':
                Order.objects.filter(pk=order.pk, status=Order.STATUS_PENDING).update(
                    status=Order.STATUS_CANCELLED,
                )
                order = self._create_order(
                    form.cleaned_data, subtotal, order_items, checkout_fingerprint,
                )
            else:
                return JsonResponse(
                    {'error': 'This checkout is already processing. Please wait a moment before retrying.'},
                    status=409,
                )

        try:
            session = _stripe_object_to_dict(
                stripe.v1.checkout.sessions.create(
                    params={
                        'mode': 'payment',
                        'customer_email': form.cleaned_data['email'],
                        'client_reference_id': str(order.order_number),
                        'metadata': {'order_number': str(order.order_number)},
                        'line_items': [
                            {
                                'price_data': {
                                    'currency': 'usd',
                                    'product_data': {'name': item.product_name},
                                    'unit_amount': int(item.unit_price * 100),
                                },
                                'quantity': item.quantity,
                            }
                            for item in order.items.all()
                        ],
                        'success_url': (
                            f'{settings.SITE_URL}{reverse("cart_success")}'
                            '?session_id={CHECKOUT_SESSION_ID}'
                        ),
                        'cancel_url': f'{settings.SITE_URL}{reverse("cart")}?checkout=cancelled',
                    },
                    options={'idempotency_key': str(order.order_number)},
                )
            )
            if not session.get('id') or not session.get('url'):
                raise ValueError('Stripe did not return a Checkout URL.')
            order.stripe_session_id = session['id']
            order.save(update_fields=['stripe_session_id'])
        except Exception:
            logger.exception('Stripe Checkout session creation failed')
            return JsonResponse(
                {'error': 'Could not start secure checkout. Please try again shortly.'},
                status=502,
            )

        return JsonResponse({
            'checkout_url': session['url'],
            'submission_token': form.new_submission_token(),
        })

    def _create_order(self, customer, subtotal, order_items, checkout_fingerprint):
        try:
            with transaction.atomic():
                order = Order.objects.create(
                    customer_name=customer['name'],
                    customer_email=customer['email'],
                    notes=customer['notes'],
                    subtotal=subtotal,
                    checkout_fingerprint=checkout_fingerprint,
                )
                OrderItem.objects.bulk_create([
                    OrderItem(
                        order=order,
                        product_id=item['product'].slug,
                        product_name=item['product'].name,
                        unit_price=item['product'].price,
                        quantity=item['quantity'],
                        line_total=item['line_total'],
                    )
                    for item in order_items
                ])
        except IntegrityError:
            # Concurrent requests for the same cart share one pending order.
            order = Order.objects.filter(
                checkout_fingerprint=checkout_fingerprint,
                status=Order.STATUS_PENDING,
            ).first()
            if order is None:
                raise
        return order

    def submission_rejected(self, error):
        response = JsonResponse({'error': str(error)}, status=error.status)
        if error.retry_after:
            response['Retry-After'] = error.retry_after
        return response

    def _build_order_items(self, raw_items):
        if not isinstance(raw_items, list) or not raw_items:
            raise ValueError('Your cart is empty.')
        if len(raw_items) > 100:
            raise ValueError('Too many cart items. Please shorten your order.')

        quantities_by_product_id = {}
        for raw_item in raw_items:
            product_id = raw_item.get('id') if isinstance(raw_item, dict) else None
            if not isinstance(product_id, str) or not product_id or len(product_id) > 80:
                raise ValueError('One of the cart items is no longer available.')

            quantity = raw_item.get('quantity', 0)
            if type(quantity) is not int:
                raise ValueError('Cart quantities must be valid numbers.')

            if quantity < 1:
                raise ValueError(f'Cart quantities must be between 1 and {MAX_CART_QUANTITY}.')

            quantities_by_product_id[product_id] = quantities_by_product_id.get(product_id, 0) + quantity
            if quantities_by_product_id[product_id] > MAX_CART_QUANTITY:
                raise ValueError(f'Cart quantities must be between 1 and {MAX_CART_QUANTITY}.')

        products_by_slug = Course.objects.filter(
            slug__in=quantities_by_product_id.keys(),
            is_available=True,
        ).in_bulk(field_name='slug')

        order_items = []
        for product_id, quantity in quantities_by_product_id.items():
            product = products_by_slug.get(product_id)
            if not product:
                raise ValueError('One of the cart items is no longer available.')

            order_items.append({
                'product': product,
                'quantity': quantity,
                'line_total': product.price * quantity,
            })

        return order_items

    def _send_order_notification(self, order):
        lines = [
            f'Order: {order.order_number}',
            f'Name: {order.customer_name}',
            f'Email: {order.customer_email}',
            f'Total: ${order.subtotal:.2f}',
            '',
            'Items:',
        ]
        for item in order.items.all():
            lines.append(
                f'- {item.product_name} x {item.quantity} '
                f'@ ${item.unit_price:.2f} = ${item.line_total:.2f}'
            )
        if order.notes:
            lines.extend(['', 'Notes:', order.notes])

        email = EmailMessage(
            subject=f'LLKMusic order: {order.customer_name}',
            body='\n'.join(lines),
            from_email=settings.DEFAULT_FROM_EMAIL,
            to=settings.CONTACT_FORM_RECIPIENTS,
            reply_to=[order.customer_email],
        )
        try:
            email.send(fail_silently=False)
        except Exception:
            logger.exception('Order notification email delivery failed')
            return False
        return True


def _stripe_sdk():
    from stripe import StripeClient

    return StripeClient(settings.STRIPE_SECRET_KEY, max_network_retries=2)


def _stripe_object_to_dict(value):
    """Normalize Stripe SDK resources into dicts used by the checkout logic."""
    if isinstance(value, dict):
        return value
    to_dict = getattr(value, 'to_dict', None)
    if not callable(to_dict):
        raise TypeError('Stripe returned an unexpected object.')
    result = to_dict()
    if not isinstance(result, dict):
        raise TypeError('Stripe returned an unexpected object.')
    return result


def _order_for_stripe_session(session):
    metadata = session.get('metadata') or {}
    order_number = metadata.get('order_number') or session.get('client_reference_id')
    try:
        parsed_order_number = uuid.UUID(str(order_number))
    except (ValueError, TypeError, AttributeError):
        return None
    return Order.objects.filter(order_number=parsed_order_number).first()


def _is_paid_checkout(session, order):
    try:
        amount_total = int(session.get('amount_total'))
    except (TypeError, ValueError):
        return False
    session_id = session.get('id')
    return (
        isinstance(session_id, str)
        and session_id.startswith('cs_')
        and order.stripe_session_id in (None, session_id)
        and session.get('mode') == 'payment'
        and session.get('payment_status') == 'paid'
        and session.get('currency') == 'usd'
        and amount_total == int(order.subtotal * 100)
        and _order_for_stripe_session(session) == order
    )


def _complete_paid_order(session):
    order = _order_for_stripe_session(session)
    if not order or not _is_paid_checkout(session, order):
        logger.error('Received a paid Stripe Checkout session that did not match an order')
        return False

    payment_intent = session.get('payment_intent')
    if isinstance(payment_intent, dict):
        payment_intent = payment_intent.get('id', '')

    with transaction.atomic():
        order = Order.objects.select_for_update().get(pk=order.pk)
        if order.status != Order.STATUS_COMPLETED:
            order.status = Order.STATUS_COMPLETED
            order.stripe_session_id = session.get('id') or order.stripe_session_id
            order.stripe_payment_intent_id = str(payment_intent or '')
            order.save(update_fields=[
                'status', 'stripe_session_id', 'stripe_payment_intent_id',
            ])
        if order.owner_notified_at is None:
            if not CheckoutView()._send_order_notification(order):
                return False
            order.owner_notified_at = timezone.now()
            order.save(update_fields=['owner_notified_at'])
    return True


@csrf_exempt
@require_POST
def stripe_webhook(request):
    if not stripe_is_configured():
        return HttpResponse('Stripe webhooks are not configured.', status=503)
    if len(request.body) > 1024 * 1024:
        return HttpResponse('Webhook payload is too large.', status=413)

    stripe = _stripe_sdk()
    try:
        event = _stripe_object_to_dict(stripe.construct_event(
            request.body,
            request.META.get('HTTP_STRIPE_SIGNATURE', ''),
            settings.STRIPE_WEBHOOK_SECRET,
        ))
    except Exception:
        return HttpResponseBadRequest('Invalid Stripe webhook signature or payload.')

    event_type = event.get('type')
    session = event.get('data', {}).get('object', {})
    if event_type in (
        'checkout.session.completed',
        'checkout.session.async_payment_succeeded',
    ):
        if session.get('payment_status') == 'paid' and not _complete_paid_order(session):
            return HttpResponse('Order confirmation will be retried.', status=500)
    elif event_type in (
        'checkout.session.expired',
        'checkout.session.async_payment_failed',
    ):
        order = _order_for_stripe_session(session)
        session_id = session.get('id')
        if order and isinstance(session_id, str) and session_id.startswith('cs_'):
            pending_order = Order.objects.filter(
                pk=order.pk,
                status=Order.STATUS_PENDING,
            ).filter(Q(stripe_session_id__isnull=True) | Q(stripe_session_id=session_id))
            cancelled = pending_order.update(
                status=Order.STATUS_CANCELLED,
                stripe_session_id=session_id,
            )
            if cancelled:
                release_duplicate_submission('checkout', {
                    'name': order.customer_name,
                    'email': order.customer_email.casefold(),
                    'notes': order.notes,
                    'items': sorted(
                        (item.product_id, item.quantity)
                        for item in order.items.all()
                    ),
                })
    return HttpResponse(status=200)


class ServicesPageView(SEOContextMixin, TemplateView):
    template_name = 'services.html'
    page_title = 'Chicago Blues and Jazz Music Services | LLKMusic'
    page_description = (
        'Book LLKMusic and Konrad Kadzielawa in Chicago for blues and jazz-forward '
        'performances, recording sessions, production, private lessons, and coaching.'
    )

    def get_json_ld(self):
        services_url = f'{settings.SITE_URL}{reverse("services")}'
        return {
            '@context': 'https://schema.org',
            '@type': 'ProfessionalService',
            'name': 'LLKMusic',
            'alternateName': ['LLK Music', 'llkmusic', 'LLKMusicVideos', 'llkmusicvideos'],
            'url': services_url,
            'description': self.page_description,
            'areaServed': {
                '@type': 'City',
                'name': 'Chicago',
            },
            'founder': {
                '@type': 'Person',
                'name': 'Konrad Kadzielawa',
            },
            'sameAs': [
                'https://www.youtube.com/@llkmusicvideos',
                'https://www.instagram.com/konradkadzielawa/',
                'https://www.linkedin.com/in/konradkadzielawa/',
            ],
            'hasOfferCatalog': {
                '@type': 'OfferCatalog',
                'name': 'LLKMusic services',
                'itemListElement': [
                    {'@type': 'Offer', 'itemOffered': {'@type': 'Service', 'name': service_name}}
                    for service_name in [
                        'Cover band performances',
                        'Recording sessions',
                        'Music production',
                        'Mixing and mastering',
                        'Private lessons and coaching',
                        'Event and music booking',
                    ]
                ],
            },
        }
