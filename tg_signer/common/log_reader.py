"""Chunked backward log tail reader to avoid loading large logs into RAM."""

import os
from collections import deque
from pathlib import Path
from typing import Any, Dict, List, Union


def tail_file(
    path: Union[str, Path], limit: int = 200, *, chunk_size: int = 8192
) -> List[str]:
    file_path = Path(path)
    if not file_path.is_file() or limit <= 0:
        return []

    buffer: deque[str] = deque()
    with open(file_path, "rb") as fp:
        fp.seek(0, os.SEEK_END)
        position = fp.tell()
        if position == 0:
            return []
        # Skip one trailing newline so files ending in \n don't yield a blank tail line.
        if position >= 1:
            fp.seek(position - 1)
            if fp.read(1) == b"\n":
                position -= 1
                if position >= 1:
                    fp.seek(position - 1)
                    if fp.read(1) == b"\r":
                        position -= 1

        leftover = b""
        while position > 0 and len(buffer) < limit:
            read_size = min(chunk_size, position)
            position -= read_size
            fp.seek(position)
            chunk = fp.read(read_size)
            data = chunk + leftover
            lines = data.split(b"\n")
            leftover = lines[0]
            for line in reversed(lines[1:]):
                buffer.appendleft(line.decode("utf-8", errors="replace").rstrip("\r"))
                if len(buffer) >= limit:
                    break

        if len(buffer) < limit and leftover:
            buffer.appendleft(leftover.decode("utf-8", errors="replace").rstrip("\r"))

    return list(buffer)


def count_lines(path: Union[str, Path], *, chunk_size: int = 65536) -> int:
    file_path = Path(path)
    if not file_path.is_file():
        return 0
    total = 0
    last_byte = b""
    with open(file_path, "rb") as fp:
        while True:
            chunk = fp.read(chunk_size)
            if not chunk:
                break
            total += chunk.count(b"\n")
            last_byte = chunk[-1:]
    if last_byte and last_byte != b"\n":
        total += 1
    return total


def read_log_tail(path: Union[str, Path], lines: int = 120) -> Dict[str, Any]:
    file_path = Path(path)
    safe_lines = max(1, min(int(lines or 120), 1000))
    if not file_path.is_file():
        return {
            "file": file_path.name,
            "path": str(file_path),
            "exists": False,
            "content": "",
            "line_count": 0,
            "total_lines": 0,
        }
    tail = tail_file(file_path, limit=safe_lines)
    total = count_lines(file_path)
    return {
        "file": file_path.name,
        "path": str(file_path),
        "exists": True,
        "content": "\n".join(tail),
        "line_count": len(tail),
        "total_lines": total,
    }
