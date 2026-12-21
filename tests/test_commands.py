import hashlib
import json
from types import SimpleNamespace
import pytest
from commands import BUYER_COMMANDS, ADMIN_COMMANDS, register_commands
from fakes import FakeD1
from menu_setup import configure_from_grant


class CommandAPI:
    def __init__(self):
        self.calls=[]
        self.command_lists={}
        self.buttons={}

    async def call(self,method,payload):
        self.calls.append((method,payload))
        if method in ('getMyCommands','setMyCommands'):
            key=(json.dumps(payload['scope'],sort_keys=True),payload['language_code'])
            if method=='setMyCommands':
                self.command_lists[key]=payload['commands']
                return {'ok':True,'result':True}
            return {'ok':True,'result':self.command_lists.get(key,[])}
        key=payload.get('chat_id','default')
        if method=='setChatMenuButton':
            self.buttons[key]=payload['menu_button']
            return {'ok':True,'result':True}
        assert method=='getChatMenuButton'
        return {'ok':True,'result':self.buttons.get(key,{'type':'default'})}


@pytest.mark.asyncio
async def test_language_scopes_registration_verification_and_idempotence():
    api=CommandAPI()
    # Clean up older global administrative commands, without ever offering them to buyers.
    old_commands=[{'command':'admin','description':'old admin'}, {'command':'buy','description':'old buy'}]
    for scope in ({'type':'default'}, {'type':'all_private_chats'}, {'type':'chat','chat_id':999}):
        for language in ('','fa'):
            api.command_lists[(json.dumps(scope,sort_keys=True),language)]=old_commands
    report=await register_commands(api,(999,888))
    assert report=={'commands_verified':True,'menu_buttons_verified':True,'buyer_command_count':1,'admin_command_count':1,'admin_chat_count':2}
    for language in ('','fa'):
        assert api.command_lists[(json.dumps({'type':'all_private_chats'},sort_keys=True),language)]==BUYER_COMMANDS
        assert api.command_lists[(json.dumps({'type':'chat','chat_id':999},sort_keys=True),language)]==ADMIN_COMMANDS
        assert api.command_lists[(json.dumps({'type':'chat','chat_id':888},sort_keys=True),language)]==BUYER_COMMANDS
        assert api.command_lists[(json.dumps({'type':'default'},sort_keys=True),language)]==[]
    assert set(cmd['command'] for cmd in BUYER_COMMANDS)=={'start'}
    assert api.buttons=={'default':{'type':'commands'},999:{'type':'commands'},888:{'type':'commands'}}
    before=len(api.calls)
    await register_commands(api,(999,888))
    assert all(not method.startswith('set') for method,_ in api.calls[before:])
    assert not any(method in ('sendMessage','sendPhoto','setWebhook') for method,_ in api.calls)


@pytest.mark.asyncio
async def test_single_use_grant_expires_and_unauthorized_setup_has_no_api_calls():
    db,api=FakeD1(),CommandAPI()
    env=SimpleNamespace(DB=db,ADMIN_ID='999')
    token='A'*43
    digest=hashlib.sha256(token.encode()).hexdigest()
    request=SimpleNamespace(headers={'X-Menu-Setup-Token':token})
    assert (await configure_from_grant(request,env,api))[0]==403
    await db.prepare("INSERT INTO menu_setup_jobs(id,token_digest,expires_at) VALUES('fake',?,unixepoch()-1)").bind(digest).run()
    assert (await configure_from_grant(request,env,api))[0]==403 and not api.calls
    await db.prepare("UPDATE menu_setup_jobs SET expires_at=unixepoch()+600").run()
    code,report=await configure_from_grant(request,env,api)
    assert code==200 and report['commands_verified']
    before=len(api.calls)
    assert (await configure_from_grant(request,env,api))[0]==403 and len(api.calls)==before
    assert (await db.prepare("SELECT status FROM menu_setup_jobs").first())['status']=='complete'


@pytest.mark.asyncio
async def test_failed_setup_is_sanitized_consumed_and_can_be_reconfigured_explicitly():
    db=FakeD1()
    token='A'*43
    digest=hashlib.sha256(token.encode()).hexdigest()
    await db.prepare("INSERT INTO menu_setup_jobs(id,token_digest,expires_at) VALUES('fake',?,unixepoch()+600)").bind(digest).run()
    class FailingAPI:
        async def call(self,*args):
            raise RuntimeError('FAKE_CREDENTIAL_MUST_NOT_APPEAR')
    request=SimpleNamespace(headers={'X-Menu-Setup-Token':token})
    env=SimpleNamespace(DB=db,ADMIN_ID='999')
    code,report=await configure_from_grant(request,env,FailingAPI())
    assert code==503 and report=={'error':'menu_setup_failed'}
    assert (await db.prepare('SELECT status FROM menu_setup_jobs').first())['status']=='needs_review'
    assert (await configure_from_grant(request,env,CommandAPI()))[0]==403
