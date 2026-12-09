"""生成用于联调的合成文献 JSON。"""

import argparse
import json
import random
from pathlib import Path


DEFAULT_SEED = 20261209
DEFAULT_OUTPUT = Path(__file__).resolve().parents[1] / "tests/fixtures/papers_30.json"

# 每个主题绑定研究方法、指标和正文解释，避免跨主题随机拼接。
TOPICS = (
    ("倒排索引", "信息检索", "词项索引", "逐篇扫描", "查询延迟",
     "按词反查包含该词项的文档，合并倒排表后核对命中集合"),
    ("TF-IDF", "信息检索", "相关性排序", "词频排序", "前十条结果的归一化折损累积增益",
     "根据词频和逆文档频率计算权重，以人工相关性标注评价排序"),
    ("同义词扩展", "信息检索", "查询扩展", "原词查询", "召回率和精确率",
     "以术语表补充查询词，并复核语义歧义造成的误召回"),
    ("队列", "数据结构", "先进先出", "定时扫描待处理列表", "任务等待时间",
     "用 FIFO 记录到达次序，并固定服务速率以隔离调度方式的影响"),
    ("重复检测", "文献管理", "内容哈希", "按文件名去重", "重复识别的精确率和召回率",
     "比较文件内容摘要，并分别核查同名异内容和异名同内容的记录"),
    ("关键词共现", "文献管理", "关联图", "共享一个关键词即连边", "人工复核的连边准确率",
     "依据共享关键词数确定边权，并检查过于常见的关键词对连边的影响"),
)

SCENARIOS = (
    "高校数字图书馆的期刊文献", "课程资料库的教学文档",
    "科研团队的项目报告", "学术会议资料库的会议论文", "机构知识库的技术简报",
)

AUTHOR_POOLS = (
    ("周砚宁", "陈知遥", "顾予安", "宋书桐", "沈明禾"),
    ("陆清和", "许若岑", "梁言川", "林佳宁", "何静远"),
    ("程思远", "叶闻溪", "苏嘉禾", "江言之", "唐知夏"),
)


def generate_papers(count: int, seed: int) -> list:
    rng = random.Random(seed)
    designs = [(topic, scenario) for topic in range(len(TOPICS)) for scenario in SCENARIOS]
    papers = []
    for index in range(count):
        position = index % len(designs)
        if position == 0:
            rng.shuffle(designs)
        topic, scenario = designs[position]
        method, domain, keyword, baseline, metric, procedure = TOPICS[topic]
        pool = AUTHOR_POOLS[topic // 2]
        year = rng.randint(2018, 2025)
        authors = rng.sample(pool, rng.randint(1, 3))
        title = f"{scenario}中的{method}评估"
        batch = index // len(designs) + 1
        if batch > 1:
            title += f"（第{batch}批复现实验）"
        papers.append({
            "paper_id": index + 1,
            "title": title,
            "authors": authors,
            "year": year,
            "keywords": [domain, method, keyword],
            "abstract": (
                f"面向{scenario}，本文在{domain}场景中评估{method}，重点考察{keyword}。"
                f"以{baseline}为基线，在相同输入上比较两种方案的{metric}。"
                "本文为合成测试文献，描述实验设计。"
            ),
            "source_name": f"mock_paper_{index + 1:05d}.json",
            "text_status": "ready",
            "file_url": None,
            "text_segments": [
                {"text": f"研究问题：{scenario}的{domain}任务中，如何用{method}处理{keyword}？",
                 "page": None},
                {"text": f"方法：采用{method}，{procedure}。以{baseline}为基线，两组采用相同输入。",
                 "page": None},
                {"text": f"评价：以{metric}为指标，按输入规模分组记录结果，并复核两组间的差异。",
                 "page": None},
            ],
        })
    return papers


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--count", type=int, default=30, help="生成条数")
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED, help="随机种子")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT, help="输出 JSON 路径")
    args = parser.parse_args()
    if args.count < 1:
        parser.error("--count 必须是正整数")

    papers = generate_papers(args.count, args.seed)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(papers, ensure_ascii=False, indent=2) + "\n"
    args.output.write_bytes(payload.encode("utf-8"))
    print(f"已生成 {len(papers)} 条模拟文献，种子 {args.seed}，输出 {args.output}")


if __name__ == "__main__":
    main()
