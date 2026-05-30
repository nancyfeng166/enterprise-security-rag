"""CLI 查询工具：混合检索 + DeepSeek 生成"""
import argparse
from utils.embedder import Embedder
from utils.reranker import Reranker
from utils.retriever import HybridRetriever
from utils.generator import generate
from config import DEEPSEEK_API_KEY, RERANKER_MODEL


def main():
    parser = argparse.ArgumentParser(description="网络安全基线知识库 CLI 查询")
    parser.add_argument("query", type=str, nargs="?", help="查询问题")
    parser.add_argument("--interactive", "-i", action="store_true", help="交互模式")
    parser.add_argument("--generate", "-g", action="store_true", help="启用 DeepSeek 生成回答")
    args = parser.parse_args()

    print("正在加载检索系统...")
    embedder = Embedder()
    reranker = Reranker() if RERANKER_MODEL else None
    retriever = HybridRetriever(embedder=embedder, reranker=reranker)
    if not retriever.load_all():
        print("请先运行 ingest.py 摄取文档")
        return

    if args.interactive:
        _interactive_mode(retriever, args.generate)
    elif args.query:
        _search(retriever, args.query, args.generate)
    else:
        parser.print_help()


def _search(retriever, query: str, use_generate: bool = False):
    """单次查询"""
    print(f"\n{'='*60}")
    print(f"查询: {query}")
    print(f"{'='*60}")

    results = retriever.retrieve(query)

    if not results:
        print(f"\n未找到相关安全基线信息（分数低于阈值）")
        return

    print(f"\n找到 {len(results)} 条相关记录\n")

    if use_generate:
        _print_generation(query, results)
    else:
        _print_results(results)


def _print_results(results):
    """打印检索结果"""
    for i, r in enumerate(results, 1):
        score = r.get("final_score", r.get("rrf_score", 0))
        source = r.get("source", "未知")
        chapter = r.get("chapter", "")
        text = r.get("text", "")[:200]

        print(f"--- 结果 {i} (匹配度: {score:.1%}) ---")
        print(f"  来源: {source}")
        if chapter:
            print(f"  章节: {chapter}")
        print(f"  内容: {text}...")
        print()


def _print_generation(query, results):
    """打印 DeepSeek 生成回答 + 来源"""
    answer = generate(query, results)
    print(f"\n--- DeepSeek 回答 ---\n")
    print(answer)
    print(f"\n--- 参考来源 ---\n")
    for i, r in enumerate(results, 1):
        source = r.get("source", "未知")
        chapter = r.get("chapter", "")
        score = r.get("final_score", r.get("rrf_score", 0))
        print(f"  [{i}] {source}  {chapter}  (匹配度: {score:.1%})")


def _interactive_mode(retriever, use_generate: bool = False):
    """交互式多轮查询"""
    print("\n进入交互模式（输入 'quit' 退出）\n")
    history = []

    while True:
        try:
            query = input("请输入问题: ").strip()
        except (EOFError, KeyboardInterrupt):
            break

        if not query or query.lower() in ("quit", "exit", "q"):
            break

        _search(retriever, query, use_generate)
        history.append({"role": "user", "content": query})


if __name__ == "__main__":
    main()
