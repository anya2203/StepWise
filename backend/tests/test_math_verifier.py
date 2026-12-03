from app.models import ConfirmedStepInput
from app.services.math_verifier import verify_solution_steps
from app.services.remediation_service import verify_bridge_answer


def test_one_step_equation_valid():
    steps = [
        ConfirmedStepInput(step_number=1, expression="x + 7 = 15"),
        ConfirmedStepInput(step_number=2, expression="x = 8"),
    ]
    report = verify_solution_steps(
        session_id="test-one-step",
        learner_id="student-1",
        question_expression="x + 7 = 15",
        topic="One-step equations",
        target_variable="x",
        steps=steps,
    )
    assert report.all_steps_valid is True
    assert report.is_complete_solution is True


def test_two_step_equation_sign_error_detected():
    steps = [
        ConfirmedStepInput(step_number=1, expression="3x - 7 = 14"),
        ConfirmedStepInput(step_number=2, expression="3x = 14 - 7"),
        ConfirmedStepInput(step_number=3, expression="3x = 7"),
    ]
    report = verify_solution_steps(
        session_id="test-two-step-err",
        learner_id="student-1",
        question_expression="3*x - 7 = 14",
        topic="Two-step equations",
        target_variable="x",
        steps=steps,
    )
    assert report.all_steps_valid is False
    assert report.first_incorrect_step == 2
    assert report.first_error_category in ("transposition_error", "sign_error")
    assert report.step_results[0].status == "verified"
    assert report.step_results[1].status == "first_break"
    assert report.step_results[2].status == "consistent_follow_through"


def test_variables_on_both_sides_sign_slip_case():
    steps = [
        ConfirmedStepInput(step_number=1, expression="4x - 7 = 2x + 5"),
        ConfirmedStepInput(step_number=2, expression="4x - 2x = 5 - 7"),
        ConfirmedStepInput(step_number=3, expression="2x = -2"),
        ConfirmedStepInput(step_number=4, expression="x = -1"),
    ]
    report = verify_solution_steps(
        session_id="test-saakshi-err",
        learner_id="demo-quick-learner",
        question_expression="4*x - 7 = 2*x + 5",
        topic="Variables on both sides",
        target_variable="x",
        steps=steps,
    )
    assert report.all_steps_valid is False
    assert report.first_incorrect_step == 2
    assert report.first_error_category in ("transposition_error", "sign_error")


def test_distributive_property_bracket_case():
    steps = [
        ConfirmedStepInput(step_number=1, expression="3(2x - 4) = 2x + 8"),
        ConfirmedStepInput(step_number=2, expression="6x - 4 = 2x + 8"),
        ConfirmedStepInput(step_number=3, expression="4x = 12"),
        ConfirmedStepInput(step_number=4, expression="x = 3"),
    ]
    report = verify_solution_steps(
        session_id="test-rohan-err",
        learner_id="demo-confused-learner",
        question_expression="3*(2*x - 4) = 2*x + 8",
        topic="Distributive property",
        target_variable="x",
        steps=steps,
    )
    assert report.all_steps_valid is False
    assert report.first_incorrect_step == 2
    assert report.first_error_category == "distribution_error"


def test_valid_but_incomplete_linear_solution():
    steps = [
        ConfirmedStepInput(step_number=1, expression="4x - 7 = 2x + 5"),
        ConfirmedStepInput(step_number=2, expression="2x = 12"),
    ]
    report = verify_solution_steps(
        session_id="test-incomplete",
        learner_id="student-5",
        question_expression="4*x - 7 = 2*x + 5",
        topic="Variables on both sides",
        target_variable="x",
        steps=steps,
    )
    assert report.all_steps_valid is True
    assert report.is_complete_solution is False


def test_sympy_bridge_question_verification():
    ok = verify_bridge_answer("bridge-dist-1", "3x - 12")
    assert ok.is_correct is True
    assert ok.mastery_bonus == 4

    wrong = verify_bridge_answer("bridge-dist-1", "3x - 4")
    assert wrong.is_correct is False

    unexpanded = verify_bridge_answer("bridge-dist-1", "3(x - 4)")
    assert unexpanded.is_correct is False

    eq_ok = verify_bridge_answer("bridge-trans-1", "x = 12")
    assert eq_ok.is_correct is True
