"""Update only the additional-administrator Secret, without exposing credentials."""
import argparse
import getpass
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from access import normalize_admin_ids

if __package__:
    from .setup_live import run_pywrangler
else:
    from setup_live import run_pywrangler


def configure_admins(raw_ids):
    parts = raw_ids.split(',')
    if any(not item.strip().isascii() or not item.strip().isdecimal() for item in parts):
        raise ValueError('Use positive numeric Telegram IDs separated by commas')
    admin_ids = normalize_admin_ids(tuple(int(item.strip()) for item in parts))
    # stdin only; existing primary ADMIN_ID and other Secrets remain untouched.
    run_pywrangler('secret', 'put', 'ADMIN_IDS', secret=','.join(map(str, admin_ids)))
    print('Additional administrator setting updated. Run setup_menu.py to refresh Menu scopes.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    try:
        configure_admins(getpass.getpass('Additional numeric admin IDs (comma-separated): '))
    except (ValueError, RuntimeError) as error:
        print(str(error))
        return 1
    except Exception:
        print('Administrator setup failed safely.')
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
