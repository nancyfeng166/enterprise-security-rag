"""Streamlit UI：网络安全基线 RAG 检索问答系统"""
import json
import pickle
import re
import time as _time
from datetime import datetime
from pathlib import Path
import streamlit as st
from utils.embedder import Embedder
from utils.reranker import Reranker
from utils.retriever import HybridRetriever
from utils.generator import generate, generate_stream, generate_followups
from config import DEEPSEEK_API_KEY, RERANKER_MODEL
import config

HISTORY_FILE = Path(__file__).parent / "chat_history.json"


def load_history():
    """从文件加载聊天历史"""
    if HISTORY_FILE.exists():
        try:
            with open(HISTORY_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return []
    return []


def save_history(messages):
    """保存聊天历史到文件"""
    try:
        HISTORY_FILE.parent.mkdir(parents=True, exist_ok=True)
        with open(HISTORY_FILE, "w", encoding="utf-8") as f:
            json.dump(messages, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


@st.cache_resource
def load_system():
    embedder = Embedder()
    reranker = Reranker() if RERANKER_MODEL else None
    retriever = HybridRetriever(embedder=embedder, reranker=reranker)
    ok = retriever.load_all()
    # 预热嵌入模型（避免首次查询时延迟加载）
    _ = embedder.model
    return retriever, ok


# 安全领域重点关注词库
SECURITY_KEYWORDS = {
    "高危", "高风险", "严重", "危急",
    "必须", "严禁", "禁止", "不允许", "不得", "切勿",
    "漏洞", "风险", "威胁", "攻击",
    "关键", "重要", "核心",
    "审计", "日志", "监控", "告警",
    "加密", "密码", "认证", "授权", "权限",
    "安全配置", "基线", "合规",
    "默认", "缺省",
    "隔离", "防火墙", "边界",
    "备份", "恢复",
    "建议", "要求", "确保",
    "数据保护", "访问控制", "身份鉴别",
}


def highlight_text(text: str, query: str, max_len: int = 300) -> str:
    """在文本中高亮匹配关键词（查询词红色加粗，安全术语黄色高亮）"""
    import jieba

    _q_style = 'color:red;font-weight:bold'
    _s_style = 'background:#fff3cd;font-weight:bold;padding:0 1px;border-radius:2px'

    # HTML 转义
    escaped = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    # 截取
    truncated = escaped[:max_len] + ("..." if len(escaped) > max_len else "")

    if not query:
        return truncated

    # 1. 收集查询词（原句 + jieba 分词）
    query_terms = set()
    query_terms.add(query)
    for w in jieba.cut(query, cut_all=False):
        w = w.strip()
        if len(w) >= 2:
            query_terms.add(w)

    # 2. 合并并标记类型（查询词优先覆盖安全词）
    term_tag = {}  # term -> "query" or "security"
    for t in query_terms:
        term_tag[t] = "query"
    for t in SECURITY_KEYWORDS:
        if t not in term_tag and len(t) >= 2:
            term_tag[t] = "security"

    if not term_tag:
        return truncated

    # 3. 按长度降序排列（长词优先匹配，避免短词覆盖长词）
    sorted_terms = sorted(term_tag.keys(), key=len, reverse=True)
    pattern = "|".join(re.escape(t) for t in sorted_terms)

    # 4. 单次替换，根据类型应用不同样式
    def _replace(m):
        matched = m.group(0)
        tag = term_tag.get(matched, "query")
        if tag == "query":
            return f'<span style="{_q_style}">{matched}</span>'
        else:
            return f'<span style="{_s_style}">{matched}</span>'

    return re.sub(pattern, _replace, truncated, flags=re.IGNORECASE)


def highlight_security_terms(text: str) -> str:
    """在纯文本/轻 markdown 中高亮安全重点关注术语（黄色背景）"""
    _s_style = 'background:#fff3cd;font-weight:bold;padding:0 1px;border-radius:2px'
    terms = sorted(SECURITY_KEYWORDS, key=len, reverse=True)
    # 只替换不在 HTML 标签内的文本
    pattern = "|".join(re.escape(t) for t in terms)
    return re.sub(
        pattern,
        lambda m: f'<span style="{_s_style}">{m.group(0)}</span>',
        text,
    )


def _time_ago(ts):
    """将 ISO 时间戳转为中文相对时间"""
    if not ts:
        return ""
    try:
        dt = datetime.fromisoformat(ts)
        delta = datetime.now() - dt
        if delta.total_seconds() < 60:
            return "刚刚"
        if delta.total_seconds() < 3600:
            return f"{int(delta.total_seconds() // 60)}分钟前"
        if delta.total_seconds() < 7200:
            return "1小时前"
        if delta.total_seconds() < 86400:
            return f"{int(delta.total_seconds() // 3600)}小时前"
        if delta.days == 1:
            return "昨天"
        return f"{delta.days}天前"
    except Exception:
        return ""


# ========== 文档分类等级映射 ==========
CATEGORY_LEVEL = {
    "安全红线": ("🔴 红线", "触碰即追责，零容忍"),
    "法律法规": ("🟠 强制", "法律强制执行，违规承担法律责任"),
    "国家标准与等保": ("🟡 等保/国标", "合规要求，必须达标"),
    "安全配置基线": ("🟢 重要", "推荐严格执行，最佳实践"),
    "安全指南与防护": ("⚪ 参考", "参考建议，按需采纳"),
}

LEVEL_COLORS = {
    "红线": "#dc3545",
    "强制": "#e67e22",
    "等保/国标": "#d4a017",
    "重要": "#27ae60",
    "参考": "#7f8c8d",
}


def level_badge_html(cat_name: str) -> str:
    """生成等级徽章 HTML（彩色圆角标签）"""
    level, standard = CATEGORY_LEVEL.get(cat_name, ("⚪ 未分类", ""))
    color = LEVEL_COLORS.get(cat_name.split(" ")[-1] if " " in cat_name else "", "#7f8c8d")
    for k, v in LEVEL_COLORS.items():
        if k in level:
            color = v
            break
    return f'<span style="display:inline-block;background:{color};color:#fff;font-size:11px;font-weight:700;padding:1px 8px;border-radius:10px;line-height:1.6">{level}</span>'


def get_category_from_path(file_path: str) -> str:
    """从文件路径推导所属大类"""
    try:
        parts = Path(file_path).parts
        idx = parts.index("categorized")
        if idx + 1 < len(parts):
            return parts[idx + 1]
    except (ValueError, IndexError):
        pass
    return ""


# ========== 文档库相关 ==========
CATEGORY_ORDER = [
    "安全红线",
    "法律法规",
    "国家标准与等保",
    "安全配置基线",
    "安全指南与防护",
]


def get_hierarchy(base: Path):
    """扫描分类目录，返回 {大类: {子类: [文件]} | [文件]}"""
    result = {}
    for cat_dir in base.iterdir():
        if not cat_dir.is_dir():
            continue
        subs = sorted([d for d in cat_dir.iterdir() if d.is_dir()])
        if subs:
            cat_data = {}
            for sub in subs:
                files = sorted(
                    [f for f in sub.iterdir() if f.suffix.lower() in config.SUPPORTED_EXTENSIONS],
                    key=lambda x: x.name,
                )
                if files:
                    cat_data[sub.name] = files
            if cat_data:
                result[cat_dir.name] = cat_data
        else:
            files = sorted(
                [f for f in cat_dir.iterdir() if f.suffix.lower() in config.SUPPORTED_EXTENSIONS],
                key=lambda x: x.name,
            )
            if files:
                result[cat_dir.name] = files
    return result


def read_file_content(file_path: Path) -> str:
    """读取文件内容"""
    for enc in config.TEXT_ENCODINGS:
        try:
            with open(file_path, "r", encoding=enc) as f:
                return f.read()
        except UnicodeDecodeError:
            continue
    return f"[无法解码文件: {file_path.name}]"


def _render_overview():
    """渲染知识库概览卡片"""
    # 统计各分类文档数
    cat_counts = {}
    total_docs = 0
    for cat_name in CATEGORY_ORDER:
        cat_path = config.CATEGORIZED_DIR / cat_name
        if not cat_path.exists():
            continue
        count = 0
        for ext in config.SUPPORTED_EXTENSIONS:
            count += len(list(cat_path.rglob(f"*{ext}")))
        if count > 0:
            cat_counts[cat_name] = count
            total_docs += count

    total_cats = len(cat_counts)
    total_chunks = 0
    pkl_path = config.FAISS_DIR / "index.pkl"
    if pkl_path.exists():
        try:
            with open(pkl_path, "rb") as f:
                total_chunks = len(pickle.load(f))
        except Exception:
            pass

    index_path = config.FAISS_DIR / "index.faiss"
    mtime_str = "未知"
    if index_path.exists():
        try:
            mtime_str = datetime.fromtimestamp(index_path.stat().st_mtime).strftime("%Y-%m-%d %H:%M")
        except Exception:
            pass

    # 顶部总览卡
    st.subheader("📊 知识库概览")
    col1, col2, col3, col4 = st.columns(4)
    col1.metric("📂 分类数", f"{total_cats} 类")
    col2.metric("📄 文档数", f"{total_docs} 篇")
    col3.metric("🧩 文本块", f"{total_chunks} 块")
    col4.metric("🕒 更新", mtime_str)

    st.divider()

    # 各分类详情卡片
    st.subheader("📁 分类详情")
    cols = st.columns(3)
    for i, (cat_name, count) in enumerate(cat_counts.items()):
        level, standard = CATEGORY_LEVEL.get(cat_name, ("⚪ 未分类", ""))
        badge = level_badge_html(cat_name)
        with cols[i % 3]:
            st.markdown(
                f'<div style="border:1px solid var(--cbd);border-radius:10px;padding:12px 16px;margin-bottom:12px;background:var(--calt)">'
                f'<div style="font-size:15px;font-weight:600;margin-bottom:6px">{cat_name}</div>'
                f'{badge}'
                f'<div style="margin-top:8px;font-size:13px;color:var(--txt2)">📄 {count} 篇文档</div>'
                f'<div style="font-size:12px;color:var(--txt3);margin-top:4px">{standard}</div>'
                f'</div>',
                unsafe_allow_html=True,
            )

    st.info("💡 输入问题开始查询，或切换到「文档库」浏览全部文档", icon="💡")


def search_documents(keyword: str) -> dict:
    """在 CATEGORIZED_DIR 中全文搜索关键词，返回 {分类: {子类/文档: [(行号, 行内容), ...]}}"""
    import jieba

    result = {}
    if not keyword.strip():
        return result

    for cat_dir in config.CATEGORIZED_DIR.iterdir():
        if not cat_dir.is_dir():
            continue
        cat_name = cat_dir.name
        cat_result = {}
        for ext in config.SUPPORTED_EXTENSIONS:
            for fp in cat_dir.rglob(f"*{ext}"):
                if not fp.is_file():
                    continue
                try:
                    text = fp.read_text(encoding="utf-8", errors="replace")
                except Exception:
                    continue
                lines = text.split("\n")
                matches = []
                for i, line in enumerate(lines):
                    if keyword in line:
                        start = max(0, i - 1)
                        end = min(len(lines), i + 2)
                        context = lines[start:end]
                        matches.append({
                            "line_num": i + 1,
                            "context": "\n".join(context),
                        })
                if matches:
                    # 用子目录名作为 key
                    rel = fp.relative_to(cat_dir)
                    doc_key = str(rel.parent / rel.stem) if rel.parent.name != cat_name else rel.stem
                    cat_result[doc_key] = {"file": fp, "matches": matches}
        if cat_result:
            result[cat_name] = cat_result
    return result


def display_sources(query: str, results: list, msg_idx: int = 0):
    with st.expander("📚 查看参考来源", expanded=False):
        for idx, r in enumerate(results):
            score = r.get("final_score", 0)
            source = r.get("source", "未知")
            chapter = r.get("chapter", "")
            text = r.get("text", "")
            file_path = r.get("file_path", "")
            color = "green" if score > 0.6 else "orange" if score > 0.3 else "red"
            score_pct = min(score * 100, 100)

            # 从路径推导等级
            cat = get_category_from_path(file_path)
            level, standard = CATEGORY_LEVEL.get(cat, ("⚪ 未分类", ""))
            badge = level_badge_html(cat) if cat else ""

            if file_path:
                col1, col2 = st.columns([3, 7])
                with col1:
                    is_viewing = st.session_state.get("viewing_doc") == file_path
                    btn_label = (f"📄 {source}")[:28] + "…" if len(source) > 28 else f"📄 {source}"
                    if st.button(
                        btn_label,
                        key=f"src_{file_path}_{idx}_{msg_idx}",
                        type="primary" if is_viewing else "secondary",
                        help=f"查看完整文档: {file_path}",
                        use_container_width=True,
                    ):
                        st.session_state.viewing_doc = file_path
                        st.session_state.viewing_cat = cat
                        st.session_state.tab = "docs"
                        st.rerun()
                with col2:
                    st.markdown(
                        f'{badge} <span style="color:var(--txt2);font-size:12px">{standard}</span>  {chapter}',
                        unsafe_allow_html=True,
                    )
            else:
                st.markdown(
                    f"**📄 {source}** {badge} <span style='color:var(--txt2);font-size:12px'>{standard}</span>  {chapter}  ",
                    help=f"匹配度: {score:.1%}",
                    unsafe_allow_html=True,
                )

            st.markdown(
                f'<div style="background:var(--sbd);border-radius:4px;height:6px;width:200px">'
                f'<div style="background:{color};width:{score_pct}%;height:6px;border-radius:4px"></div></div>',
                unsafe_allow_html=True,
            )
            st.markdown(
                highlight_text(text, query),
                unsafe_allow_html=True,
            )
            st.divider()


def _render_doc_button(f: Path, cat_name: str, standard: str = ""):
    """在侧边栏文档分类中渲染文档选中按钮"""
    is_active = st.session_state.get("viewing_doc") == str(f)
    level, _ = CATEGORY_LEVEL.get(cat_name, ("", ""))
    if st.button(
        f"{f.name} {level}".strip(),
        key=f"doc_{f}",
        type="primary" if is_active else "secondary",
        use_container_width=True,
    ):
        st.session_state.viewing_doc = str(f)
        st.session_state.viewing_cat = cat_name
        st.rerun()


def main():
    st.set_page_config(
        page_title="企业安全规范文档库",
        page_icon="🛡",
        layout="wide",
    )

    BG, TXT, TXT2, TXT3 = "#ffffff", "#1a1a2e", "#555555", "#888888"
    SBG, SBD = "#f7f9fc", "#e8ecf0"
    CARD, CBD, CALT = "#ffffff", "#e8ecf0", "#fafbfc"
    IBG, IBD = "#fafbfc", "#e0e0e0"
    SCB, G2 = "#c0c0c0", "#2e86c1"

    st.markdown(
        f"""
        <style>
        :root {{
            --bg: {BG};
            --txt: {TXT};
            --txt2: {TXT2};
            --txt3: {TXT3};
            --sbg: {SBG};
            --sbd: {SBD};
            --card: {CARD};
            --cbd: {CBD};
            --calt: {CALT};
            --ibg: {IBG};
            --ibd: {IBD};
            --scb: {SCB};
        }}
        html, body, .stApp, section[data-testid="stSidebar"] {{
            background-color: var(--bg) !important;
            color: var(--txt) !important;
        }}
        /* 全局字号压缩 */
        .stMarkdown, .stChat, .stChatMessage, .stTextInput, .stButton, .stSelectbox,
        .stSlider, .stRadio, .stCheckbox,
        div[data-testid="stChatInput"], section[data-testid="stSidebar"] .stTitle {{
            font-size: 13px !important;
        }}
        h1, h2, h3 {{ color: var(--txt) !important; margin: 0 0 0.2rem 0 !important; }}
        h1 {{ font-size: 1.2rem !important; }}
        h2 {{ font-size: 1.05rem !important; }}
        h3 {{ font-size: 0.95rem !important; }}
        p, li, .stMarkdown {{ color: var(--txt) !important; margin: 0 !important; }}
        .st-caption, .stCaption p {{ color: var(--txt2) !important; font-size: 12px !important; }}

        /* 主内容区 padding 压缩 */
        .block-container {{
            padding-top: 1rem !important;
            padding-bottom: 1rem !important;
            max-width: 100% !important;
        }}
        section[data-testid="stAppScrollToBottomContainer"] {{
            min-width: 0 !important;
        }}
        section[data-testid="stAppScrollToBottomContainer"] > div:first-child > div:first-child {{
            padding-bottom: 5rem !important;
        }}
        section[data-testid="stAppScrollToBottomContainer"] > div:first-child {{
            padding-top: 5rem !important;
        }}

        /* 顶部极简分隔线 */
        .stMain > div:first-child {{
            border-top: 2px solid var(--sbd) !important;
        }}

        /* 聊天消息 — 智能客服风格：右边问，左边答 */
        .stChatMessage {{
            border-radius: 10px !important;
            padding: 6px 16px !important;
            margin: 4px 0 !important;
            border: none !important;
            background: transparent !important;
            box-shadow: none !important;
            width: auto !important;
            max-width: 80% !important;
        }}
        .stChatMessage:has([data-testid="stChatMessageAvatarUser"]) {{
            background: #c8e6c9 !important;
            border: 1px solid #a5d6a7 !important;
            margin-left: auto !important;
        }}
        .stChatMessage:has([data-testid="stChatMessageAvatarUser"]) div[data-testid="stChatMessageContent"] {{
            flex-direction: row-reverse !important;
        }}
        .stChatMessage:has([data-testid="stChatMessageAvatarAssistant"]) {{
            background: #e3f2fd !important;
            border: 1px solid #bbdefb !important;
            margin-right: auto !important;
        }}
        .stChatMessage .stMarkdown,
        .stChatMessage .stMarkdown p {{
            color: var(--txt) !important;
        }}
        .stChatMessage p {{ margin: 0.4rem 0 !important; line-height: 1.6 !important; }}
        /* 聊天气泡内图片/代码块 */
        .stChatMessage pre {{
            border-radius: 6px !important;
            font-size: 12px !important;
        }}
        /* 输入框底部条 */
        div[data-testid="stChatInput"] {{
            position: fixed !important; bottom: 12px !important;
            left: 17rem !important; right: 0 !important;
            background: var(--ibg) !important;
            padding: 0.5rem 1rem !important; z-index: 100 !important;
            border-top: 1px solid var(--ibd) !important;
        }}
        div[data-testid="stChatInput"] textarea {{
            min-height: 80px !important;
            max-height: 200px !important;
            border-radius: 8px !important;
            padding: 8px 12px !important;
            font-size: 14px !important;
            line-height: 1.5 !important;
        }}
        @media (max-width: 992px) {{ div[data-testid="stChatInput"] {{ left: 16rem !important; }} }}
        @media (max-width: 576px) {{ div[data-testid="stChatInput"] {{ left: 0 !important; }} }}

        /* 侧边栏紧凑 */
        section[data-testid="stSidebar"] {{
            background: var(--sbg) !important;
            border-right: 1px solid var(--sbd) !important;
            width: 17rem !important; min-width: 17rem !important; max-width: 17rem !important;
        }}
        section[data-testid="stSidebar"] .stTitle {{
            padding-top: 0.3rem !important;
        }}
        section[data-testid="stSidebar"] div[data-testid="stSidebarContent"] {{
            display: flex !important;
            flex-direction: column !important;
        }}
        section[data-testid="stSidebar"] .stButton button {{
            font-size: 13px !important;
            padding: 0.35rem 0.6rem !important;
            text-align: left !important;
        }}
        div.sidebar-spacer {{
            flex: 1;
            min-height: 0.5rem;
        }}
        div.docs-group {{
            border: 1px solid var(--sbd);
            border-radius: 6px;
            padding: 0.15rem 0.25rem 0.25rem 0.25rem;
            margin-bottom: 0.3rem;
            background: var(--sbg);
        }}
        div.docs-group .stButton button {{
            font-size: 13px !important;
            padding: 0.3rem 0.5rem !important;
            text-align: left !important;
            border-radius: 4px !important;
        }}

        /* 滚动条细 */
        ::-webkit-scrollbar {{ width: 4px !important; }}
        ::-webkit-scrollbar-thumb {{ background: var(--scb) !important; border-radius: 2px !important; }}

        /* 分隔线更紧凑 */
        hr {{ margin: 0.3rem 0 !important; border-color: var(--sbd) !important; }}

        /* 按钮通用 */
        .stButton button {{
            background: var(--card) !important; color: var(--txt) !important;
            border: 1px solid var(--cbd) !important;
            font-size: 12px !important; padding: 0.2rem 0.6rem !important;
        }}
        .stButton button[kind="primary"] {{
            background: var(--g2) !important; color: #fff !important; border: none !important;
        }}

        /* 输入框 */
        div[data-testid="stTextInput"] input, div[data-testid="stNumberInput"] input {{
            background: var(--ibg) !important; color: var(--txt) !important;
            border-color: var(--ibd) !important; font-size: 13px !important;
        }}

        /* Status widget */
        div[data-testid="stStatusWidget"] {{ font-size: 12px !important; }}
        div[data-testid="stStatusWidget"] p {{ margin: 0 !important; }}

        /* Expander 紧凑 */
        div[data-testid="stExpander"] details {{
            background: var(--card) !important; border-color: var(--cbd) !important;
        }}
        div[data-testid="stExpander"] summary {{
            font-size: 13px !important; padding: 0.2rem 0.5rem !important;
        }}

        /* Metric */
        div[data-testid="stMetric"] {{
            background: var(--card) !important; border: 1px solid var(--cbd) !important;
            border-radius: 6px !important; padding: 0.4rem 0.8rem !important;
        }}

        /* Alert */
        .stAlert {{
            background: var(--calt) !important; color: var(--txt) !important;
            border-color: var(--cbd) !important; padding: 0.4rem 0.8rem !important;
        }}

        /* Slider */
        div[data-testid="stSlider"] div[role="slider"] {{ background: var(--g2) !important; }}

        /* Divider in st.markdown */
        .stMarkdown hr {{ border-color: var(--sbd) !important; margin: 0.2rem 0 !important; }}

        /* 状态标签行距 */
        .stStatusWidget span {{ line-height: 1.3 !important; }}

        /* 固定顶部栏（position:fixed 不受祖先 overflow 影响） */
        .fixed-top-bar {{
            position: fixed !important;
            top: 0 !important;
            left: 17rem !important;
            right: 0 !important;
            z-index: 999999 !important;
            background: var(--bg) !important;
            padding: 10px 16px !important;
            border-bottom: 1px solid var(--sbd);
        }}
        .fixed-top-bar h1,
        .fixed-top-bar h2 {{
            margin: 0 !important;
            line-height: 1.4 !important;
        }}

        /* 居中欢迎区 */
        .chat-welcome {{
            display: flex !important;
            flex-direction: column !important;
            align-items: center !important;
            justify-content: center !important;
            text-align: center !important;
            min-height: 55vh !important;
            padding: 2rem !important;
        }}
        .chat-welcome h2 {{
            font-size: 1.5rem !important;
            margin-bottom: 0.5rem !important;
        }}
        .chat-welcome p {{
            color: var(--txt2) !important;
            font-size: 14px !important;
            margin: 0.3rem 0 !important;
        }}

        /* 固定搜索框（利用 :has() 选择相邻 stElementContainer 内的 stTextInput） */
        div[data-testid="stElementContainer"]:has(.fixed-top-bar)
        + div[data-testid="stElementContainer"]
        div[data-testid="stTextInput"] {{
            position: fixed !important;
            top: 44px !important;
            left: 17rem !important;
            right: 0 !important;
            z-index: 999998 !important;
            background: var(--bg) !important;
            padding: 4px 16px 8px !important;
        }}
        @media (max-width: 992px) {{
            .fixed-top-bar {{ left: 16rem !important; }}
            div[data-testid="stElementContainer"]:has(.fixed-top-bar)
            + div[data-testid="stElementContainer"]
            div[data-testid="stTextInput"] {{ left: 16rem !important; }}
        }}
        @media (max-width: 576px) {{
            .fixed-top-bar {{ left: 0 !important; }}
            div[data-testid="stElementContainer"]:has(.fixed-top-bar)
            + div[data-testid="stElementContainer"]
            div[data-testid="stTextInput"] {{ left: 0 !important; }}
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )

    # 初始化 session 状态
    if "messages" not in st.session_state:
        st.session_state.messages = load_history()
    if "system_ready" not in st.session_state:
        st.session_state.system_ready = False
    if "tab" not in st.session_state:
        st.session_state.tab = "chat"
    if "show_chat" not in st.session_state:
        st.session_state.show_chat = False
    if "docs_open" not in st.session_state:
        st.session_state.docs_open = False
    if "display_from" not in st.session_state:
        st.session_state.display_from = len(st.session_state.messages)
    if "settings" not in st.session_state:
        st.session_state.settings = {
            "api_key": config.DEEPSEEK_API_KEY,
            "model": config.DEEPSEEK_MODEL,
            "temperature": config.DEEPSEEK_TEMPERATURE,
            "max_tokens": config.DEEPSEEK_MAX_TOKENS,
            "top_k_retrieve": config.TOP_K_RETRIEVE,
            "top_k_rerank": config.TOP_K_RERANK,
            "score_threshold": config.SCORE_THRESHOLD,
            "reranker_model": config.RERANKER_MODEL,
        }

    # ========== 侧边栏 ==========
    with st.sidebar:
        st.title("🛡️ 企业安全规范")
        st.markdown("RAG 检索 + DeepSeek 问答")
        st.divider()

        # 垂直导航
        is_chat = st.session_state.get("tab", "chat") == "chat"
        if st.button("💬 对话框", use_container_width=True, type="primary" if is_chat else "secondary"):
            st.session_state.tab = "chat"
            st.rerun()

        # ===== 文档库（按钮 + 条件渲染，避免 expander 嵌套） =====
        is_docs_open = st.session_state.get("docs_open", False)
        st.markdown('<div class="docs-group">', unsafe_allow_html=True)
        if st.button("📖 文档库 ▼" if is_docs_open else "📖 文档库 ▶", use_container_width=True, type="primary" if is_docs_open else "secondary"):
            st.session_state.docs_open = not is_docs_open
            st.rerun()
        if is_docs_open:
            hierarchy = get_hierarchy(config.CATEGORIZED_DIR)
            if not hierarchy:
                st.caption("暂无文档分类")
            else:
                for cat_name in CATEGORY_ORDER:
                    if cat_name not in hierarchy:
                        continue
                    level, standard = CATEGORY_LEVEL.get(cat_name, ("", ""))
                    cat_data = hierarchy[cat_name]

                    if isinstance(cat_data, dict):
                        count = sum(len(v) for v in cat_data.values())
                    else:
                        count = len(cat_data)

                    with st.expander(f"{cat_name} ({count})", expanded=False):
                        st.markdown(
                            f'{level_badge_html(cat_name)} <span style="color:var(--txt2);font-size:13px">{standard}</span>',
                            unsafe_allow_html=True,
                        )
                        if isinstance(cat_data, dict):
                            for sub_name, files in cat_data.items():
                                st.markdown(f'<div style="font-size:12px;font-weight:600;color:var(--txt2);margin:4px 0 2px 8px">📁 {sub_name}</div>', unsafe_allow_html=True)
                                for idx, f in enumerate(files, 1):
                                    num = "①" if idx == 1 else "②" if idx == 2 else "③" if idx == 3 else "④" if idx == 4 else "⑤" if idx == 5 else str(idx)
                                    level, _ = CATEGORY_LEVEL.get(cat_name, ("", ""))
                                    is_active = st.session_state.get("viewing_doc") == str(f)
                                    if st.button(f"{num} {f.name}", key=f"doc_{f}", type="primary" if is_active else "secondary", use_container_width=True):
                                        st.session_state.tab = "docs"
                                        st.session_state.viewing_doc = str(f)
                                        st.session_state.viewing_cat = cat_name
                                        st.rerun()
                        else:
                            for idx, f in enumerate(cat_data, 1):
                                num = "①" if idx == 1 else "②" if idx == 2 else "③" if idx == 3 else "④" if idx == 4 else "⑤" if idx == 5 else str(idx)
                                level, _ = CATEGORY_LEVEL.get(cat_name, ("", ""))
                                is_active = st.session_state.get("viewing_doc") == str(f)
                                if st.button(f"{num} {f.name}", key=f"doc_{f}", type="primary" if is_active else "secondary", use_container_width=True):
                                    st.session_state.tab = "docs"
                                    st.session_state.viewing_doc = str(f)
                                    st.session_state.viewing_cat = cat_name
                                    st.rerun()
        st.markdown('</div>', unsafe_allow_html=True)

        st.divider()

        # ===== 历史问题（始终可见） =====
        with st.expander("📋 历史问题", expanded=True):
            questions = [m for m in st.session_state.messages if m["role"] == "user"]
            total = len(questions)
            if questions:
                show_all = st.session_state.get("show_all_history", False)
                display_qs = list(reversed(questions))
                max_show = total if show_all else min(5, total)
                for d in range(max_show):
                    m = display_qs[d]
                    q = m["content"]
                    label = q[:24] + "…" if len(q) > 24 else q
                    ts = _time_ago(m.get("time", ""))
                    prefix = f"{ts} " if ts else ""
                    orig_idx = total - 1 - d
                    if st.button(f"{prefix}{label}", key=f"hist_{orig_idx}", help=q, use_container_width=True):
                        st.session_state.show_chat = True
                        st.session_state.display_from = 0
                        st.session_state.scroll_to = orig_idx
                        st.rerun()
                if total > 5:
                    if show_all:
                        if st.button("🔼 收起", use_container_width=True):
                            st.session_state.show_all_history = False
                            st.rerun()
                    else:
                        if st.button(f"🔽 查看更多 ({total - 5} 条)", use_container_width=True):
                            st.session_state.show_all_history = True
                            st.rerun()
                if st.button("🗑️ 清空历史", use_container_width=True):
                    st.session_state.messages = []
                    save_history([])
                    st.rerun()
            else:
                st.caption("暂无历史问题")

        # 弹性空间，将设置推到底部
        st.markdown('<div class="sidebar-spacer"></div>', unsafe_allow_html=True)

        # ===== 设置（底部） =====
        is_settings = st.session_state.get("tab") == "settings"
        if st.button("⚙️ 设置", use_container_width=True, type="primary" if is_settings else "secondary"):
            st.session_state.tab = "settings"
            st.rerun()

        current_tab = st.session_state.get("tab", "chat")

        # ===== 设置编辑控件（仅在设置 tab 激活时显示） =====
        if current_tab == "settings":
            st.subheader("⚙️ 运行时设置")
            st.caption("修改后立即生效，无需重启")

            settings = st.session_state.settings
            settings["api_key"] = st.text_input("DeepSeek API Key", value=settings["api_key"], type="password", help="用于调用 DeepSeek 大模型")
            settings["model"] = st.text_input("模型名称", value=settings["model"], help="如 deepseek-chat, deepseek-reasoner")
            settings["temperature"] = st.slider("Temperature", 0.0, 1.0, settings["temperature"], 0.1, help="越高回答越有创造性")
            settings["max_tokens"] = st.number_input("最大 Token 数", 128, 8192, settings["max_tokens"], 128, help="单次生成的最大长度")

            st.divider()
            st.caption("检索参数")
            settings["top_k_retrieve"] = st.number_input("Top-K 检索", 5, 50, settings["top_k_retrieve"], 1, help="BM25/FAISS 各自返回的候选数")
            settings["top_k_rerank"] = st.number_input("Top-K 精排", 1, 20, settings["top_k_rerank"], 1, help="最终保留的结果数")
            settings["score_threshold"] = st.number_input("分数阈值", 0.0, 1.0, settings["score_threshold"], 0.01, help="低于此分数的结果将被过滤")
            settings["reranker_model"] = st.text_input("Reranker 模型", value=settings["reranker_model"], help="留空=禁用，如 BAAI/bge-reranker-v2-m3")

            if st.button("🔄 恢复默认", use_container_width=True):
                del st.session_state.settings
                st.rerun()

        # 底部
        st.markdown("---")

    # ========== 主界面 ==========
    current_tab = st.session_state.get("tab", "chat")

    # ---------- 对话 Tab ----------
    if current_tab == "chat":
        st.markdown(
            '<div class="fixed-top-bar"><h1>💬 对话</h1></div>',
            unsafe_allow_html=True,
        )

        # 加载检索系统
        if not st.session_state.system_ready:
            status_placeholder = st.empty()
            with status_placeholder.container():
                st.info("⏳ 正在加载检索系统（首次加载需下载模型，约 1-2 分钟）...")
                progress_bar = st.progress(0, text="初始化嵌入模型...")

            try:
                progress_bar.progress(30, text="加载嵌入模型和索引...")
                retriever, ok = load_system()
                progress_bar.progress(100, text="就绪!")

                if ok:
                    st.session_state.retriever = retriever
                    st.session_state.system_ready = True
                    status_placeholder.success("✅ 检索系统加载完成！")
                else:
                    status_placeholder.error("检索系统加载失败，请先运行 ingest.py 摄取文档")
                    st.info("运行: `python ingest.py --dir data/sample`")
                    return
            except Exception as e:
                status_placeholder.error(f"加载失败: {e}")
                st.exception(e)
                return

        # show_chat=False → 居中欢迎，True → 显示对话
        if st.session_state.show_chat:
            scroll_target = st.session_state.pop("scroll_to", None)
            display_msgs = st.session_state.messages[st.session_state.display_from:]

            for idx, msg in enumerate(display_msgs):
                orig_idx = st.session_state.display_from + idx
                if msg["role"] == "user":
                    anchor = f'<div id="q-{orig_idx // 2}"></div>'
                    with st.chat_message("user", avatar="🧑‍💻"):
                        st.markdown(anchor + msg["content"], unsafe_allow_html=True)
                else:
                    with st.chat_message("assistant", avatar="🧠"):
                        st.markdown(highlight_security_terms(msg["content"]), unsafe_allow_html=True)
                        if msg.get("process"):
                            with st.status("⚙️ 查询流程", expanded=False, state="complete"):
                                for step in msg["process"]:
                                    st.markdown(step)
                        if "sources" in msg and msg["sources"]:
                            prev_query = st.session_state.messages[orig_idx - 1]["content"] if orig_idx > 0 else ""
                            display_sources(prev_query, msg["sources"], orig_idx)
                        if msg.get("followups"):
                            st.divider()
                            st.markdown("**💡 追问建议**")
                            cols = st.columns(len(msg["followups"]))
                            for i, q in enumerate(msg["followups"]):
                                if cols[i].button(q, key=f"fu_{orig_idx}_{i}", use_container_width=True):
                                    st.session_state.messages.append({"role": "user", "content": q, "time": _time.strftime("%Y-%m-%dT%H:%M:%S")})
                                    st.session_state.pending_query = q
                                    save_history(st.session_state.messages)
                                    st.rerun()

            if scroll_target is not None:
                st.components.v1.html(
                    f"""
                    <div id="scroll-helper"></div>
                    <script>
                    var el = window.parent.document.getElementById('q-{scroll_target}');
                    if (el) el.scrollIntoView({{behavior:'smooth', block:'start'}});
                    </script>
                    """,
                    height=1,
                )

        else:
            st.markdown(
                '<div class="chat-welcome">'
                '<h2>🛡️ 企业安全规范文档库</h2>'
                '<p>在左侧选择历史问题，或直接输入问题开始咨询</p>'
                '</div>',
                unsafe_allow_html=True,
            )

        # 处理待执行的查询（用户消息已由上方渲染循环展示）
        if st.session_state.get("pending_query"):
            prompt = st.session_state.pending_query
            st.session_state.pending_query = ""

            history = [
                {"role": m["role"], "content": m["content"]}
                for m in st.session_state.messages[:-1]
            ]

            # 聊天框内 status widget（替代 typing dots + 侧边栏步骤输出）
            chat_status = st.status("🔍 检索中...", expanded=True, state="running")
            process_steps = []

            chat_status.write("⚪ ① 查询处理...")
            result = st.session_state.retriever.retrieve_with_details(prompt, history)
            results = result["results"]
            details = result.get("details", {})
            stps = details.get("steps", {})
            qr = stps.get("query_rewrite", {})

            if qr.get("changed"):
                step = f"✅ ① 查询处理: `{qr['rewritten']}` (改写自 `{qr['original']}`)"
            else:
                step = f"✅ ① 查询处理: `{qr.get('original', prompt)}`"
            process_steps.append(step)
            chat_status.write(step)

            bm = stps.get("bm25", {})
            step = f"✅ ② BM25 检索: {bm.get('count', 0)} 条 ({bm.get('time', '?')}s)"
            process_steps.append(step)
            chat_status.write(step)
            _time.sleep(0.05)

            fs = stps.get("faiss", {})
            step = f"✅ ③ FAISS 检索: {fs.get('count', 0)} 条 ({fs.get('time', '?')}s)"
            process_steps.append(step)
            chat_status.write(step)
            _time.sleep(0.05)

            fu = stps.get("fusion", {})
            step = f"✅ ④ RRF 融合: {fu.get('method', '融合')} → {fu.get('before_count', 0)} 条"
            process_steps.append(step)
            chat_status.write(step)
            _time.sleep(0.05)

            rr = stps.get("reranker", {})
            if rr.get("enabled"):
                step = f"✅ ⑤ Reranker 精排: ({rr.get('time', '?')}s)"
            else:
                step = "⏭️ ⑤ Reranker 精排: 未启用 (模型未配置)"
            process_steps.append(step)
            chat_status.write(step)
            _time.sleep(0.05)

            fl = stps.get("filter", {})
            step = f"✅ ⑥ 阈值过滤: 保留 Top-{fl.get('candidates', 0)}, 阈值={fl.get('threshold', '?')}"
            process_steps.append(step)
            chat_status.write(step)

            if not results:
                step = f"❌ 结果: {details.get('reason', '未找到相关信息')}"
                process_steps.append(step)
                chat_status.write(step)
                chat_status.update(label="❌ 未找到匹配结果", state="error", expanded=True)
                with st.chat_message("assistant", avatar="🧠"):
                    st.markdown("未找到相关安全基线信息。")
                st.session_state.messages.append({
                    "role": "assistant",
                    "content": "未找到相关安全基线信息。",
                    "sources": [],
                    "process": process_steps,
                    "query": prompt,
                    "time": _time.strftime("%Y-%m-%dT%H:%M:%S"),
                })
                save_history(st.session_state.messages)
            else:
                chat_status.update(label="⏳ DeepSeek 生成中...", state="running")
                settings = st.session_state.settings
                api_key = settings["api_key"]
                ds_time = 0

                with st.chat_message("assistant", avatar="🧠"):
                    placeholder = st.empty()
                    full_response = ""

                    if api_key:
                        t0 = _time.time()
                        for chunk in generate_stream(prompt, results, history, api_key, settings):
                            full_response += chunk
                            placeholder.markdown(highlight_security_terms(full_response), unsafe_allow_html=True)
                        ds_time = round(_time.time() - t0, 2)
                    else:
                        full_response = "未配置 DeepSeek API Key，仅展示检索到的原文。"
                        placeholder.markdown(full_response, unsafe_allow_html=True)

                    total = stps.get("total", 0)
                    process_steps.append(f"✅ ⑦ DeepSeek 生成: {ds_time}s")
                    process_steps.append(f"✅ 总耗时: {total + ds_time:.2f}s")
                    chat_status.markdown("\n".join(process_steps[-2:]))
                    chat_status.update(label=f"✅ 完成 ({total + ds_time:.2f}s)", state="complete", expanded=False)

                    display_sources(prompt, results, len(st.session_state.messages))

                    followups = []
                    if api_key and full_response and not full_response.startswith("未配置"):
                        followups = generate_followups(prompt, full_response, api_key, settings) or []

                st.session_state.messages.append({
                    "role": "assistant",
                    "content": full_response,
                    "sources": results,
                    "process": process_steps,
                    "query": prompt,
                    "time": _time.strftime("%Y-%m-%dT%H:%M:%S"),
                    "followups": followups,
                })
                save_history(st.session_state.messages)

            st.rerun()

        # 输入
        prompt = st.chat_input("请输入企业安全规范相关问题...")

        if prompt:
            if not st.session_state.show_chat:
                st.session_state.show_chat = True
                st.session_state.display_from = len(st.session_state.messages)
            st.session_state.messages.append({"role": "user", "content": prompt, "time": _time.strftime("%Y-%m-%dT%H:%M:%S")})
            st.session_state.pending_query = prompt
            save_history(st.session_state.messages)
            st.rerun()

    # ---------- 文档库 Tab ----------
    elif current_tab == "docs":
        # 固定顶部：标题 + 搜索框
        st.markdown(
            '<div class="fixed-top-bar"><h2 style="margin:0">📖 文档查看</h2></div>',
            unsafe_allow_html=True,
        )
        search_q = st.text_input("🔍 搜索文档内容", key="doc_search", placeholder="输入关键词搜索全部文档...", label_visibility="collapsed")

        view_path = st.session_state.get("viewing_doc")
        if view_path and Path(view_path).exists():
            content = read_file_content(Path(view_path))
            fp = Path(view_path)
            cat = get_category_from_path(str(fp))
            level, standard = CATEGORY_LEVEL.get(cat, ("⚪ 未分类", ""))
            badge = level_badge_html(cat) if cat else ""
            # 固定文档分类 + 文档名
            st.markdown(
                f'<div style="padding:4px 0;font-size:13px">'
                f'{badge} <strong>📄 {fp.name}</strong>'
                f'&nbsp;&nbsp;<span style="color:var(--txt2)">{standard}</span>'
                f'&nbsp;&nbsp;<span style="color:var(--txt3);font-size:12px">'
                f'{fp.parent.name}/{fp.name} | {fp.stat().st_size:,} bytes</span>'
                f'</div>',
                unsafe_allow_html=True,
            )
            st.markdown(content)
        elif search_q:
            # 显示搜索结果
            st.caption(f'搜索 "{search_q}" 的结果')
            results = search_documents(search_q)
            if not results:
                st.info(f'未找到包含 "{search_q}" 的文档')
            else:
                for cat_name in CATEGORY_ORDER:
                    if cat_name not in results:
                        continue
                    cat_data = results[cat_name]
                    cat_badge = level_badge_html(cat_name) if cat_name in CATEGORY_LEVEL else ""
                    with st.expander(f"{cat_name} ({len(cat_data)} 篇)", expanded=True):
                        st.markdown(cat_badge, unsafe_allow_html=True)
                        for doc_key, doc_info in cat_data.items():
                            st.markdown(f"**📄 {doc_key}.md**")
                            for m in doc_info["matches"][:3]:  # 每篇最多展示 3 段匹配
                                highlighted = highlight_text(m["context"], search_q, max_len=500)
                                st.markdown(
                                    f'<div style="background:var(--calt);border-radius:4px;padding:6px 10px;margin:4px 0;font-size:12px;border-left:3px solid var(--cbd)">'
                                    f'{highlighted}</div>',
                                    unsafe_allow_html=True,
                                )
                            if len(doc_info["matches"]) > 3:
                                st.caption(f"... 还有 {len(doc_info['matches']) - 3} 处匹配")
                        st.divider()
        else:
            st.subheader("📖 文档概览")
            st.info("👈 从左侧选择一个文档查看原文")

    # ---------- 设置 Tab ----------
    else:
        st.title("⚙️ 运行时设置")
        st.caption("所有修改立即生效，无需重启应用")
        st.divider()

        settings = st.session_state.settings

        col1, col2 = st.columns(2)
        with col1:
            st.subheader("🤖 DeepSeek 配置")
            st.markdown(f"**API Key:** {'已配置' if settings['api_key'] else '未配置'}")
            st.markdown(f"**模型:** `{settings['model']}`")
            st.markdown(f"**Temperature:** `{settings['temperature']}`")
            st.markdown(f"**Max Tokens:** `{settings['max_tokens']}`")
        with col2:
            st.subheader("🔍 检索参数")
            st.markdown(f"**Top-K 检索:** `{settings['top_k_retrieve']}`")
            st.markdown(f"**Top-K 精排:** `{settings['top_k_rerank']}`")
            st.markdown(f"**分数阈值:** `{settings['score_threshold']}`")
            st.markdown(f"**Reranker:** `{'已禁用' if not settings['reranker_model'] else settings['reranker_model']}`")

        st.divider()
        st.subheader("💡 提示")
        st.info(
            "- 侧边栏「⚙️ 设置」中可以实时修改以上参数\n"
            "- Temperature 越高回答越有创造性，越低越严谨\n"
            "- 启用 Reranker 需要输入 HuggingFace 模型名称（如 BAAI/bge-reranker-v2-m3）\n"
            "- 修改 API Key 后在此页面确认是否生效"
        )


if __name__ == "__main__":
    main()
