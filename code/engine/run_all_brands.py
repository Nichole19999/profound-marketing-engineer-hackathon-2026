"""
跑八个品牌 + 合并成一份 all_brands.json（前端一次加载，按钮切换）。

跑法（key 和命令同一行）：
    OPENAI_API_KEY=sk-... python -m engine.run_all_brands profound_raw_data.json --provider openai --top-gaps 50

注意：BRANDS 里的别名要和数据里 mentions 出现的写法对上（小写匹配）。
按需增删。跑一个品牌大概几十秒，八个约 5-8 分钟。
"""
from __future__ import annotations
import argparse, json, sys, time
from engine import aeo_warroom as W
from engine.llm import LLMConfig, run_batch_sync

# 品牌 -> 别名列表（小写）。按你数据里的真实写法调整。
BRANDS = {
    "ChatGPT":   ["chatgpt"],
    "OpenAI":    ["openai"],
    "Claude":    ["claude"],
    "Anthropic": ["anthropic"],
    "Gemini":    ["gemini"],
}


def run_one(answers, brand, aliases, provider, top_gaps, concurrency):
    cell, by_plat, by_topic, comp, gaps = W.split_map(answers, aliases)
    plats = sorted(by_plat, key=lambda p: -W.rate(by_plat[p]))
    if not plats:
        return None
    worst, best = plats[0], plats[-1]
    headline = (f"{brand} is absent in {W.rate(by_plat[worst])*100:.0f}% of {worst} answers, "
                f"but only {W.rate(by_plat[best])*100:.0f}% on {best}")
    ranked = sorted([(k, v) for k, v in cell.items() if v[0] >= 2], key=lambda kv: -W.rate(kv[1]))
    chosen = []
    for (p, t), _ in ranked:
        for a in gaps:
            if a.get("platform") == p and a.get("topic") == t:
                chosen.append(a); break
        if len(chosen) >= top_gaps: break
    cfg = LLMConfig(provider=provider, max_concurrency=concurrency, max_tokens=700)
    tasks = [W.build_task(a, brand, aliases) for a in chosen]
    res = run_batch_sync(tasks, cfg)
    clean = []
    for r in res:
        ok, obj, _ = W.validate(r)
        if ok:
            clean.append({**{k: r.meta[k] for k in ("platform","topic","prompt","competitors")},
                          "diagnosis": obj})
    return {
        "brand": brand, "headline": headline,
        "total_gaps": len(gaps), "diagnosed": len(clean),
        "by_platform": {p: {"total": by_plat[p][0], "absent": by_plat[p][1],
                            "rate": round(W.rate(by_plat[p])*100)} for p in plats},
        "split_map": [{"platform": k[0], "topic": k[1], "total": v[0],
                       "absent": v[1], "rate": round(W.rate(v)*100)} for k, v in ranked],
        "results": clean,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("data")
    ap.add_argument("--provider", default="openai")
    ap.add_argument("--top-gaps", type=int, default=50)
    ap.add_argument("--concurrency", type=int, default=20)
    ap.add_argument("--out", default="all_brands.json")
    args = ap.parse_args()

    answers = W.load_answers(args.data)
    print(f"读 {len(answers)} 条答案，开始跑 {len(BRANDS)} 个品牌…\n")
    out = {"total_answers": len(answers), "provider": args.provider, "brands": {}}
    t0 = time.time()
    for i, (brand, aliases) in enumerate(BRANDS.items(), 1):
        print(f"[{i}/{len(BRANDS)}] {brand} …", end=" ", flush=True)
        try:
            r = run_one(answers, brand, aliases, args.provider, args.top_gaps, args.concurrency)
            if r:
                out["brands"][brand] = r
                worst = max(r["by_platform"].items(), key=lambda x: x[1]["rate"])
                print(f"缺口{r['total_gaps']}, 诊断{r['diagnosed']}, 最差{worst[0]}={worst[1]['rate']}%")
            else:
                print("无数据，跳过")
        except Exception as e:
            print(f"出错跳过: {e}")
    json.dump(out, open(args.out, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print(f"\n✅ 八品牌完成，用时 {time.time()-t0:.0f}s，已写入 {args.out}")


if __name__ == "__main__":
    main()
