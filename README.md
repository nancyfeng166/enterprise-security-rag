# 企业安全规范文档库 — 网络安全基线 RAG 检索问答系统

[![Python 3.10](https://img.shields.io/badge/python-3.10-blue.svg)](https://www.python.org/downloads/release/python-3100/)
[![Streamlit](https://img.shields.io/badge/Streamlit-1.28.1-FF4B4B.svg)](https://streamlit.io/)
[![License](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)

基于 **RAG（检索增强生成）** 的企业内部安全合规智能知识库系统。将分散的网络安全政策文档（等级保护、安全基线、法律法规、安全指南等）结构化整合，支持自然语言问答、文档全文检索、知识库浏览三大核心能力。

---

## 功能特性

### 智能问答
- **RAG 流水线**：BM25 关键词检索 + FAISS 向量检索 → RRF 融合 → Reranker 精排（可选）→ DeepSeek 生成
- **7 步流程可视化**：实时展示从查询改写、检索、融合到生成的每一步状态与耗时
- **多轮对话**：基于规则的查询改写，支持上下文代词指代
- **追问建议**：基于已生成问答自动产生 2-3 个追问题
- **来源可追溯**：回答附带参考文档来源，支持一键跳转原文

### 文档管理
- **知识库概览**：分类数、文档数、文本块数、更新时间一目了然
- **5 级分类体系**：安全红线（🔴）→ 法律法规（🟠）→ 等保/国标（🟡）→ 安全配置基线（🟢）→ 安全指南/防护（⚪）
- **全文搜索**：跨文档关键词检索，上下文片段与高亮展示
- **文档内阅读**：Markdown/文本原文展示，含分类徽章与文件元数据

### 用户体验
- **紧凑界面**：全局 CSS 定制，聊天气泡左右分栏 + 分色标识
- **实时流式输出**：DeepSeek API 逐 token 打字机效果
- **安全术语高亮**：65+ 关键词自动黄色标记（高危、必须、严禁等）
- **历史回溯**：侧边栏历史问题快速回访

---

## 技术栈

| 层级 | 技术 | 用途 |
|------|------|------|
| 前端 | **Streamlit** 1.28.1 | Web 应用框架 |
| 嵌入 | **BAAI/bge-small-zh-v1.5** | 中文文本嵌入 (Dim=512) |
| 向量检索 | **FAISS** (IndexFlatIP) | 语义相似度检索 |
| 关键词检索 | **rank_bm25** + **jieba** | 中文分词 + 关键词匹配 |
| 融合排序 | **RRF** (K=60) | BM25 + FAISS 结果调和融合 |
| 精排 | **BGE-Reranker** (可选) | CrossEncoder 重排序 |
| 生成 | **DeepSeek API** | 大模型流式生成回答 |
| 文档解析 | **MarkItDown** (Microsoft) | 统一引擎支持 15+ 格式（PDF/DOCX/PPTX/XLSX/HTML/CSV/JSON/XML/EPUB/MD/TXT 等） |
| 分块 | **LangChain RecursiveCharacterTextSplitter** | 递归字符分块 |
| 评估 | **RAGAS** | 检索质量评估 (precision/recall) |

---

## 快速开始

### 环境准备

```bash
# 克隆仓库
git clone https://github.com/Nancyfeng166/enterprise-security-rag.git
cd enterprise-security-rag

# 创建 conda 环境（Python 3.10）
conda create -n myrag-py310 python=3.10
conda activate myrag-py310

# 安装依赖
pip install -r requirements.txt
```

### 配置 API Key

创建 `.env` 文件：

```env
DEEPSEEK_API_KEY=your_deepseek_api_key_here
```

### 文档索引构建

```bash
python ingest.py
# 或指定文档目录：
python ingest.py --dir data/raw
# 或从分类目录加载：
python ingest.py --dir data/categorized
```

### 启动应用

```bash
streamlit run app.py --server.port 8501
```

浏览器访问 `http://localhost:8501` 即可使用。

### 评估检索质量

```bash
python evaluate.py
# 评估结果保存到 evaluation_report.json
```

---

## 项目结构

```
enterprise-security-rag/
├── app.py                      # Streamlit 主应用
├── config.py                   # 集中配置
├── ingest.py                   # 文档摄取管线
├── query.py                    # CLI 测试工具
├── evaluate.py                 # RAGAS 评估脚本
├── 启动.bat                    # Windows 一键重启
│
├── data/
│   ├── raw/                    # 原始文档
│   └── categorized/            # 分类文档（5 大类）
│
├── utils/
│   ├── retriever.py            # HybridRetriever（BM25 + FAISS + RRF）
│   ├── embedder.py             # BGE 嵌入封装
│   ├── generator.py            # DeepSeek API 调用（流式/非流式）
│   ├── chunker.py              # 结构分块器
│   ├── doc_loader.py           # 文档加载器（MarkItDown 统一引擎, 15+ 格式）
│   ├── query_rewrite.py        # 多轮查询改写
│   ├── reranker.py             # Reranker 精排封装
│   └── text_utils.py           # 文本编码检测/清理
│
├── db/
│   ├── faiss_index/            # FAISS 向量索引
│   └── bm25_index/             # BM25 关键词索引
│
├── tests/                      # 测试
├── .env                        # 环境变量（不提交）
├── .gitignore
├── requirements.txt
└── chat_history.json           # 聊天历史记录
```

---

## 数据流

```
文档（PDF/DOCX/PPTX/XLSX/HTML/MD/TXT 等 15+ 格式）
    │
    ▼
ingest.py — 文档摄取
    │ doc_loader → chunker → embedder.encode()
    │                                              ┌──────────┐
    ▼                                              │          │
┌──────────┐     ┌──────────┐     RRF 融合         │ DeepSeek │
│  BM25    │     │  FAISS   │  ────────────────→   │   API    │
│ 索引     │     │  索引    │    阈值过滤           │ 流式生成  │
└──────────┘     └──────────┘                      │          │
    ▲                  ▲                            └──────────┘
    │     query        │                               │
    └──────┴───────────┘                               ▼
        用户输入 ──→ 查询改写 ──→ 并行检索 ──→ 回答 + 来源
```

---

## 文档分类等级

| 等级 | 标签 | 说明 |
|------|------|------|
| 🔴 红线 | 安全红线 | 触碰即追责，零容忍 |
| 🟠 强制 | 法律法规 | 法律强制执行，违规承担法律责任 |
| 🟡 等保/国标 | 国家标准与等保 | 合规要求，必须达标 |
| 🟢 重要 | 安全配置基线 | 推荐严格执行，最佳实践 |
| ⚪ 参考 | 安全指南与防护 | 参考建议，按需采纳 |

---

## 开发

```bash
# 运行测试
conda run -n myrag-py310 python -m pytest tests/ -v

# 重建索引（新增文档后）
conda run -n myrag-py310 python ingest.py

# 一键重启（Windows）
启动.bat
```

---

---

## 版本历史

### v1.1 (2026-05-30) — MarkItDown 统一文档预处理引擎

- **统一文档引擎**：集成 Microsoft MarkItDown（108K⭐）替换 PyPDFLoader、python-docx 等 5 个零散解析库，单引擎支持 15+ 格式（PDF、DOCX/DOC、PPTX/PPT、XLSX/XLS、HTML、CSV、JSON、XML、EPUB、MD、TXT 等）
- **代码精简**：文档加载器从 80 行缩减为 45 行，消除多库兼容性维护成本
- **Python 3.10 升级**：环境从 Python 3.8 迁移至 3.10，提升依赖兼容性与安全性
- **依赖简化**：`requirements.txt` 移除 pypdf、python-docx、langchain 全量包，替换为轻量 markitdown + langchain-core

### v1.0 (2026-05) — 初始发布

- RAG 流水线：BM25 + FAISS + RRF 融合 + DeepSeek 流式生成
- 5 级文档分类体系（红线/强制/等保/基线/参考）
- Streamlit 前端：智能问答、文档库浏览、设置面板
- 7 步流程可视化、多轮对话、追问建议
- 安全术语高亮、搜索关键词标记
- 聊天历史持久化

---

## 许可证

[MIT](LICENSE)

---

## 致谢

- [DeepSeek](https://deepseek.com/) — 大模型 API
- [BAAI/bge-small-zh-v1.5](https://huggingface.co/BAAI/bge-small-zh-v1.5) — 中文嵌入模型
- [Streamlit](https://streamlit.io/) — Web 应用框架
