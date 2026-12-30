"""User-selected labels, distinct from internal client/order identifiers."""
import re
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


def clean_panel_name(value):
    """A label the VPN panel can use as a username: English letters and digits."""
    if not isinstance(value,str):
        raise ValueError('Invalid order name')
    name=' '.join(unicodedata.normalize('NFKC',value).translate(
        str.maketrans('۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩','01234567890123456789')).split())
    if not re.fullmatch(r'(?=.*[A-Za-z0-9])[A-Za-z0-9 _-]{1,28}',name):
        raise ValueError('Invalid order name')
    return name, name.casefold()


def panel_usernames(order):
    """Usernames to try, best first: the buyer's own name, then with a short suffix."""
    unique=order['id'].lower()
    try:
        name,_=clean_panel_name(order.get('display_name'))
    except ValueError:
        return ['u'+unique[:24]]
    base=re.sub(r'[ _-]+','_',name).strip('_')
    names=[f'{base}_{unique[:4]}',f'{base}_{unique[:12]}']
    return ([base] if len(base)>=3 else [])+names


def order_ref(order):
    return order.get('public_code') or order['id'][:8]


def order_label(order):
    return order.get('display_name') or 'خرید قبلی'
