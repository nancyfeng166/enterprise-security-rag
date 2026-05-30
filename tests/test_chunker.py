"""分块器单元测试"""
import sys
sys.path.insert(0, "..")

from langchain_core.documents import Document
from utils.chunker import chunk_document


def test_basic_chunking():
    """测试基本分块功能"""
    doc = Document(
        page_content="# 标题一\n\n这是第一段内容。这是同一段内的另一句。\n\n## 子标题\n\n这是子标题下的内容。",
        metadata={"source": "test.md"},
    )
    chunks = chunk_document([doc])
    assert len(chunks) > 0, "应产生至少一个块"
    for c in chunks:
        assert "source" in c.metadata
        assert "chapter" in c.metadata
    print(f"基本分块测试通过: {len(chunks)} 块")


def test_chinese_boundary():
    """测试中文边界分割"""
    text = "第一句。第二句！第三句？第四句；第五句\n\n新段落。"
    doc = Document(page_content=text, metadata={"source": "boundary_test.md"})
    chunks = chunk_document([doc])
    assert len(chunks) > 0
    print(f"中文边界测试通过: {len(chunks)} 块")


def test_short_chunk_skip():
    """测试跳过过短块"""
    text = "# 标题\n\n短内容。\n\n"
    doc = Document(page_content=text, metadata={"source": "short_test.md"})
    chunks = chunk_document([doc])
    # 不应该产生过短块
    for c in chunks:
        assert len(c.page_content) >= 10, f"块内容过短: {c.page_content}"
    print(f"短块跳过测试通过")


if __name__ == "__main__":
    test_basic_chunking()
    test_chinese_boundary()
    test_short_chunk_skip()
    print("\n所有测试通过!")
