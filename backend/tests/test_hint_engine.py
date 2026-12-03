from app.models import ConfirmedStepInput
from app.services.hint_engine import generate_progressive_hint
from app.services.math_verifier import verify_solution_steps


def test_progressive_hints_l1_l2_l3_do_not_reveal_final_solution():
    steps = [
        ConfirmedStepInput(step_number=1, expression="3(2x - 4) = 2x + 8"),
        ConfirmedStepInput(step_number=2, expression="6x - 4 = 2x + 8"),
        ConfirmedStepInput(step_number=3, expression="4x = 12"),
        ConfirmedStepInput(step_number=4, expression="x = 3"),
    ]
    report = verify_solution_steps(
        session_id="hint-test-1",
        learner_id="demo-confused-learner",
        question_expression="3*(2*x - 4) = 2*x + 8",
        topic="Distributive property",
        target_variable="x",
        steps=steps,
    )

    h1 = generate_progressive_hint(report, level=1, persona="Needs Scaffolding")
    h2 = generate_progressive_hint(report, level=2, persona="Needs Scaffolding")
    h3 = generate_progressive_hint(report, level=3, persona="Needs Scaffolding")

    assert h1.step_number == 2
    assert h1.level == 1
    assert h1.scaffold_prompt is None
    assert h2.level == 2
    assert h3.level == 3
    assert h3.scaffold_prompt is not None
    for h in (h1, h2, h3):
        combined = f"{h.hint_text} {h.guiding_question} {h.scaffold_prompt or ''}".lower()
        assert "x = 5" not in combined
        assert "x=5" not in combined
        assert h.does_not_reveal_solution is True
