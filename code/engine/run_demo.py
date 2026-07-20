"""
端到端示例：把 FAQ agent 的逻辑放大成"整站批量"版。

这正是你看过的那个 Profound FAQ agent 的"乘以 1000"版本：
  单个网页 → 一段 FAQ          （Profound builder 能做的）
  整个域名 → 几百段 FAQ + 大盘  （只有你的代码能做的 = inhuman scale）

运行：
    export ANTHROPIC_API_KEY=...      # 或 OPENAI_API_KEY
    python -m engine.run_demo https://www.anthropic.com --limit 50

产出 results.json，前端 dashboard 直接读它来展示。

⚠️ 比赛当天题目可能不同，但"找一个验证过的单次流程 → 用 run_batch 乘以 1000"
   这个套路通用。你改的只是 build_task() 里的 prompt。
"""

from __future__ import annotations

import argparse
import json
import sys
import time

from engine.llm import LLMConfig, Result, Task, run_batch_sync
from engine.scrape import Page, discover_urls, scrape_many

SYSTEM = (
    "你是 AEO（答案引擎优化）专家。给你一段网页正文，产出一组"
    "结构清晰、直接回答问题的 FAQ —— 这种格式最容易被 AI 答案引擎引用。"
    "每条 FAQ 用『问：…\\n答：…』格式，给 3-5 条。只输出 FAQ，不要前言。"
)


def build_task(page: Page) -> Task:
    """当天改题，主要就改这个函数里的 system / user prompt。"""
    user = f"网页标题：{page.title}\n\n网页正文：\n{page.text}"
    return Task(key=page.url, system=SYSTEM, user=user,
                meta={"title": page.title, "url": page.url})


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("domain", help="要处理的域名，如 https://www.anthropic.com")
    ap.add_argument("--limit", type=int, default=50, help="最多处理多少个页面")
    ap.add_argument("--concurrency", type=int, default=25)
    ap.add_argument("--provider", default="anthropic", choices=["anthropic", "openai", "gemini"])
    ap.add_argument("--out", default="results.json")
    args = ap.parse_args()

    t0 = time.time()
    print(f"① 发现 URL: {args.domain}")
    urls = discover_urls(args.domain, limit=args.limit)
    print(f"   找到 {len(urls)} 个 URL，取前 {args.limit}")
    urls = urls[: args.limit]

    print("② 并发抓取页面…")
    pages = [p for p in scrape_many(urls, max_concurrency=20) if p.ok and p.text]
    print(f"   成功抓取 {len(pages)} 页")

    print(f"③ 并发产出 AEO 内容（provider={args.provider}）…")
    concurrency = args.concurrency
    if args.provider == "gemini" and concurrency > 5:
        print(f"   [note] Gemini 免费层限流严格，已自动把并发从 {concurrency} 降到 5（避免狂撞 429）")
        concurrency = 5
    cfg = LLMConfig(provider=args.provider, max_concurrency=concurrency, max_tokens=900)
    tasks = [build_task(p) for p in pages]

    def progress(done: int, total: int) -> None:
        sys.stdout.write(f"\r   {done}/{total} 完成")
        sys.stdout.flush()

    results: list[Result] = run_batch_sync(tasks, cfg, on_progress=progress)
    print()

    ok = [r for r in results if r.ok]
    elapsed = time.time() - t0
    payload = {
        "summary": {
            "domain": args.domain,
            "pages_processed": len(results),
            "succeeded": len(ok),
            "failed": len(results) - len(ok),
            "elapsed_seconds": round(elapsed, 1),
            "provider": args.provider,
            # demo 时甩这个数字：人均手工每篇按 20 分钟算，等于省下多少人时
            "human_hours_equivalent": round(len(ok) * 20 / 60, 1),
        },
        "results": [
            {"url": r.key, "title": r.meta.get("title", ""), "ok": r.ok,
             "output": r.output, "error": r.error,
             "provider": r.provider, "latency_ms": r.latency_ms}
            for r in results
        ],
    }
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)

    s = payload["summary"]
    print(f"\n✅ 完成：{s['succeeded']}/{s['pages_processed']} 条，"
          f"用时 {s['elapsed_seconds']}s，"
          f"≈ 替代 {s['human_hours_equivalent']} 人时手工")
    print(f"   已写入 {args.out} —— 前端 dashboard 可直接读取展示")


if __name__ == "__main__":
    main()
