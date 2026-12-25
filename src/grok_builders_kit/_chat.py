"""Line-oriented terminal chat."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List, Optional, TextIO

from .client import Grok
from .errors import GrokConfigError, GrokError
from .presets import get_preset

MAX_HISTORY_MESSAGES = 40
MAX_LINE = 32768
History = List[Dict[str, str]]
HELP = """ /help  /exit  /quit  /reset  /new  /history
 /model [name]  /preset [name]  /system [text] ("" clears)
 /save [FILE]"""


def _trim_history(messages: History) -> History:
    """Take complete turns from a transcript of successful exchanges."""
    return messages[-MAX_HISTORY_MESSAGES:]


def _transcript(model: str, messages: History) -> str:
    lines = ["# Grok chat", "", f"- model: {model}", f"- turns: {len(messages) // 2}", ""]
    for item in messages:
        heading = "You" if item["role"] == "user" else "Grok"
        lines.extend([f"## {heading}", item["content"], ""])
    return "\n".join(lines)


def _save(path: Optional[str], model: str, messages: History, err: TextIO) -> None:
    if not path:
        print("grok-kit: specify /save FILE or --save FILE", file=err)
        return
    try:
        Path(path).write_text(_transcript(model, messages), encoding="utf-8")
    except (OSError, ValueError) as exc:
        print(f"grok-kit: cannot save chat: {exc}", file=err)


def run_chat(
    client: Grok, stdin: TextIO, out: TextIO, err: TextIO, *,
    stream: bool = False, preset: Optional[str] = None, system: Optional[str] = None,
    save: Optional[str] = None, web: bool = False, x_search: bool = False,
    temperature: Optional[float] = None, max_output_tokens: Optional[int] = None,
    dry_run: bool = False,
) -> int:
    messages: History = []
    tty = getattr(stdin, "isatty", lambda: False)()
    failed = succeeded = False
    while True:
        if tty:
            print("you> ", end="", file=err, flush=True)
        line = stdin.readline(MAX_LINE + 2)
        if not line:
            break
        raw = line.removesuffix("\n").removesuffix("\r")
        if len(raw) > MAX_LINE:
            while line and not line.endswith("\n"):
                line = stdin.readline(MAX_LINE + 2)
            print(f"grok-kit: line exceeds {MAX_LINE} characters", file=err)
            failed = True
            continue
        prompt = raw.strip()
        if not prompt:
            continue
        if prompt.startswith("/"):
            command, *args = prompt.split(None, 1)
            arg = args[0] if args else ""
            if command in ("/exit", "/quit"):
                break
            if command == "/help":
                print(HELP, file=out)
            elif command in ("/reset", "/new"):
                messages.clear()
            elif command == "/history":
                turns = len(messages) // 2
                print(f"{turns} turn" if turns == 1 else f"{turns} turns", file=out)
            elif command == "/model":
                if arg:
                    client.model = arg
                print(client.model, file=out)
            elif command == "/preset":
                if arg:
                    try:
                        get_preset(arg)
                    except GrokConfigError as exc:
                        print(f"grok-kit: {exc}", file=err)
                        continue
                    preset = arg
                print(preset or "(none)", file=out)
            elif command == "/system":
                if arg or raw.endswith((" ", "\t")):
                    system = None if arg in ("", '""', "''") else arg
                print(system or "(none)", file=out)
            elif command == "/save":
                _save(arg or save, client.model, messages, err)
            else:
                print(f"grok-kit: unknown command {command} (try /help)", file=err)
            continue

        options = dict(history=_trim_history(messages), system=system, preset=preset,
                       temperature=temperature, max_output_tokens=max_output_tokens,
                       web_search=web or None, x_search=x_search or None)
        pieces: List[str] = []
        try:
            if dry_run:
                payload = client.build_request(prompt, **options)
                body = {"url": f"{client.base_url}/responses", "json": payload}
                print(json.dumps(body, ensure_ascii=False), file=out)
                reply = "(dry-run)"
            elif stream:
                for piece in client.stream_text(prompt, **options):
                    out.write(piece)
                    out.flush()
                    pieces.append(piece)
                print(file=out)
                reply = "".join(pieces)
            else:
                response = client.ask(prompt, **options)
                reply = response.text
                print(reply, file=out)
                if response.citations:
                    print("\nSources:", file=out)
                    for url in response.citations:
                        print(f"- {url}", file=out)
        except GrokConfigError:
            raise
        except GrokError as exc:
            if pieces:
                print(file=out)
            message = str(exc)
            if client.api_key:
                message = message.replace(client.api_key, "[redacted]")
            print(f"grok-kit: {message}", file=err)
            failed = True
            continue
        succeeded = True
        messages.extend([{"role": "user", "content": prompt},
                         {"role": "assistant", "content": reply}])

    if save:
        _save(save, client.model, messages, err)
    return int(failed and not succeeded and not dry_run)
