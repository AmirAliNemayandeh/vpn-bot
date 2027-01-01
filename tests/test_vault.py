import pytest

from fakes import fake_vault
from inventory import parse_links


@pytest.mark.asyncio
async def test_aes_gcm_round_trip_and_binding_to_inventory_row():
    vault = fake_vault()
    link = "vless://private@example.invalid?security=tls"
    sealed = await vault.seal(link, "a" * 32, 25)
    row = {"id": "a" * 32, "plan_id": 25,
           "fingerprint": sealed.fingerprint,
           "nonce_b64": sealed.nonce_b64,
           "ciphertext_b64": sealed.ciphertext_b64}
    assert link not in repr(row)
    assert await vault.open(row) == link
    assert vault.fingerprint(link) == sealed.fingerprint
    assert vault.fingerprint(link + "x") != sealed.fingerprint
    with pytest.raises(RuntimeError, match="Inventory authentication failed"):
        await vault.open({**row, "plan_id": 50})
    with pytest.raises(RuntimeError, match="Inventory authentication failed"):
        await vault.open({**row, "ciphertext_b64": ("B" if row["ciphertext_b64"][0] == "A" else "A") + row["ciphertext_b64"][1:]})


def test_link_validation_rejects_empty_duplicate_or_invalid_input():
    assert parse_links("vless://one@example.invalid\nhttps://example.invalid/sub") == [
        "vless://one@example.invalid", "https://example.invalid/sub"]
    for value in ("", "  ", "vless://one@example.invalid\n\nhttps://example.invalid/sub",
                  "vless://one@example.invalid\nvless://one@example.invalid",
                  "javascript://bad", "https://user:pass@example.invalid/sub",
                  "https://example.invalid/?" + "&" * 700):
        with pytest.raises(ValueError):
            parse_links(value)
