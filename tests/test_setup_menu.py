from types import SimpleNamespace
import pytest
from scripts import setup_menu


def test_setup_token_is_only_in_memory_and_stdin(tmp_path,monkeypatch,capsys):
    monkeypatch.setattr(setup_menu,'ROOT',tmp_path)
    fake_token='Z'*43
    monkeypatch.setattr(setup_menu.secrets,'token_urlsafe',lambda size: fake_token)
    monkeypatch.setattr(setup_menu.shutil,'which',lambda name:'fake-curl')
    recorded=[]
    def wrangler(*arguments):
        # The actual path is passed as a file argument; contents contain only its digest.
        from pathlib import Path
        sql_path=Path(arguments[-1])
        sql=sql_path.read_text(encoding='utf-8')
        assert fake_token not in sql and fake_token not in str(arguments)
        recorded.append(sql_path)
    monkeypatch.setattr(setup_menu,'run_pywrangler',wrangler)
    def curl(arguments,**kwargs):
        assert fake_token not in str(arguments)
        assert fake_token in kwargs['input'] and '--config' in arguments and '--ipv4' in arguments
        assert '--insecure' not in arguments and '-k' not in arguments
        assert not recorded[0].exists()
        return SimpleNamespace(returncode=0,stdout='{"commands_verified":true,"menu_buttons_verified":true,"buyer_command_count":6,"admin_command_count":14}\n200')
    monkeypatch.setattr(setup_menu.subprocess,'run',curl)
    setup_menu.setup('https://worker.example.invalid')
    output=capsys.readouterr().out
    assert fake_token not in output and 'registered and verified' in output
    assert not list((tmp_path/'.private').glob('*.sql'))


@pytest.mark.parametrize('url',['http://worker.example.invalid','https://user:password@worker.example.invalid',
                              'https://worker.example.invalid/private','https://worker.example.invalid/?key=fake'])
def test_setup_rejects_unsafe_url_before_creating_grant(url,monkeypatch):
    def forbidden(*args):
        pytest.fail('Unsafe URL should not create a grant')
    monkeypatch.setattr(setup_menu,'run_pywrangler',forbidden)
    with pytest.raises(ValueError):
        setup_menu.setup(url)
