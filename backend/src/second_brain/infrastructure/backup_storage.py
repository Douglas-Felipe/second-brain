from pathlib import Path

from second_brain.application.ports import BackupStorage

S3_SCHEME = "s3://"


class FolderStorage:
    def __init__(self, folder: Path) -> None:
        self._folder = folder

    def save(self, name: str, content: bytes) -> str:
        self._folder.mkdir(parents=True, exist_ok=True)
        path = self._folder / name
        path.write_bytes(content)
        return str(path)


class S3Storage:
    def __init__(self, bucket: str, prefix: str) -> None:
        self._bucket = bucket
        self._prefix = prefix.strip("/")

    def save(self, name: str, content: bytes) -> str:
        import boto3

        key = f"{self._prefix}/{name}".lstrip("/")
        boto3.client("s3").put_object(Bucket=self._bucket, Key=key, Body=content)
        return f"{S3_SCHEME}{self._bucket}/{key}"


def build_backup_storage(destination: str) -> BackupStorage:
    """Aceita uma pasta ou `s3://bucket/prefixo`."""
    if destination.startswith(S3_SCHEME):
        bucket, _, prefix = destination.removeprefix(S3_SCHEME).partition("/")
        return S3Storage(bucket, prefix)
    return FolderStorage(Path(destination))
