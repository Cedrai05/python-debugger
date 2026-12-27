"""사용자 명령이 실제 중단 위치에 미치는 영향을 확인한다."""

from pathlib import Path
import subprocess
import sys
import unittest


ROOT = Path(__file__).resolve().parents[1]
DEBUGGER = ROOT / "디버거.py"
SAMPLE = ROOT / "examples" / "sample.py"


def session(*commands: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(DEBUGGER), str(SAMPLE)],
        input="\n".join(commands) + "\n",
        text=True,
        capture_output=True,
        timeout=10,
        check=False,
    )


class DebuggerCommandTests(unittest.TestCase):
    def test_named_breakpoint_stack_and_finish(self) -> None:
        result = session("break twice", "continue", "where", "print value", "finish", "continue")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("함수 중단점: twice", result.stdout)
        self.assertIn("sample.py:7 main", result.stdout)
        self.assertIn("value = 3", result.stdout)
        self.assertIn("sample.py:3 twice [return]", result.stdout)

    def test_step_enters_called_function(self) -> None:
        result = session("break 7", "continue", "step", "quit")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("sample.py:2 twice [line]", result.stdout)

    def test_next_stays_in_current_function(self) -> None:
        result = session("break 7", "continue", "next", "history", "continue")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("sample.py:8 main [line]", result.stdout)
        self.assertIn("sample.py:8 main — 다음 줄", result.stdout)

    def test_watch_detects_change(self) -> None:
        result = session("break 6", "continue", "watch number", "continue", "delete number", "continue")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("감시 값 변화: number:", result.stdout)
        self.assertIn("감시식 삭제: number", result.stdout)


if __name__ == "__main__":
    unittest.main()
