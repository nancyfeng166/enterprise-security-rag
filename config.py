"""集中配置：路径、模型、分块参数、检索参数"""
import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

# ==================== 路径 ====================
PROJECT_ROOT = Path(__file__).parent
DATA_DIR = PROJECT_ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
SAMPLE_DIR = DATA_DIR / "sample"
CATEGORIZED_DIR = DATA_DIR / "categorized"
DB_DIR = PROJECT_ROOT / "db"
FAISS_DIR = DB_DIR / "faiss_index"
BM25_DIR = DB_DIR / "bm25_index"

# ==================== 嵌入模型 ====================
EMBEDDING_MODEL = "BAAI/bge-small-zh-v1.5"
EMBEDDING_DIM = 512
EMBEDDING_DEVICE = "cpu"
BGE_QUERY_INSTRUCTION = "为这个句子生成表示以用于检索相关文章："

# ==================== Reranker 模型 ====================
RERANKER_MODEL = ""  # 设为空字符串可跳过重排序（BGE模型太大，下载慢）
RERANKER_DEVICE = "cpu"

# ==================== 分块参数 ====================
CHUNK_SIZE = 512
CHUNK_OVERLAP = 50
SEPARATORS = ["\n\n", "\n", "。", "；", "，", " ", ""]

# ==================== 检索参数 ====================
TOP_K_RETRIEVE = 20   # 混合检索取 Top-20
TOP_K_RERANK = 5      # Reranker 精排取 Top-5
SCORE_THRESHOLD = 0.01 # 最低分数阈值（RRF 分数范围 ~0.01-0.03）
RRF_K = 60            # RRF 融合常数

# ==================== 支持的文档格式（MarkItDown 驱动） ====================
SUPPORTED_EXTENSIONS = {
    ".pdf", ".txt", ".md",
    ".docx", ".doc",
    ".pptx", ".ppt",
    ".xlsx", ".xls",
    ".html", ".htm",
    ".csv", ".json", ".xml",
    ".epub",
}

# ==================== 中文编码回退链 ====================
TEXT_ENCODINGS = ["utf-8", "gbk", "gb18030", "big5"]

# ==================== DeepSeek API 配置 ====================
DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY", "")  # 在 .env 中设置 DEEPSEEK_API_KEY
DEEPSEEK_BASE_URL = "https://api.deepseek.com"
DEEPSEEK_MODEL = "deepseek-chat"
DEEPSEEK_TEMPERATURE = 0.3
DEEPSEEK_MAX_TOKENS = 2048

# ==================== 批处理 ====================
EMBED_BATCH_SIZE = 32
