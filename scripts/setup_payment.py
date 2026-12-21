"""Upload card and numeric admin settings as Cloudflare Secrets without echo."""

import getpass
import re
import sys

from setup_live import run_pywrangler


def read_hidden(label: str, validator, hint: str) -> str:
    for attempt in range(3):
        value = getpass.getpass(label).strip().strip("\"'")
        if validator(value):
            return value
        if attempt < 2:
            print(hint)
    raise RuntimeError(f"Invalid {label.rstrip(': ')}")


def main() -> int:
    print("Enter payment settings. Input is hidden and values are not printed.")
    card_number = read_hidden(
        "CARD_NUMBER: ",
        lambda value: re.fullmatch(r"[0-9]{16}", value) is not None,
        "Enter exactly 16 digits without spaces.",
    )
    card_holder = read_hidden(
        "CARD_HOLDER: ",
        lambda value: bool(value) and len(value) <= 100,
        "Enter the card holder name (up to 100 characters).",
    )
    admin_id = read_hidden(
        "ADMIN_ID (numeric): ",
        lambda value: re.fullmatch(r"[1-9][0-9]*", value) is not None,
        "Enter the numeric Telegram ID shown by /myid, not a username.",
    )
    for name, value in (
        ("CARD_NUMBER", card_number),
        ("CARD_HOLDER", card_holder),
        ("ADMIN_ID", admin_id),
    ):
        run_pywrangler("secret", "put", name, secret=value)
        print(f"Stored Cloudflare Secret: {name}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except RuntimeError as error:
        print(str(error), file=sys.stderr)
        sys.exit(1)
