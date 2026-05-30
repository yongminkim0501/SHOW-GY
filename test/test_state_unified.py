from chatbot.states.state import LangGraphState


def test_state_has_domain_in_scope_default_false():
    s = LangGraphState()
    assert hasattr(s, "domain_in_scope")
    assert s.domain_in_scope is False


def test_state_has_dispatcher_iterations_default_zero():
    s = LangGraphState()
    assert hasattr(s, "dispatcher_iterations")
    assert s.dispatcher_iterations == 0
