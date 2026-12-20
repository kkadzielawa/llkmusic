import hashlib
import hmac
import json
import time
from decimal import Decimal
from unittest.mock import patch

from django.core import mail
from django.db import IntegrityError, transaction
from django.test import TestCase, override_settings
from django.urls import reverse

from .forms import CheckoutForm
from .models import Course, Order, OrderItem
from .stripe_test_utils import stripe_sdk, stripe_session


@override_settings(
    EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',
    DEFAULT_FROM_EMAIL='LLKMusic <sender@example.com>',
    CONTACT_FORM_RECIPIENTS=['owner@example.com'],
    PUBLIC_FORM_MIN_SECONDS=0,
    STRIPE_SECRET_KEY='sk_test_checkout_tests',
    STRIPE_WEBHOOK_SECRET='whsec_checkout_tests',
)
class StripeCheckoutTests(TestCase):
    def checkout_payload(self, **changes):
        return {
            'submission_token': CheckoutForm().initial['submission_token'],
            'website': '',
            'customer': {
                'name': 'Wes Montgomery',
                'email': 'wes@example.com',
                'notes': 'Evening lesson preferred.',
            },
            'items': [{'id': 'blues-foundations', 'quantity': 1}],
            **changes,
        }

    def post_checkout(self, payload=None):
        return self.client.post(
            reverse('cart_checkout'),
            json.dumps(payload if payload is not None else self.checkout_payload()),
            content_type='application/json',
        )

    def make_order(self, *, status=Order.STATUS_PENDING, session_id='cs_test_order'):
        order = Order.objects.create(
            customer_name='Wes Montgomery',
            customer_email='wes@example.com',
            notes='Evening lesson preferred.',
            subtotal=Decimal('49.00'),
            checkout_fingerprint='checkout-fingerprint',
            stripe_session_id=session_id,
            status=status,
        )
        OrderItem.objects.create(
            order=order,
            product_id='blues-foundations',
            product_name='Blues Guitar Foundations',
            unit_price=Decimal('49.00'),
            quantity=1,
            line_total=Decimal('49.00'),
        )
        return order

    def webhook(self, event, *, sdk=None):
        sdk = sdk or stripe_sdk()
        sdk.construct_event.return_value = event
        with patch('pages.views._stripe_sdk', return_value=sdk):
            response = self.client.post(
                reverse('stripe_webhook'), b'{"signed":"by Stripe"}',
                content_type='application/json', HTTP_STRIPE_SIGNATURE='test-signature',
            )
        return response, sdk

    def completed_event(self, order, **session_changes):
        session = stripe_session(
            id=order.stripe_session_id or 'cs_test_paid',
            status='complete',
            payment_status='paid',
            amount_total=int(order.subtotal * 100),
            metadata={'order_number': str(order.order_number)},
            client_reference_id=str(order.order_number),
            payment_intent='pi_test_payment',
        )
        session.update(session_changes)
        return {
            'id': 'evt_test_checkout_completed',
            'type': 'checkout.session.completed',
            'data': {'object': session},
        }

    @patch('pages.views._stripe_sdk')
    def test_cart_checkout_creates_pending_order_and_uses_server_prices(self, mock_stripe):
        mock_stripe.return_value = stripe_sdk()

        response = self.post_checkout()

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['checkout_url'], 'https://checkout.stripe.test/cs_test_checkout_123')
        self.assertTrue(response.json()['submission_token'])
        order = Order.objects.get()
        self.assertEqual(order.status, Order.STATUS_PENDING)
        self.assertEqual(order.subtotal, Decimal('49.00'))
        self.assertEqual(order.stripe_session_id, 'cs_test_checkout_123')
        self.assertEqual(order.items.get().product_name, 'Blues Guitar Foundations')
        create_args = mock_stripe.return_value.v1.checkout.sessions.create.call_args.kwargs
        create_params = create_args['params']
        self.assertEqual(create_params['customer_email'], 'wes@example.com')
        self.assertEqual(create_params['line_items'][0]['price_data']['unit_amount'], 4900)
        self.assertEqual(create_params['line_items'][0]['price_data']['currency'], 'usd')
        self.assertNotIn('payment_method_types', create_params)
        self.assertEqual(create_args['options']['idempotency_key'], str(order.order_number))
        self.assertIn('{CHECKOUT_SESSION_ID}', create_params['success_url'])
        self.assertEqual(create_params['cancel_url'], 'https://www.llkmusic.com/cart/?checkout=cancelled')
        self.assertEqual(len(mail.outbox), 0)

    @patch('pages.views._stripe_sdk')
    def test_retry_resumes_existing_session_without_creating_a_second_order(self, mock_stripe):
        sdk = stripe_sdk()
        mock_stripe.return_value = sdk
        payload = self.checkout_payload()

        first = self.post_checkout(payload)
        retry = self.post_checkout(payload)

        self.assertEqual(first.status_code, 200)
        self.assertEqual(retry.status_code, 200)
        self.assertEqual(first.json()['checkout_url'], retry.json()['checkout_url'])
        self.assertEqual(Order.objects.count(), 1)
        sdk.v1.checkout.sessions.create.assert_called_once()
        sdk.v1.checkout.sessions.retrieve.assert_called_once_with('cs_test_checkout_123')

    @patch('pages.views._stripe_sdk')
    def test_expired_session_is_replaced_with_a_new_pending_order(self, mock_stripe):
        sdk = stripe_sdk()
        sdk.v1.checkout.sessions.retrieve.return_value = stripe_session(
            id='cs_test_checkout_123', status='expired', payment_status='unpaid',
        )
        sdk.v1.checkout.sessions.create.side_effect = [
            stripe_session(),
            stripe_session(
                id='cs_test_checkout_456',
                url='https://checkout.stripe.test/cs_test_checkout_456',
            ),
        ]
        mock_stripe.return_value = sdk
        payload = self.checkout_payload()

        self.post_checkout(payload)
        response = self.post_checkout(payload)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['checkout_url'], 'https://checkout.stripe.test/cs_test_checkout_456')
        self.assertEqual(Order.objects.count(), 2)
        self.assertEqual(Order.objects.filter(status=Order.STATUS_CANCELLED).count(), 1)
        self.assertEqual(Order.objects.filter(status=Order.STATUS_PENDING).count(), 1)

    @patch('pages.views._stripe_sdk')
    def test_stripe_api_failure_keeps_order_pending_and_returns_safe_error(self, mock_stripe):
        sdk = stripe_sdk()
        sdk.v1.checkout.sessions.create.side_effect = RuntimeError('private Stripe error detail')
        mock_stripe.return_value = sdk

        response = self.post_checkout()

        self.assertEqual(response.status_code, 502)
        self.assertNotIn('private Stripe error detail', response.content.decode())
        self.assertEqual(Order.objects.get().status, Order.STATUS_PENDING)

    @override_settings(STRIPE_SECRET_KEY='', STRIPE_WEBHOOK_SECRET='')
    def test_checkout_fails_closed_when_stripe_is_unconfigured(self):
        response = self.post_checkout()

        self.assertEqual(response.status_code, 503)
        self.assertFalse(Order.objects.exists())
        cart = self.client.get(reverse('cart'))
        self.assertContains(cart, 'checkout-enabled="false"')
        self.assertContains(cart, 'Online checkout is being set up')

    @override_settings(STRIPE_SECRET_KEY='invalid', STRIPE_WEBHOOK_SECRET='whsec_checkout_tests')
    def test_malformed_stripe_keys_keep_checkout_disabled(self):
        response = self.client.post(reverse('cart_checkout'), '{}', content_type='application/json')

        self.assertEqual(response.status_code, 503)
        self.assertContains(self.client.get(reverse('cart')), 'checkout-enabled="false"')

    def test_return_page_confirms_only_a_paid_session_matching_its_order(self):
        order = self.make_order()
        session = self.completed_event(order)['data']['object']
        sdk = stripe_sdk(session)
        with patch('pages.views._stripe_sdk', return_value=sdk):
            response = self.client.get(reverse('cart_success'), {'session_id': session['id']})

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context['payment_confirmed'])
        self.assertContains(response, 'Thanks for your order.')
        self.assertEqual(order.status, Order.STATUS_PENDING)
        self.assertEqual(len(mail.outbox), 0)

    def test_return_page_does_not_confirm_an_unpaid_or_unknown_session(self):
        order = self.make_order()
        unpaid = self.completed_event(order)['data']['object']
        unpaid['payment_status'] = 'unpaid'
        unknown = stripe_session(
            id='cs_test_unknown',
            mode='payment',
            payment_status='paid',
            amount_total=4900,
            metadata={'order_number': 'not-an-order'},
        )
        sdk = stripe_sdk(unpaid)
        sdk.v1.checkout.sessions.retrieve.side_effect = [unpaid, unknown]
        with patch('pages.views._stripe_sdk', return_value=sdk):
            first = self.client.get(reverse('cart_success'), {'session_id': unpaid['id']})
            second = self.client.get(reverse('cart_success'), {'session_id': unknown['id']})

        self.assertFalse(first.context['payment_confirmed'])
        self.assertFalse(second.context['payment_confirmed'])
        self.assertEqual(order.status, Order.STATUS_PENDING)

    def test_bad_signature_is_rejected_without_changing_an_order(self):
        order = self.make_order()
        sdk = stripe_sdk()
        sdk.construct_event.side_effect = ValueError('signature mismatch')

        response, _ = self.webhook(self.completed_event(order), sdk=sdk)

        self.assertEqual(response.status_code, 400)
        order.refresh_from_db()
        self.assertEqual(order.status, Order.STATUS_PENDING)
        self.assertEqual(len(mail.outbox), 0)

    def test_real_stripe_client_verifies_and_normalizes_webhook_events(self):
        payload = json.dumps({
            'id': 'evt_sdk_contract_check',
            'object': 'event',
            'type': 'checkout.session.completed',
            'data': {'object': {
                'id': 'cs_test_sdk_contract_check',
                'object': 'checkout.session',
                'mode': 'payment',
                'payment_status': 'unpaid',
            }},
        }, separators=(',', ':')).encode()
        timestamp = int(time.time())
        signed_payload = str(timestamp).encode() + b'.' + payload
        signature = hmac.new(
            b'whsec_checkout_tests', signed_payload, hashlib.sha256,
        ).hexdigest()

        response = self.client.post(
            reverse('stripe_webhook'), payload, content_type='application/json',
            HTTP_STRIPE_SIGNATURE=f't={timestamp},v1={signature}',
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(Order.objects.count(), 0)

    def test_signed_paid_webhook_marks_paid_and_notifies_owner_only_once(self):
        order = self.make_order()
        event = self.completed_event(order)

        response, sdk = self.webhook(event)
        retry, _ = self.webhook(event, sdk=sdk)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(retry.status_code, 200)
        order.refresh_from_db()
        self.assertEqual(order.status, Order.STATUS_COMPLETED)
        self.assertEqual(order.stripe_payment_intent_id, 'pi_test_payment')
        self.assertIsNotNone(order.owner_notified_at)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ['owner@example.com'])
        self.assertEqual(mail.outbox[0].reply_to, ['wes@example.com'])
        self.assertIn('Total: $49.00', mail.outbox[0].body)

    def test_async_payment_success_completes_delayed_checkout(self):
        order = self.make_order()
        event = self.completed_event(order)
        event['type'] = 'checkout.session.async_payment_succeeded'

        response, _ = self.webhook(event)

        self.assertEqual(response.status_code, 200)
        order.refresh_from_db()
        self.assertEqual(order.status, Order.STATUS_COMPLETED)
        self.assertEqual(len(mail.outbox), 1)

    def test_mismatched_payment_amount_is_not_marked_paid_and_is_retried(self):
        order = self.make_order()
        event = self.completed_event(order, amount_total=1)

        response, _ = self.webhook(event)

        self.assertEqual(response.status_code, 500)
        order.refresh_from_db()
        self.assertEqual(order.status, Order.STATUS_PENDING)
        self.assertEqual(len(mail.outbox), 0)

    def test_webhook_retries_owner_email_failure_without_duplicate_payment(self):
        order = self.make_order()
        event = self.completed_event(order)
        sdk = stripe_sdk()
        sdk.construct_event.return_value = event
        with patch('pages.views.CheckoutView._send_order_notification', side_effect=[False, True]) as send:
            first, _ = self.webhook(event, sdk=sdk)
            second, _ = self.webhook(event, sdk=sdk)

        self.assertEqual(first.status_code, 500)
        self.assertEqual(second.status_code, 200)
        order.refresh_from_db()
        self.assertEqual(order.status, Order.STATUS_COMPLETED)
        self.assertIsNotNone(order.owner_notified_at)
        self.assertEqual(send.call_count, 2)

    def test_expired_session_cancels_only_its_pending_order(self):
        order = self.make_order()
        event = {
            'id': 'evt_test_checkout_expired',
            'type': 'checkout.session.expired',
            'data': {'object': stripe_session(
                id=order.stripe_session_id,
                metadata={'order_number': str(order.order_number)},
                client_reference_id=str(order.order_number),
            )},
        }

        response, _ = self.webhook(event)

        self.assertEqual(response.status_code, 200)
        order.refresh_from_db()
        self.assertEqual(order.status, Order.STATUS_CANCELLED)
        self.assertEqual(len(mail.outbox), 0)

    def test_async_payment_failure_cancels_pending_order(self):
        order = self.make_order()
        event = {
            'id': 'evt_test_async_payment_failed',
            'type': 'checkout.session.async_payment_failed',
            'data': {'object': stripe_session(
                id=order.stripe_session_id,
                metadata={'order_number': str(order.order_number)},
                client_reference_id=str(order.order_number),
                payment_status='unpaid',
            )},
        }

        response, _ = self.webhook(event)

        self.assertEqual(response.status_code, 200)
        order.refresh_from_db()
        self.assertEqual(order.status, Order.STATUS_CANCELLED)

    @patch('pages.views._stripe_sdk')
    def test_expired_webhook_releases_duplicate_guard_for_a_new_checkout(self, mock_stripe):
        sdk = stripe_sdk()
        sdk.v1.checkout.sessions.create.side_effect = [
            stripe_session(),
            stripe_session(
                id='cs_test_checkout_retry',
                url='https://checkout.stripe.test/cs_test_checkout_retry',
            ),
        ]
        sdk.v1.checkout.sessions.retrieve.return_value = stripe_session(status='expired')
        mock_stripe.return_value = sdk
        payload = self.checkout_payload()

        first = self.post_checkout(payload)
        order = Order.objects.get()
        event = {
            'id': 'evt_test_checkout_expired',
            'type': 'checkout.session.expired',
            'data': {'object': stripe_session(
                id=order.stripe_session_id,
                metadata={'order_number': str(order.order_number)},
                client_reference_id=str(order.order_number),
            )},
        }
        sdk.construct_event.return_value = event
        with patch('pages.views._stripe_sdk', return_value=sdk):
            expired = self.client.post(
                reverse('stripe_webhook'), b'{}', content_type='application/json',
                HTTP_STRIPE_SIGNATURE='test-signature',
            )
        retry_payload = payload | {'submission_token': first.json()['submission_token']}
        retry = self.post_checkout(retry_payload)

        self.assertEqual(expired.status_code, 200)
        self.assertEqual(retry.status_code, 200)
        self.assertEqual(retry.json()['checkout_url'], 'https://checkout.stripe.test/cs_test_checkout_retry')
        self.assertEqual(Order.objects.filter(status=Order.STATUS_CANCELLED).count(), 1)
        self.assertEqual(Order.objects.filter(status=Order.STATUS_PENDING).count(), 1)

    @override_settings(STRIPE_SECRET_KEY='', STRIPE_WEBHOOK_SECRET='')
    def test_unconfigured_webhook_returns_service_unavailable(self):
        response = self.client.post(reverse('stripe_webhook'), b'{}', content_type='application/json')

        self.assertEqual(response.status_code, 503)

    def test_order_constraint_allows_only_one_pending_checkout_per_fingerprint(self):
        self.make_order()

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Order.objects.create(
                    customer_name='Another request',
                    customer_email='another@example.com',
                    subtotal=Decimal('49.00'),
                    checkout_fingerprint='checkout-fingerprint',
                    status=Order.STATUS_PENDING,
                )

        Order.objects.create(
            customer_name='Retry after expiry',
            customer_email='wes@example.com',
            subtotal=Decimal('49.00'),
            checkout_fingerprint='checkout-fingerprint',
            status=Order.STATUS_CANCELLED,
        )
