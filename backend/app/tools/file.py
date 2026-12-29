import os
from os.path import join

from app.runtime import FILE_DIR
from app.tools.log import logger
from app.tools.web import download

FILE_FOLDER = str(FILE_DIR)
FILE_URL_PREFIX = "/file"

def _file_url(filename: str) -> str:
    """生成文件的访问地址，统一为 /file/<文件名>，不依赖操作系统的路径分隔符"""
    return f"{FILE_URL_PREFIX}/{filename}"

def _file_path(url: str) -> str:
    """将 /file/<文件名> 形式的访问地址转换为服务器上的文件路径"""
    return join(FILE_FOLDER, os.path.basename(url))

def create_upload_file(f):
    """将上传的文件保存到服务器"""
    path = join(FILE_FOLDER, f.filename)
    f.save(path)
    return f.filename, _file_url(f.filename)

def create_download_file(file_url: str) -> str:
    """从指定的URL下载文件到服务器"""
    path = download(file_url, FILE_FOLDER)
    return _file_url(os.path.basename(path))

def delete_file_from_url(url: str) -> bool:
    filename = _file_path(url)
    try:
        os.remove(filename)
        return True
    except FileNotFoundError:
        # 对于文件没有找到这种情况, 视为删除成功
        logger.warning(f"File Not Found: {filename}")
        return True
