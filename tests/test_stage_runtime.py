import pytest

from research.stage_runtime import ARTIFACTS, stage


def test_private_runtime(tmp_path):
    source = tmp_path / "source"
    dest = tmp_path / "runtime"
    with pytest.raises(FileNotFoundError):
        stage(source, dest)
    assert not dest.exists()
    for folder, names in ARTIFACTS.items():
        (source / folder).mkdir(parents=True, exist_ok=True)
        for name in names.split():
            (source / folder / name).write_bytes(b"test")
    (source / "private.db").touch()
    stage(source, dest)
    assert dest.stat().st_mode & 0o077 == 0
    files = [p for p in dest.rglob("*") if p.is_file()]
    assert len(files) == 37
    assert all(p.read_bytes() == b"test" for p in files)
    assert all(p.stat().st_mode & 0o222 == 0 for p in files)
    with pytest.raises(FileExistsError):
        stage(source, dest)
