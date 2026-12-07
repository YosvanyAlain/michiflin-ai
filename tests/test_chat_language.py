"""ES/EN routing is local, conservative, persistent and independent of aliases."""
import copy
import pytest
from michiflin import access, app, commands, interaction, names, state
from michiflin.util import language_signal
from tests.test_chat_interface_choice import visitor, process, ALICE, BOB


@pytest.mark.parametrize('text,expected',[
 ('Hola','es'),('Hi!','en'),('hey','en'),('Buenas, necesito ayuda','es'),
 ('Please explain how this works','en'),('Quiero buscar un libro','es'),
 ('¿Puedes ayudarme con este archivo?','es'),('Thanks','en'),('Gracias','es'),
 ('https://example.org/hello/please/help',''),('https://example.org/qué/clima',''),
 ('`hello please`',''),('```python\nhello = "please help"\n```',''),
 ('> hello please\nHola','es'),('café',''),('ok',''),('123 👍',''),
 ('hello hola',''),('hello hello hello hola',''),('la',''),('the',''),
 ('hello.pdf',''),('help@example.com',''),('Hola https://example.com/english/help','es'),
 ('Please read https://example.com/español/ayuda','en')])
def test_language_evidence(text,expected):
    assert language_signal(text)==expected


@pytest.mark.parametrize('key,pair',list(names.COMMANDS.items()))
def test_every_localized_command_is_accepted(key,pair):
    for alias in pair:
        parsed=commands.parse('  /'+alias.upper()+'\targument\nsecond  ')
        assert parsed[0]==('settings' if key=='set' else key)
        assert parsed[2]=='argument\nsecond'


def test_known_language_beats_command_spelling_and_foreign_arguments(visitor,monkeypatch):
    assert app._locale('Hola',21)=='es'
    for text in ['/help','/commands','/search weather in London','/translate hello please']:
        assert app._locale(text,21)=='es'
    # Strong ordinary prose can switch automatic language; a weak token cannot.
    assert app._locale('Please help me find this file',21)=='en'
    assert app._locale('/ayuda',21)=='en'
    assert app._locale('la',21)=='en'
    assert app._locale('https://example.com/ayuda/qué',21)=='en'
    # Already observed application language also beats an alias for a new chat.
    monkeypatch.setattr(app.miniapp,'observed_locale',lambda cid:'es')
    assert app._locale('/help',22)=='es'


def test_language_survives_cache_reset_but_not_regrant_or_person_removal(visitor,monkeypatch):
    assert app._locale('Hello',21)=='en'
    app._last_locale.clear()
    assert app._locale('/ayuda',21)=='en'
    monkeypatch.setattr(access,'session_stamp',lambda address:'new-grant')
    assert app._locale('/ayuda',21)=='es'
    state.forget_person(ALICE)
    assert not any(k.startswith(ALICE+':') for k in state.data['chat_languages'])


def test_fixed_preference_wins_over_both_prose_and_commands(visitor):
    state.data['prefs'][ALICE]={'language':'es'}
    assert app._locale('Hello please',21)=='es'
    assert app._locale('/help',21)=='es'
    state.data['prefs'][ALICE]['language']='en'
    assert app._locale('Hola, necesito ayuda',21)=='en'
    assert app._locale('/ayuda',21)=='en'


@pytest.mark.parametrize('alias',['/help','/ayuda','/HELP',' /ayuda\t2 '])
def test_help_works_before_choice_without_ai_or_switching(visitor,alias):
    process(alias)
    assert visitor.called
    assert interaction.record(21)=={}
    app.agent.handle.assert_not_called()
    app.agent.handle_attachment.assert_not_called()
    # Once app-only was chosen, help must still work without changing it.
    interaction.choose(21,'app')
    visitor.reset_mock()
    process(alias)
    assert visitor.called and interaction.record(21)['mode']=='app'
    assert 'Abre la miniapp de este chat' not in visitor.call_args.args[1]
