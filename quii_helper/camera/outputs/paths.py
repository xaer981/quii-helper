from pathlib import Path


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


def output_base_from_path(output_path: str | Path | None) -> Path | None:
    if output_path is None:
        return None
    path = Path(output_path)
    return path.with_suffix("") if path.suffix else path
