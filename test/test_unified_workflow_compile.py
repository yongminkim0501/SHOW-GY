def test_unified_workflow_compiles_and_has_expected_nodes():
    from chatbot.workflows.unified_workflow import app
    # 컴파일 가능 + 핵심 노드들 존재 확인
    graph = app.get_graph()
    node_names = set(graph.nodes.keys())
    expected = {
        "filtering",
        "domain_guard",
        "style_intent",
        "dispatcher_agent",
        "tool_node",
        "unified_response_node",
        "ban_check",
    }
    assert expected.issubset(node_names), f"missing: {expected - node_names}"
