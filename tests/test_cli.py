from app.cli import main


def test_cli_eval_passes_for_v3(capsys):
    exit_code = main(["eval", "--prompt", "v3", "--model", "gpt-4.1", "--threshold", "80"])
    captured = capsys.readouterr().out
    assert exit_code == 0
    assert "Gate Status    : PASS" in captured


def test_cli_eval_fails_when_below_threshold(capsys):
    exit_code = main(["eval", "--prompt", "v1", "--model", "gpt-4.1-mini", "--threshold", "80"])
    captured = capsys.readouterr().out
    assert exit_code == 1
    assert "Gate Status    : FAIL" in captured
