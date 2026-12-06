"""Regression guard: the documented evaluation results must not silently get worse."""
from evaluation.run_eval import evaluate_logs, evaluate_rules


def test_rules_evaluation_has_no_false_alarms_or_misses():
    result = evaluate_rules()
    wrong = [r for r in result["rows"] if not r["correct"]]
    assert wrong == [], wrong


def test_ci_log_evaluation_is_all_correct():
    result = evaluate_logs()
    assert [r for r in result["rows"] if not r["correct"]] == []
