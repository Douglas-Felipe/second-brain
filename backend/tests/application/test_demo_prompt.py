from datetime import date

from second_brain.application.asking.assistant import Assistant


def prompt(**changes):
    assistant = Assistant(
        None, None, None, "America/Sao_Paulo", lambda: date(2026, 12, 28), **changes
    )
    return assistant._system_prompt().content


def test_personal_diary_speaks_to_its_owner():
    content = prompt()
    assert "Você ajuda uma pessoa a relembrar o que ela mesma anotou" in content
    assert 'responda "Não encontrei isso no seu diário." e pare' in content
    assert "visitante" not in content


def test_demo_speaks_to_a_visitor_about_the_project():
    content = prompt(demo=True)
    assert "visitante" in content
    assert 'responda "Não encontrei isso nas anotações do projeto." e pare' in content
    assert "Não encontrei isso no seu diário" not in content
    assert "diário pessoal dela" not in content


def test_demo_mode_reaches_the_assistant(settings, unit_of_work, embedder):
    from second_brain.bootstrap import build_services

    for demo in (False, True):
        changed = settings.model_copy(update={"demo_mode": demo})
        assert build_services(changed, unit_of_work, embedder, object()).assistant.demo is demo
