"""
跨引擎人格分裂作战室 —— 参赛系统主程序。

主题：同一个品牌，在不同 AI 引擎眼里是完全不同的存在。
真实数据已验证：ChatGPT 在 Perplexity 76% 缺席，在 Gemini 仅 21%。

三个 feature：
  ① 分裂地图：按引擎(platform) × 话题(topic) 算缺席率矩阵
  ② 诊断+解药：对最分裂的格子，LLM 诊断为什么 + 生成"因引擎而异"的补救内容
  ③ 质量校验 guardrail + 导出给 dashboard

跑法：
  OPENAI_API_KEY=sk-... python -m engine.aeo_warroom profound_raw_data.json \
      --brand ChatGPT --aliases "chatgpt,gpt,openai" --top-gaps 60 --provider openai

输出 warroom_results.json。
"""
from __future__ import annotations
import argparse, collections, json, re, sys, time
from engine.llm import LLMConfig, Result, Task, run_batch_sync


# ----------------------------- 读数据（适配真实 schema） -----------------------------
def load_answers(path):
    d = json.load(open(path, encoding="utf-8"))
    if isinstance(d, dict):
        for k in ("data", "answers", "results", "rows"):
            if isinstance(d.get(k), list):
                return d[k]
        return [d]
    return d


def is_absent(ans, aliases):
    """真实数据：mentions 是逗号分隔字符串；mentioned? 是 yes/no。返回 (是否缺席, rank)。"""
    flag = str(ans.get("mentioned?", "")).strip().lower()
    text = str(ans.get("normalized_mentions") or ans.get("mentions") or "").lower()
    present = (flag == "yes") or any(a in text for a in aliases)
    rank = None
    if present:
        try:
            rank = int(ans.get("position")) if ans.get("position") else None
        except (ValueError, TypeError):
            rank = None
    return (not present), rank


def competitors(ans, aliases, n=4):
    text = ans.get("normalized_mentions") or ans.get("mentions") or ""
    out = []
    for name in [x.strip() for x in str(text).split(",") if x.strip()]:
        if not any(a in name.lower() for a in aliases):
            out.append(name)
        if len(out) >= n:
            break
    return out


# ----------------------------- ① 分裂地图（纯统计，不调 API） -----------------------------
def split_map(answers, aliases):
    cell = collections.defaultdict(lambda: [0, 0])      # (platform, topic) -> [total, absent]
    by_platform = collections.defaultdict(lambda: [0, 0])
    by_topic = collections.defaultdict(lambda: [0, 0])
    src_when_absent = collections.Counter()
    comp_when_absent = collections.Counter()
    gaps = []
    for a in answers:
        plat = a.get("platform", "?")
        topic = a.get("topic", "?")
        absent, _ = is_absent(a, aliases)
        cell[(plat, topic)][0] += 1
        by_platform[plat][0] += 1
        by_topic[topic][0] += 1
        if absent:
            cell[(plat, topic)][1] += 1
            by_platform[plat][1] += 1
            by_topic[topic][1] += 1
            gaps.append(a)
            for c in competitors(a, aliases):
                comp_when_absent[c] += 1
    return cell, by_platform, by_topic, comp_when_absent, gaps


def rate(pair):
    t, ab = pair
    return ab / t if t else 0


# ----------------------------- ② 诊断 + 因引擎而异的解药（并发 LLM） -----------------------------
DIAGNOSE_SYSTEM = (
    "你是 AEO（答案引擎优化）战略专家。给你一条真实 AI 答案，目标品牌在其中【缺席】。"
    "关键：不同 AI 引擎性格不同（Perplexity 偏爱结构化、强来源引用；Gemini 偏综合概述；"
    "Google AI Overviews 偏简洁直答），所以解药必须【针对该引擎的特点】定制。\n"
    "\n重要:所有字段值必须全部用英文输出,不要出现任何中文。"
    "严格只输出 JSON，键如下：\n"
    '{"why_absent":"为什么这个引擎在这个话题没推荐该品牌（一句）",'
    '"who_won":"被推荐的竞品及原因",'
    '"engine_trait":"这个引擎的内容偏好特点（一句）",'
    '"remedy":"一段为这个引擎量身定制、可直接发布的补救内容（3-5句，符合该引擎偏好）"}'
)


def build_task(ans, brand, aliases):
    plat = ans.get("platform", "?")
    topic = ans.get("topic", "?")
    comps = competitors(ans, aliases)
    user = (
        f"目标品牌：{brand}（在这条答案里缺席）\n"
        f"AI 引擎：{plat}\n话题：{topic}\n"
        f"用户问题：{ans.get('prompt','')}\n"
        f"被推荐的竞品：{', '.join(comps) if comps else '无'}\n\n"
        f"AI 答案全文：\n{(ans.get('response') or '')[:2400]}"
    )
    return Task(key=f"{plat}|{topic}|{ans.get('prompt','')[:60]}",
                system=DIAGNOSE_SYSTEM, user=user,
                meta={"platform": plat, "topic": topic,
                      "prompt": ans.get("prompt", ""), "competitors": comps})


# ----------------------------- ③ 质量校验 guardrail -----------------------------
def validate(r: Result):
    if not r.ok:
        return False, None, r.error
    raw = re.sub(r"^```json\s*|\s*```$", "", r.output.strip()).strip()
    try:
        obj = json.loads(raw)
    except Exception:
        m = re.search(r"\{.*\}", raw, re.S)
        if not m:
            return False, None, "非JSON"
        try:
            obj = json.loads(m.group(0))
        except Exception:
            return False, None, "JSON解析失败"
    need = ["why_absent", "who_won", "engine_trait", "remedy"]
    miss = [k for k in need if not str(obj.get(k, "")).strip()]
    if miss:
        return False, None, f"缺字段{miss}"
    if len(str(obj["remedy"])) < 40:      # 解药太短 = 低质量，过滤
        return False, None, "解药过短"
    return True, obj, ""


# ----------------------------- 主流程 -----------------------------
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("data")
    ap.add_argument("--brand", default="ChatGPT")
    ap.add_argument("--aliases", default="")
    ap.add_argument("--top-gaps", type=int, default=60, help="对分裂最严重的多少个缺口跑诊断+解药")
    ap.add_argument("--concurrency", type=int, default=20)
    ap.add_argument("--provider", default="openai", choices=["anthropic", "openai", "gemini"])
    ap.add_argument("--out", default="warroom_results.json")
    args = ap.parse_args()
    aliases = [s.strip().lower() for s in (args.aliases or args.brand).split(",") if s.strip()]

    t0 = time.time()
    print(f"① 读数据 {args.data}")
    answers = load_answers(args.data)
    print(f"   {len(answers)} 条答案，目标品牌：{args.brand}")

    print("② 构建跨引擎分裂地图（统计）…")
    cell, by_plat, by_topic, comp, gaps = split_map(answers, aliases)
    plats = sorted(by_plat, key=lambda p: -rate(by_plat[p]))
    print("   按引擎缺席率（你的'人格分裂'证据）：")
    for p in plats:
        print(f"     {p:26s} {rate(by_plat[p])*100:3.0f}% 缺席 ({by_plat[p][1]}/{by_plat[p][0]})")
    worst_p = plats[0]; best_p = plats[-1]
    headline = (f"{args.brand} 在 {worst_p} 缺席 {rate(by_plat[worst_p])*100:.0f}%，"
                f"在 {best_p} 仅 {rate(by_plat[best_p])*100:.0f}% —— 差 "
                f"{rate(by_plat[worst_p])/max(rate(by_plat[best_p]),0.01):.1f} 倍")
    print(f"   ★ HEADLINE: {headline}")

    # 选分裂最严重的格子（缺席率高且样本足够）来跑诊断
    ranked_cells = sorted(
        [(k, v) for k, v in cell.items() if v[0] >= 2],
        key=lambda kv: -rate(kv[1]))
    chosen = []
    for (plat, topic), _ in ranked_cells:
        for a in gaps:
            if a.get("platform") == plat and a.get("topic") == topic:
                chosen.append(a); break
        if len(chosen) >= args.top_gaps:
            break

    print(f"③ 对 {len(chosen)} 个最分裂的缺口并发诊断 + 生成因引擎而异的解药（{args.provider}）…")
    cfg = LLMConfig(provider=args.provider, max_concurrency=args.concurrency, max_tokens=700)
    tasks = [build_task(a, args.brand, aliases) for a in chosen]
    res = run_batch_sync(tasks, cfg, on_progress=lambda d, t: (sys.stdout.write(f"\r   {d}/{t}"), sys.stdout.flush()))
    print()

    print("④ 质量校验 guardrail…")
    clean, rej = [], 0
    for r in res:
        ok, obj, _ = validate(r)
        if ok:
            clean.append({**{k: r.meta[k] for k in ("platform", "topic", "prompt", "competitors")},
                          "diagnosis": obj, "latency_ms": r.latency_ms})
        else:
            rej += 1
    print(f"   通过 {len(clean)}，过滤 {rej}")

    elapsed = time.time() - t0
    payload = {
        "summary": {
            "brand": args.brand, "headline": headline,
            "total_answers": len(answers), "total_gaps": len(gaps),
            "diagnosed": len(clean), "rejected": rej,
            "elapsed_seconds": round(elapsed, 1), "provider": args.provider,
            "by_platform": {p: {"total": by_plat[p][0], "absent": by_plat[p][1],
                                "rate": round(rate(by_plat[p]) * 100)} for p in plats},
            "split_map": [{"platform": k[0], "topic": k[1], "total": v[0],
                           "absent": v[1], "rate": round(rate(v) * 100)}
                          for k, v in ranked_cells],
            "top_competitors": comp.most_common(10),
        },
        "results": clean,
    }
    json.dump(payload, open(args.out, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print(f"\n✅ 完成，用时 {elapsed:.0f}s，已写入 {args.out}")
    print(f"   ★ 你的开场数字：{headline}")


if __name__ == "__main__":
    main()
