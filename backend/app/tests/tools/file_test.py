import os
from unittest.mock import patch

from app.tools.file import FILE_FOLDER, create_download_file, create_upload_file, delete_file_from_url


class MockUploadFile:
    def __init__(self, filename):
        self.filename = filename

    def save(self, path):
        with open(path, "w", encoding="utf-8") as f:
            f.write(f"MockFile {self.filename}")


def test_create_upload_file_returns_file_url():
    upload = MockUploadFile("upload_test.txt")
    name, url = create_upload_file(upload)

    try:
        assert name == "upload_test.txt"
        # URL 始终使用 /file/<文件名>，在 Windows 上也必须是正斜杠
        assert url == "/file/upload_test.txt"
        assert os.path.isfile(os.path.join(FILE_FOLDER, "upload_test.txt"))
    finally:
        delete_file_from_url(url)


def test_create_download_file_returns_file_url():
    downloaded = os.path.join(FILE_FOLDER, "download_test.txt")
    with patch("app.tools.file.download", return_value=downloaded):
        url = create_download_file("https://example.com/download_test.txt")

    assert url == "/file/download_test.txt"


def test_delete_file_from_url():
    upload = MockUploadFile("delete_test.txt")
    _, url = create_upload_file(upload)
    disk_path = os.path.join(FILE_FOLDER, "delete_test.txt")
    assert os.path.isfile(disk_path)

    assert delete_file_from_url(url) is True
    assert not os.path.exists(disk_path)

    # 文件不存在时视为删除成功
    assert delete_file_from_url(url) is True


def test_delete_file_from_url_with_file_name():
    # 文件名为 file.txt 时 URL 为 /file/file.txt，不能把文件名里的 /file 也替换掉
    upload = MockUploadFile("file.txt")
    _, url = create_upload_file(upload)
    disk_path = os.path.join(FILE_FOLDER, "file.txt")
    assert url == "/file/file.txt"
    assert os.path.isfile(disk_path)

    assert delete_file_from_url(url) is True
    assert not os.path.exists(disk_path)
