"""
多模型并发 LLM 引擎 —— 这是整个系统"跑出非人类规模"的发动机。

核心能力：
- 统一抽象层：默认 Claude，一行配置切到 OpenAI（或同时多模型并行）
- asyncio 并发池：一次性打几百上千个请求，但受 max_concurrency 控制不打爆
- 自动重试 + 指数退避：429/超时不让整个任务挂掉
- 进度回调：方便前端实时显示"已完成 X / 共 Y 条"

比赛当天你基本只改 PROMPT 和喂进来的输入列表，这个文件不用动。
"""

from __future__ import annotations

import asyncio
import os
import random
import time
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable, Literal

import httpx

Provider = Literal["anthropic", "openai", "gemini"]


# ----------------------------- 配置 -----------------------------

@dataclass
class LLMConfig:
    provider: Provider = "anthropic"          # 默认 Claude；改 "openai" / "gemini" 即切换
    anthropic_model: str = "claude-opus-4-8"  # 当天按需换型号
    openai_model: str = "gpt-5.4-mini"
    gemini_model: str = "gemini-2.0-flash"    # 免费层验证用；当天冲规模建议换付费 OpenAI/Claude
    # 同时在飞的请求数。注意：用 Gemini 免费层时务必调低到 2-5，否则会狂撞 429！
    max_concurrency: int = 25
    max_retries: int = 5
    request_timeout: float = 120.0
    temperature: float = 0.7
    max_tokens: int = 1024


# ----------------------------- 单次调用 -----------------------------

class LLMError(Exception):
    pass


async def _call_anthropic(client: httpx.AsyncClient, cfg: LLMConfig,
                          system: str, user: str) -> str:
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        raise LLMError("缺少环境变量 ANTHROPIC_API_KEY")
    resp = await client.post(
        "https://api.anthropic.com/v1/messages",
        headers={
            "x-api-key": key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        },
        json={
            "model": cfg.anthropic_model,
            "max_tokens": cfg.max_tokens,
            "temperature": cfg.temperature,
            "system": system,
            "messages": [{"role": "user", "content": user}],
        },
        timeout=cfg.request_timeout,
    )
    if resp.status_code != 200:
        raise LLMError(f"anthropic {resp.status_code}: {resp.text[:300]}")
    data = resp.json()
    return "".join(b.get("text", "") for b in data.get("content", []))


async def _call_openai(client: httpx.AsyncClient, cfg: LLMConfig,
                       system: str, user: str) -> str:
    key = os.environ.get("OPENAI_API_KEY")
    if not key:
        raise LLMError("缺少环境变量 OPENAI_API_KEY")
    resp = await client.post(
        "https://api.openai.com/v1/chat/completions",
        headers={"authorization": f"Bearer {key}", "content-type": "application/json"},
        json={
            "model": cfg.openai_model,
            "max_completion_tokens": cfg.max_tokens,
            "temperature": cfg.temperature,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        },
        timeout=cfg.request_timeout,
    )
    if resp.status_code != 200:
        raise LLMError(f"openai {resp.status_code}: {resp.text[:300]}")
    data = resp.json()
    return data["choices"][0]["message"]["content"]


async def _call_gemini(client: httpx.AsyncClient, cfg: LLMConfig,
                       system: str, user: str) -> str:
    key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
    if not key:
        raise LLMError("缺少环境变量 GEMINI_API_KEY")
    # Gemini 的格式跟另两家不同：system 走 system_instruction，key 走 query 参数
    url = (f"https://generativelanguage.googleapis.com/v1beta/"
           f"models/{cfg.gemini_model}:generateContent?key={key}")
    resp = await client.post(
        url,
        headers={"content-type": "application/json"},
        json={
            "system_instruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": user}]}],
            "generationConfig": {
                "temperature": cfg.temperature,
                "maxOutputTokens": cfg.max_tokens,
            },
        },
        timeout=cfg.request_timeout,
    )
    if resp.status_code != 200:
        raise LLMError(f"gemini {resp.status_code}: {resp.text[:300]}")
    data = resp.json()
    try:
        parts = data["candidates"][0]["content"]["parts"]
        return "".join(p.get("text", "") for p in parts)
    except (KeyError, IndexError):
        # 偶尔会因安全过滤等返回空 candidates，给出可读错误而非崩溃
        raise LLMError(f"gemini 无有效输出: {str(data)[:200]}")


async def _one_call_with_retry(client: httpx.AsyncClient, cfg: LLMConfig,
                               system: str, user: str,
                               provider: Provider | None = None) -> str:
    prov = provider or cfg.provider
    if prov == "anthropic":
        fn = _call_anthropic
    elif prov == "openai":
        fn = _call_openai
    else:
        fn = _call_gemini
    last_err: Exception | None = None
    for attempt in range(cfg.max_retries):
        try:
            return await fn(client, cfg, system, user)
        except Exception as e:  # noqa: BLE001 — 重试一切瞬时错误
            last_err = e
            # 指数退避 + 抖动，避免一起重试再次打爆
            await asyncio.sleep(min(2 ** attempt + random.random(), 30))
    raise LLMError(f"重试 {cfg.max_retries} 次仍失败: {last_err}")


# ----------------------------- 批量并发 -----------------------------

@dataclass
class Task:
    """一条待处理的输入。key 用于把结果对回原始项。"""
    key: str
    system: str
    user: str
    provider: Provider | None = None   # 指定则覆盖默认；用于"多模型并行"
    meta: dict[str, Any] = field(default_factory=dict)


@dataclass
class Result:
    key: str
    ok: bool
    output: str = ""
    error: str = ""
    provider: str = ""
    latency_ms: int = 0
    meta: dict[str, Any] = field(default_factory=dict)


async def run_batch(
    tasks: list[Task],
    cfg: LLMConfig | None = None,
    on_progress: Callable[[int, int], None] | None = None,
) -> list[Result]:
    """
    并发跑完一批任务，返回与输入一一对应的结果。
    这是你 demo 时那个"6 分钟处理 1000 条"的核心调用。
    """
    cfg = cfg or LLMConfig()
    sem = asyncio.Semaphore(cfg.max_concurrency)
    results: list[Result] = []
    done = 0
    total = len(tasks)
    lock = asyncio.Lock()

    async with httpx.AsyncClient() as client:

        async def worker(t: Task) -> Result:
            nonlocal done
            start = time.time()
            async with sem:
                try:
                    out = await _one_call_with_retry(client, cfg, t.system, t.user, t.provider)
                    r = Result(key=t.key, ok=True, output=out,
                               provider=t.provider or cfg.provider,
                               latency_ms=int((time.time() - start) * 1000),
                               meta=t.meta)
                except Exception as e:  # noqa: BLE001
                    r = Result(key=t.key, ok=False, error=str(e),
                               provider=t.provider or cfg.provider,
                               latency_ms=int((time.time() - start) * 1000),
                               meta=t.meta)
            async with lock:
                done += 1
                if on_progress:
                    on_progress(done, total)
            return r

        results = await asyncio.gather(*(worker(t) for t in tasks))

    return list(results)


def run_batch_sync(tasks: list[Task], cfg: LLMConfig | None = None,
                   on_progress: Callable[[int, int], None] | None = None) -> list[Result]:
    """同步入口，方便在普通脚本/Streamlit 里直接调。"""
    return asyncio.run(run_batch(tasks, cfg, on_progress))
