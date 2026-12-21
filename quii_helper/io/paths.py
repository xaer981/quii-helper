from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(".")
DATA_DIR = PROJECT_ROOT / "data"
OUTPUT_TIMESTAMP_FORMAT = "%d-%m-%Y_%H-%M-%S"


def _resolved_data_root() -> Path:
    return DATA_DIR.resolve(strict=False)


def _strip_data_prefix(path: Path) -> Path:
    parts = path.parts
    if parts and parts[0].lower() == DATA_DIR.name.lower():
        return Path(*parts[1:]) if len(parts) > 1 else Path()
    return path


def ensure_data_dir() -> Path:
    data_root = _resolved_data_root()
    data_root.mkdir(parents=True, exist_ok=True)
    return data_root


def resolve_data_dir(
    directory: str | Path | None = None, *, create: bool = True
) -> Path:
    """Resolve an output directory; memory-only consumers can skip creation."""
    data_root = _resolved_data_root()
    if directory is None:
        output_dir = data_root
    else:
        candidate = Path(directory).expanduser()
        output_dir = (
            candidate
            if candidate.is_absolute()
            else data_root / _strip_data_prefix(candidate)
        )

    if create:
        output_dir.mkdir(parents=True, exist_ok=True)
    return output_dir.resolve(strict=False)


def resolve_data_path(path: str | Path) -> Path:
    """Create parent directories without remapping absolute output paths."""
    data_root = _resolved_data_root()
    candidate = Path(path).expanduser()
    if candidate.is_absolute():
        output_path = candidate
    else:
        output_path = data_root / _strip_data_prefix(candidate)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    return output_path.resolve(strict=False)


def data_path(*parts: str | Path) -> Path:
    return resolve_data_path(Path(*parts))


def _reservation_path(base: Path) -> Path:
    return base.with_name(f".{base.name}.quii-reserved")


def release_output_reservation(base: Path) -> None:
    """Release an automatic name without ever touching a media file."""
    reservation = _reservation_path(base)
    try:
        if reservation.stat().st_size == 0:
            reservation.unlink()
    except OSError:
        pass


def timestamped_output_base(
    directory: Path | None = None,
    *,
    timestamp_format: str = OUTPUT_TIMESTAMP_FORMAT,
) -> Path:
    """Reserve an automatic output base until release_output_reservation()."""
    output_dir = resolve_data_dir(directory)
    stem = datetime.now().strftime(timestamp_format)
    suffixes = (".mp4", ".jpg", ".h264")
    for index in range(1, 1000):
        candidate = output_dir / (stem if index == 1 else f"{stem}_{index}")
        if any(
            candidate.with_name(candidate.name + suffix).exists()
            for suffix in suffixes
        ):
            continue
        reservation = _reservation_path(candidate)
        try:
            with reservation.open("xb"):
                pass
        except FileExistsError:
            continue
        # A previous writer may have published its outputs after our first check.
        if any(
            candidate.with_name(candidate.name + suffix).exists()
            for suffix in suffixes
        ):
            reservation.unlink()
            continue
        return candidate.resolve()
    raise RuntimeError(
        f"could not allocate unique timestamped output name for {stem}"
    )
