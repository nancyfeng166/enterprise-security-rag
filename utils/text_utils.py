"""中文文本工具：编码检测、清理、分割"""
import chardet
from config import TEXT_ENCODINGS


def detect_encoding(file_path: str) -> str:
    """检测文件编码，返回最可能的编码名称"""
    with open(file_path, "rb") as f:
        raw = f.read(8192)
    result = chardet.detect(raw)
    return result.get("encoding", "utf-8")


def read_text_with_fallback(file_path: str) -> str:
    """用编码回退链读取文本文件"""
    for enc in TEXT_ENCODINGS:
        try:
            with open(file_path, "r", encoding=enc) as f:
                return f.read()
        except (UnicodeDecodeError, UnicodeError):
            continue
    # 最后尝试用检测到的编码
    detected = detect_encoding(file_path)
    with open(file_path, "r", encoding=detected) as f:
        return f.read()


def clean_text(text: str) -> str:
    """清理文本：去除多余空白、控制字符"""
    import re
    text = re.sub(r"\r\n", "\n", text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()
