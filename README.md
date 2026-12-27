# Python 디버거

[The Debugging Book](https://www.debuggingbook.org/)의 「Tracing Executions」와 「How Debuggers Work」를 읽으며 만든 간단한 Python 디버거입니다. `sys.settrace()`로 대상 스크립트의 실행 이벤트를 받고, 중단점에서 변수와 호출 스택을 확인할 수 있습니다. 「How Debuggers Work」 Exercise 2에 제시된 명령어와 추가 기능 `history`를 구현했습니다.

## 실행

Python 3.10 이상이 필요합니다. 외부 패키지는 사용하지 않습니다.

```bash
python3 디버거.py examples/sample.py
```

다른 스크립트를 실행하거나 인자를 전달하려면 다음 형식을 사용합니다.

```bash
python3 디버거.py 대상.py [대상에_전달할_인자 ...]
```

디버거는 대상 파일의 첫 실행 줄에서 멈춥니다. `(debugger)` 프롬프트에서 다음처럼 입력해 볼 수 있습니다.

```text
break twice
continue
where
print value
finish
history
continue
```

## 명령어

| 명령어 | 동작 |
| --- | --- |
| `step` | 다음 줄에서 멈춤. 호출된 함수 안으로 들어갈 수 있음 |
| `next` | 현재 함수의 다음 줄에서 멈춤 |
| `continue` | 중단점이나 감시 값 변화까지 실행 |
| `break [줄번호\|함수명]` | 중단점 조회 또는 추가 |
| `delete [줄번호\|함수명\|감시식]` | 중단점·감시식 제거 |
| `watch [식]` | 식의 표시 값 변화를 감시 |
| `print [식]`, `list [줄번호]` | 변수 값과 소스 코드 확인 |
| `where`, `up`, `down` | 호출 스택 확인과 조회할 프레임 선택 |
| `until [줄번호]`, `finish` | 지정한 줄 이후 또는 현재 함수의 반환 직전까지 진행 |
| `history [개수]` | 최근 멈춘 위치 확인 |
| `help [명령어]`, `quit` | 도움말, 실행 중단 |

명령어별 사용법과 동작 범위는 [디버거_메뉴얼.md](디버거_메뉴얼.md)에 정리했습니다.

## 확인

```bash
python3 -m unittest discover -s tests -v
```

디버거는 대상 파일에 속한 프레임과 현재 스레드만 추적합니다. `print 식`과 `watch 식`은 Python 식을 실제로 평가하므로 신뢰할 수 있는 식을 사용해야 합니다.

## 참고 자료

- [Introduction to Debugging](https://www.debuggingbook.org/html/Intro_Debugging.html)
- [Tracing Executions](https://www.debuggingbook.org/html/Tracer.html)
- [How Debuggers Work — Exercise 2](https://www.debuggingbook.org/html/Debugger.html#exercise-2-more-commands)
- [Python 공식 문서 — `sys.settrace()`](https://docs.python.org/3/library/sys.html#sys.settrace)
