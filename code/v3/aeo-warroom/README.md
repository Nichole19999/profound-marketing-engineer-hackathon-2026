# 跨引擎人格分裂作战室 — 黑客松参赛系统

## 主题
同一个品牌，在不同 AI 引擎眼里是完全不同的存在。
真实数据验证：ChatGPT 在 Perplexity 76% 缺席，在 Gemini 仅 21% —— 差 3.6 倍。

## 开场（你自己的故事，最强）
"我会说中英日三种语言，发现自己说不同语言时性格不一样、别人对我的印象也不一样。
AI 也是这样——不同引擎抓取/信任习惯不同，同一个品牌在它们眼里是不同的存在。
Profound 给你一个总分；我揭示这个总分背后，你在每个引擎×每个话题的真实分裂地图。"

## 跑法（三个 JSON 放本文件夹，用 raw 那个）
```bash
pip install -r requirements.txt
OPENAI_API_KEY=sk-... python -m engine.aeo_warroom profound_raw_data.json \
    --brand ChatGPT --aliases "chatgpt,gpt,openai" --top-gaps 60 --provider openai
```
跑完生成 warroom_results.json，终端会打印 ★HEADLINE（你的开场数字）。
省钱：engine/llm.py 把 openai_model 改 gpt-4o-mini 先验证，冲质量再换回。
换品牌：--brand Claude --aliases "claude,anthropic"（同一份数据，即插即用）。

## 看 dashboard
```bash
cd frontend && cp ../warroom_results.json . && python -m http.server 8080
# 浏览器 http://localhost:8080，把 index.html 里 USE_MOCK 改 false
```
不接真实数据也能看：内置模拟数据展示热力图效果，练 demo 用。

## 系统三个 feature（对应评分表）
1. 分裂地图：按引擎×话题算缺席率热力图 —— Insight 30% + Scale 10%
2. 诊断+因引擎而异的解药：LLM 诊断为什么缺席 + 生成针对该引擎特点的可发布内容 —— Craft 20% + Impact 25%
3. 质量校验 guardrail：过滤不合格/过短的解药 —— Craft 满分锚点
+ dashboard 现场跑（Local hosting 提交）—— Demo 15%

## demo 4 分钟
1. (40s) 三语言开场 → 类比 AI 引擎人格不同
2. (110s) 甩热力图：76% vs 21% 一面墙红绿格；点开一个格子看"因引擎而异的解药"
3. (60s) KPI：拉平弱势引擎可见度/share of voice；可换任意品牌(即插即用)
4. (30s) 收尾 + "能集成成 Profound 的'引擎分裂警报'feature"

## 提交：选 Local hosting，现场跑。提前跑好存好 warroom_results.json 当安全网。

## 八品牌 + 切换按钮（新增）
跑全部品牌合并成一份：
```bash
OPENAI_API_KEY=sk-... python -m engine.run_all_brands profound_raw_data.json --provider openai --top-gaps 50
# 生成 all_brands.json
cp all_brands.json frontend/ && cd frontend && python -m http.server 8080
# index.html 里 USE_MOCK 改 false。前端顶部按钮一键切换 8 个品牌的分裂热力图。
```
engine/run_all_brands.py 里 BRANDS 的别名按你数据真实写法调整。
