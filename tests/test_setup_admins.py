import pytest
from scripts import setup_admins


def test_setup_only_changes_additional_admin_secret_via_stdin(monkeypatch,capsys):
    calls=[]
    monkeypatch.setattr(setup_admins,'run_pywrangler',lambda *args,**kwargs:calls.append((args,kwargs)))
    setup_admins.configure_admins('888,777,888')
    assert calls==[(('secret','put','ADMIN_IDS'),{'secret':'888,777'})]
    assert '888' not in capsys.readouterr().out


@pytest.mark.parametrize('raw',['','@fake_admin','0','1,,2','1,not-an-id'])
def test_invalid_admins_never_change_cloudflare(monkeypatch,raw):
    def forbidden(*args,**kwargs):
        raise AssertionError('Invalid input must not call Cloudflare')
    monkeypatch.setattr(setup_admins,'run_pywrangler',forbidden)
    with pytest.raises(ValueError):
        setup_admins.configure_admins(raw)
