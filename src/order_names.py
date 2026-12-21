"""User-selected labels, distinct from internal client/order identifiers."""
import unicodedata


def clean_name(value):
    if not isinstance(value,str):
        raise ValueError('Invalid order name')
    name=' '.join(unicodedata.normalize('NFKC',value).split())
    if not 2 <= len(name) <= 40 or not any(ch.isalnum() for ch in name):
        raise ValueError('Invalid order name')
    if any(not (ch.isalnum() or ch in ' _-\u200c') for ch in name):
        raise ValueError('Invalid order name')
    return name, name.replace('\u200c','').casefold()


def order_ref(order):
    return order.get('public_code') or order['id'][:8]


def order_label(order):
    return order.get('display_name') or 'خرید قبلی'
