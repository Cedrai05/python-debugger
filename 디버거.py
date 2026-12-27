"""The Debugging Book의 추적 원리를 바탕으로 만든 작은 Python 디버거.

사용법: python3 디버거.py 대상.py [대상에 전달할 인자 ...]
"""

from __future__ import annotations

import ast
from collections import deque
import inspect
import linecache
from pathlib import Path
import sys
import tokenize
import traceback
from types import FrameType
from typing import Any


class DebuggerQuit(BaseException):
    """quit 명령으로 대상 실행을 중단한다."""


class SimpleDebugger:
    HELP = {
        "help": "help [명령어] : 명령어 사용법을 보여줍니다.",
        "step": "step : 다음 실행 줄에서 멈춥니다. 함수 안으로 들어갈 수 있습니다.",
        "next": "next : 현재 프레임의 다음 줄까지 진행합니다.",
        "continue": "continue : 중단점 또는 감시 값 변화까지 진행합니다.",
        "break": "break [줄번호|함수명] : 중단점을 조회하거나 추가합니다.",
        "delete": "delete [줄번호|함수명|감시식] : 항목을 지웁니다. 인자가 없으면 전부 지웁니다.",
        "watch": "watch [식] : 감시식을 조회하거나 추가합니다.",
        "print": "print [식] : 선택한 프레임의 변수 또는 식의 값을 출력합니다.",
        "list": "list [줄번호] : 선택한 프레임의 함수 소스를 보여줍니다.",
        "where": "where : 대상 파일의 호출 스택을 보여줍니다.",
        "up": "up : 호출자 프레임을 선택합니다.",
        "down": "down : 안쪽 프레임을 선택합니다.",
        "until": "until [줄번호] : 현재 프레임에서 기준보다 큰 줄까지 진행합니다.",
        "finish": "finish : 현재 프레임의 반환 직전에 멈춥니다.",
        "history": "history [개수] : 최근 멈춘 위치를 보여줍니다. 기본 10개, 최대 50개.",
        "quit": "quit : 대상 실행을 중단합니다.",
    }

    def __init__(self, filename: Path) -> None:
        self.filename = filename.resolve()
        with tokenize.open(self.filename) as source:
            self.lines = source.read().splitlines()
        tree = ast.parse("\n".join(self.lines), filename=str(self.filename))
        self.function_names = {
            node.name for node in ast.walk(tree)
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        }
        self.line_breaks: set[int] = set()
        self.function_breaks: set[str] = set()
        self.watches: set[str] = set()
        self.watch_values: dict[FrameType, dict[str, str]] = {}
        self.mode = "step"
        self.mode_frame: FrameType | None = None
        self.until_line = 0
        self.stopped_frame: FrameType | None = None
        self.selected_index = 0
        self.history: deque[tuple[str, int, str, str]] = deque(maxlen=50)
        self.quitting = False

    def _is_target(self, frame: FrameType) -> bool:
        return Path(frame.f_code.co_filename).resolve() == self.filename

    def _trace(self, frame: FrameType, event: str, arg: Any):
        if self.quitting or not self._is_target(frame):
            return None

        if event == "call":
            if frame.f_code.co_name in self.function_breaks:
                self._stop(frame, event, f"함수 중단점: {frame.f_code.co_name}")
            return self._trace

        if event == "line":
            changed = self._check_watches(frame)
            reason = None
            if changed:
                reason = changed
            elif frame.f_lineno in self.line_breaks:
                reason = f"줄 중단점: {frame.f_lineno}"
            elif self.mode == "step":
                reason = "한 줄 실행"
            elif self.mode == "next" and frame is self.mode_frame:
                reason = "다음 줄"
            elif self.mode == "until" and frame is self.mode_frame and frame.f_lineno > self.until_line:
                reason = f"{self.until_line}번 줄 이후"
            if reason:
                self._stop(frame, event, reason)

        elif event == "return":
            if frame is self.mode_frame and self.mode in {"next", "until", "finish"}:
                self._stop(frame, event, "함수 반환")
            self.watch_values.pop(frame, None)

        return self._trace

    def _eval_text(self, expression: str, frame: FrameType) -> str:
        try:
            value = eval(expression, frame.f_globals, frame.f_locals)
            return repr(value)
        except Exception as error:
            return f"<평가 불가: {type(error).__name__}: {error}>"

    def _check_watches(self, frame: FrameType) -> str | None:
        if not self.watches:
            return None
        previous = self.watch_values.setdefault(frame, {})
        first_change = None
        for expression in sorted(self.watches):
            current = self._eval_text(expression, frame)
            old = previous.get(expression)
            previous[expression] = current
            if old is not None and old != current and first_change is None:
                first_change = f"감시 값 변화: {expression}: {old} → {current}"
        return first_change

    def _stack(self) -> list[FrameType]:
        stack = []
        frame = self.stopped_frame
        while frame is not None:
            if self._is_target(frame):
                stack.append(frame)
            frame = frame.f_back
        return stack

    def _selected(self) -> FrameType:
        return self._stack()[self.selected_index]

    def _location(self, frame: FrameType, event: str) -> str:
        return f"{self.filename.name}:{frame.f_lineno} {frame.f_code.co_name} [{event}]"

    def _stop(self, frame: FrameType, event: str, reason: str) -> None:
        self.stopped_frame = frame
        self.selected_index = 0
        self.mode = "continue"
        self.mode_frame = None
        self.history.append((self.filename.name, frame.f_lineno, frame.f_code.co_name, reason))
        print(f"\n멈춤 — {reason}")
        self._show_line(frame, event)
        while True:
            try:
                command = input("(debugger) ").strip()
            except (EOFError, KeyboardInterrupt):
                command = "quit"
            if not command:
                continue
            if self._command(command):
                return

    def _show_line(self, frame: FrameType, event: str) -> None:
        print(self._location(frame, event))
        source = linecache.getline(str(self.filename), frame.f_lineno).rstrip("\n")
        if source:
            print(f"  {frame.f_lineno:4} > {source}")

    def _positive_int(self, text: str, label: str, maximum: int | None = None) -> int | None:
        try:
            value = int(text)
        except ValueError:
            print(f"{label}: 양의 정수를 입력하세요.")
            return None
        if value < 1 or (maximum is not None and value > maximum):
            end = f"1~{maximum}" if maximum is not None else "양의"
            print(f"{label}: {end} 정수를 입력하세요.")
            return None
        return value

    def _command(self, command: str) -> bool:
        name, _, argument = command.partition(" ")
        argument = argument.strip()
        if name not in self.HELP:
            print(f"알 수 없는 명령어: {name}. help를 입력하세요.")
            return False

        if name == "help":
            if argument:
                print(self.HELP.get(argument, f"알 수 없는 명령어: {argument}"))
            else:
                for entry in self.HELP.values():
                    print(entry)
        elif name in {"step", "next", "continue", "until", "finish", "quit"}:
            if name not in {"until"} and argument:
                print(self.HELP[name])
                return False
            if name == "until" and argument:
                number = self._positive_int(argument, "until")
                if number is None:
                    return False
                self.until_line = number
            elif name == "until":
                self.until_line = self.stopped_frame.f_lineno
            if name == "quit":
                self.quitting = True
                raise DebuggerQuit()
            self.mode = name
            self.mode_frame = self.stopped_frame if name in {"next", "until", "finish"} else None
            return True
        elif name == "break":
            if not argument:
                print(f"줄 중단점: {sorted(self.line_breaks)}")
                print(f"함수 중단점: {sorted(self.function_breaks)}")
            elif argument.isdecimal():
                number = self._positive_int(argument, "break", len(self.lines))
                if number is not None:
                    self.line_breaks.add(number)
                    print(f"줄 중단점 추가: {number}")
            elif argument.isidentifier() and argument in self.function_names:
                self.function_breaks.add(argument)
                print(f"함수 중단점 추가: {argument}")
            else:
                print("대상 파일에 정의된 함수 이름 또는 파일 안의 줄 번호를 입력하세요.")
        elif name == "delete":
            if not argument:
                self.line_breaks.clear()
                self.function_breaks.clear()
                self.watches.clear()
                self.watch_values.clear()
                print("모든 중단점과 감시식을 지웠습니다.")
            elif argument.startswith("watch "):
                self._delete_watch(argument[6:].strip())
            elif argument.isdecimal():
                number = int(argument)
                if number in self.line_breaks:
                    self.line_breaks.remove(number)
                    print(f"줄 중단점 삭제: {number}")
                else:
                    print("해당 줄 중단점이 없습니다.")
            elif argument in self.function_breaks:
                self.function_breaks.remove(argument)
                print(f"함수 중단점 삭제: {argument}")
            else:
                self._delete_watch(argument)
        elif name == "watch":
            if not argument:
                print(f"감시식: {sorted(self.watches)}")
            else:
                try:
                    compile(argument, "<watch>", "eval")
                except SyntaxError as error:
                    print(f"식 문법 오류: {error.msg}")
                    return False
                self.watches.add(argument)
                if self.stopped_frame is not None:
                    self.watch_values.setdefault(self.stopped_frame, {})[argument] = self._eval_text(
                        argument, self.stopped_frame
                    )
                print(f"감시식 추가: {argument}")
        elif name == "print":
            frame = self._selected()
            if argument:
                print(f"{argument} = {self._eval_text(argument, frame)}")
            else:
                if not frame.f_locals:
                    print("지역 변수가 없습니다.")
                for key, value in sorted(frame.f_locals.items()):
                    try:
                        displayed = repr(value)
                    except Exception as error:
                        displayed = f"<표시 불가: {type(error).__name__}: {error}>"
                    print(f"{key} = {displayed}")
        elif name == "list":
            frame = self._selected()
            if argument:
                number = self._positive_int(argument, "list", len(self.lines))
                if number is None:
                    return False
                start, end = max(1, number - 5), min(len(self.lines), number + 5)
            elif frame.f_code.co_name == "<module>":
                start, end = max(1, frame.f_lineno - 5), min(len(self.lines), frame.f_lineno + 5)
            else:
                try:
                    source, start = inspect.getsourcelines(frame.f_code)
                    end = start + len(source) - 1
                except (OSError, TypeError):
                    start, end = max(1, frame.f_lineno - 5), min(len(self.lines), frame.f_lineno + 5)
            for number in range(start, end + 1):
                marker = ">" if number == frame.f_lineno else " "
                print(f"{number:4}{marker} {linecache.getline(str(self.filename), number).rstrip()}")
        elif name == "where":
            if argument:
                print(self.HELP[name])
                return False
            for index, frame in enumerate(self._stack()):
                marker = ">" if index == self.selected_index else " "
                print(f"{marker} {index}: {self.filename.name}:{frame.f_lineno} {frame.f_code.co_name}")
        elif name in {"up", "down"}:
            if argument:
                print(self.HELP[name])
                return False
            new_index = self.selected_index + (1 if name == "up" else -1)
            stack = self._stack()
            if 0 <= new_index < len(stack):
                self.selected_index = new_index
                self._show_line(stack[new_index], "선택")
            else:
                print("더 이상 이동할 프레임이 없습니다.")
        elif name == "history":
            count = 10
            if argument:
                parsed = self._positive_int(argument, "history", 50)
                if parsed is None:
                    return False
                count = parsed
            start = max(0, len(self.history) - count)
            for index, (filename, line, function, reason) in enumerate(list(self.history)[start:], start + 1):
                print(f"{index:2}. {filename}:{line} {function} — {reason}")
        return False

    def _delete_watch(self, expression: str) -> None:
        if expression in self.watches:
            self.watches.remove(expression)
            for values in self.watch_values.values():
                values.pop(expression, None)
            print(f"감시식 삭제: {expression}")
        else:
            print("해당 감시식이 없습니다.")

    def run(self, arguments: list[str]) -> int:
        filename = str(self.filename)
        old_argv = sys.argv
        old_path = sys.path[:]
        old_trace = sys.gettrace()
        sys.argv = [filename, *arguments]
        sys.path.insert(0, str(self.filename.parent))
        namespace = {
            "__name__": "__main__",
            "__file__": filename,
            "__package__": None,
            "__builtins__": __builtins__,
        }
        try:
            code = compile(self.filename.read_bytes(), filename, "exec")
            sys.settrace(self._trace)
            exec(code, namespace)
            print("\n대상 프로그램 실행 완료")
            return 0
        except DebuggerQuit:
            print("\n디버깅을 종료했습니다.")
            return 0
        except SystemExit as error:
            return error.code if isinstance(error.code, int) else (0 if error.code is None else 1)
        except BaseException:
            traceback.print_exc()
            return 1
        finally:
            sys.settrace(old_trace)
            sys.argv = old_argv
            sys.path[:] = old_path


def main(argv: list[str]) -> int:
    if not argv or argv[0] in {"-h", "--help"}:
        print("사용법: python3 디버거.py 대상.py [대상에 전달할 인자 ...]")
        return 0 if argv else 2
    filename = Path(argv[0])
    if not filename.is_file() or filename.suffix != ".py":
        print("디버깅할 .py 파일을 지정하세요.", file=sys.stderr)
        return 2
    try:
        debugger = SimpleDebugger(filename)
    except (OSError, UnicodeError, SyntaxError) as error:
        print(f"대상 파일을 읽을 수 없습니다: {error}", file=sys.stderr)
        return 2
    return debugger.run(argv[1:])


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
