"""Candidate one-stat-per-entry logical census, retaining path-based charges."""
import os
from pathlib import Path
import stat


def _entry_bytes(info):
    return info.st_size if stat.S_ISREG(info.st_mode) or stat.S_ISLNK(info.st_mode) else 0


def scan_logical_bytes(root):
    """Count all logical file/link names. Never follow a directory symlink."""
    if os.name == 'posix':
        flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW

        def walk(fd):
            total = 0
            with os.scandir(fd) as entries:
                for entry in entries:
                    try:
                        info = entry.stat(follow_symlinks=False)
                        if stat.S_ISDIR(info.st_mode):
                            sub = os.open(entry.name, flags, dir_fd=fd)
                            try:
                                opened = os.fstat(sub)
                                if (info.st_dev, info.st_ino) != (opened.st_dev, opened.st_ino):
                                    raise RuntimeError('Directory identity changed during the capacity census')
                                total += walk(sub)
                            finally:
                                os.close(sub)
                        else:
                            total += _entry_bytes(info)
                    except FileNotFoundError:
                        # An entry removed during the walk consumes no space.
                        continue
            return total

        fd = os.open(root, flags)
        try:
            return walk(fd)
        finally:
            os.close(fd)

    # A Windows workstation can validate the accounting on a local fixture.
    stack = [Path(root)]
    total = 0
    while stack:
        with os.scandir(stack.pop()) as entries:
            for entry in entries:
                try:
                    info = entry.stat(follow_symlinks=False)
                    if stat.S_ISDIR(info.st_mode) and info.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                        raise RuntimeError('Refusing to traverse a Windows reparse point')
                    if stat.S_ISDIR(info.st_mode):
                        stack.append(Path(entry.path))
                    else:
                        total += _entry_bytes(info)
                except FileNotFoundError:
                    continue
    return total
