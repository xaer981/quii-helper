from pathlib import Path
from tempfile import NamedTemporaryFile

from quii_helper.io.paths import (
    release_output_reservation,
    timestamped_output_base,
)


def validate_output_path(
    output_path: str | Path | None, expected_suffix: str | tuple[str, ...]
) -> Path | None:
    if output_path is None:
        return None
    path = Path(output_path).expanduser()
    suffixes = (
        (expected_suffix,)
        if isinstance(expected_suffix, str)
        else expected_suffix
    )
    if path.suffix and path.suffix.lower() not in suffixes:
        raise ValueError(
            f"output_path must use {' or '.join(suffixes)} suffix"
        )
    return path.resolve()


def session_output_path(
    output_path: str | Path | None, suffix: str
) -> Path | None:
    """Check the final filename before resolving a possible symlink."""
    if output_path is None:
        return None
    path = Path(output_path).expanduser()
    if not path.suffix:
        path = path.with_suffix(suffix)
    if path.is_symlink():
        raise ValueError("output_path must not be a symlink")
    return validate_output_path(path, suffix)


def output_base_from_path(output_path: str | Path | None) -> Path | None:
    if output_path is None:
        return None
    path = Path(output_path)
    return path.with_suffix("") if path.suffix else path


def write_snapshot(jpeg: bytes, target: Path | None, data_dir: Path) -> Path:
    """Reserve automatic names and replace explicit targets only after writing."""
    if target is None:
        base = timestamped_output_base(data_dir)
        try:
            target = base.with_suffix(".jpg")
            with target.open("xb") as output:
                output.write(jpeg)
            return target
        finally:
            release_output_reservation(base)

    target.parent.mkdir(parents=True, exist_ok=True)
    temporary: Path | None = None
    try:
        with NamedTemporaryFile(dir=target.parent, delete=False) as temp:
            temporary = Path(temp.name)
            temp.write(jpeg)
        temporary.replace(target)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    return target
