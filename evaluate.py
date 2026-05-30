"""RAGAS 评估脚本：评估检索质量"""
import json
from utils.embedder import Embedder
from utils.reranker import Reranker
from utils.retriever import HybridRetriever

# 测试用例：期望检索到相关内容的查询
TEST_CASES = [
    {
        "query": "等保三级有哪些安全要求？",
        "relevant_sources": ["等级保护基本要求.md"],
    },
    {
        "query": "服务器密码策略要求是什么？",
        "relevant_sources": ["安全配置基线_服务器.md"],
    },
    {
        "query": "数据库审计日志如何配置？",
        "relevant_sources": ["数据库安全基线.md"],
    },
    {
        "query": "哪些行为属于网络安全红线？",
        "relevant_sources": ["网络安全红线.md"],
    },
    {
        "query": "远程连接数据库需要加密吗？",
        "relevant_sources": ["数据库安全基线.md"],
    },
    {
        "query": "等保三级对身份鉴别有什么增强要求？",
        "relevant_sources": ["等级保护基本要求.md"],
    },
]


def calc_context_precision(results, relevant_sources):
    """计算 context_precision：检索结果中相关文档的比例"""
    if not results:
        return 0.0
    relevant_count = 0
    for r in results:
        source = r.get("source", "")
        if any(rs in source for rs in relevant_sources):
            relevant_count += 1
    return relevant_count / len(results)


def calc_context_recall(results, relevant_sources):
    """计算 context_recall：相关文档是否被覆盖"""
    if not relevant_sources:
        return 0.0
    found = set()
    for r in results:
        source = r.get("source", "")
        for rs in relevant_sources:
            if rs in source:
                found.add(rs)
    return len(found) / len(relevant_sources)


def main():
    print("=" * 60)
    print("RAG 检索质量评估")
    print("=" * 60)

    print("\n加载检索系统...")
    embedder = Embedder()
    reranker = Reranker()
    retriever = HybridRetriever(embedder=embedder, reranker=reranker)
    if not retriever.load_all():
        print("请先运行 ingest.py 摄取文档")
        return

    all_precision = []
    all_recall = []
    results_detail = []

    for tc in TEST_CASES:
        query = tc["query"]
        relevant = tc["relevant_sources"]

        results = retriever.retrieve(query)
        precision = calc_context_precision(results, relevant)
        recall = calc_context_recall(results, relevant)

        all_precision.append(precision)
        all_recall.append(recall)

        detail = {
            "query": query,
            "precision": round(precision, 4),
            "recall": round(recall, 4),
            "result_count": len(results),
            "sources_found": list(set(r.get("source", "") for r in results)),
        }
        results_detail.append(detail)

        print(f"\n查询: {query}")
        print(f"  context_precision: {precision:.2%}")
        print(f"  context_recall:    {recall:.2%}")

    # 汇总
    avg_precision = sum(all_precision) / len(all_precision)
    avg_recall = sum(all_recall) / len(all_recall)

    print(f"\n{'='*60}")
    print(f"评估结果汇总")
    print(f"{'='*60}")
    print(f"平均 context_precision: {avg_precision:.2%}")
    print(f"平均 context_recall:    {avg_recall:.2%}")
    print(f"测试用例数: {len(TEST_CASES)}")
    print(f"{'='*60}")

    # 输出 JSON 报告
    report = {
        "avg_context_precision": avg_precision,
        "avg_context_recall": avg_recall,
        "test_cases": results_detail,
    }
    with open("evaluation_report.json", "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print("\n评估报告已保存到 evaluation_report.json")


if __name__ == "__main__":
    main()
