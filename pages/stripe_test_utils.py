from unittest.mock import MagicMock


class StripeSession(dict):
    """Small dict/attribute-compatible stand-in for Stripe's Session object."""

    def __getattr__(self, name):
        try:
            return self[name]
        except KeyError as error:
            raise AttributeError(name) from error


def stripe_session(**changes):
    session = StripeSession({
        'id': 'cs_test_checkout_123',
        'url': 'https://checkout.stripe.test/cs_test_checkout_123',
        'status': 'open',
        'mode': 'payment',
        'payment_status': 'unpaid',
        'currency': 'usd',
        'amount_total': 4900,
        'metadata': {},
        'client_reference_id': None,
        'payment_intent': None,
    })
    session.update(changes)
    return session


def stripe_sdk(session=None):
    session = session or stripe_session()
    sdk = MagicMock()
    sdk.v1.checkout.sessions.create.return_value = session
    sdk.v1.checkout.sessions.retrieve.return_value = session
    return sdk
