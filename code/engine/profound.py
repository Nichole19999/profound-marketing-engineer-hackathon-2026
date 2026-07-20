"""
Profound API 客户端骨架 —— 你的"独家燃料"入口。

用你那个 "Hackathon 2026-06" API Key 拉 Profound 的 AEO 数据
（引用来源 / 情绪 / share of voice 等），别人当天造不出这种数据。

注意：下面的 endpoint 路径是【占位】。比赛前花 10 分钟做两件事确认真实路径：
  1. 平台 API Keys 页面右上角点 "API Docs"，看真实的 base_url 和路由
  2. 或打开浏览器开发者工具 Network 面板，在平台里点几下，
     直接抄它前端实际请求的 URL（最快、最准）
确认后把 _ENDPOINTS 里的路径改对即可，其余逻辑不用动。
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any

import httpx

# TODO(比赛当天): 用 API Docs 或浏览器 Network 面板确认真实值
PROFOUND_BASE_URL = "https://api.tryprofound.com"   # ← 占位，待确认
_ENDPOINTS = {
    "citations": "/v1/citations",                   # ← 占位，待确认
    "sentiment": "/v1/sentiment",                   # ← 占位
    "share_of_voice": "/v1/share-of-voice",         # ← 占位
    "prompts": "/v1/prompts",                       # ← 占位
}


@dataclass
class ProfoundClient:
    api_key: str = ""
    base_url: str = PROFOUND_BASE_URL

    def __post_init__(self) -> None:
        self.api_key = self.api_key or os.environ.get("PROFOUND_API_KEY", "")
        if not self.api_key:
            # 不直接抛错：没 key 时你仍可手动导出 CSV 当输入，系统照样跑
            print("[warn] 未提供 PROFOUND_API_KEY；可改用手动导出的数据。")

    def _get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        with httpx.Client() as c:
            resp = c.get(
                f"{self.base_url}{path}",
                headers={"Authorization": f"Bearer {self.api_key}"},
                params=params or {},
                timeout=60.0,
            )
            resp.raise_for_status()
            return resp.json()

    # --- 下面每个方法对应一类燃料；确认真实路径后即可用 ---

    def citations(self, **params: Any) -> Any:
        """AI 答案引用了哪些来源网站 —— AEO 最核心的数据。"""
        return self._get(_ENDPOINTS["citations"], params)

    def sentiment(self, **params: Any) -> Any:
        """AI 谈论品牌时的情绪。"""
        return self._get(_ENDPOINTS["sentiment"], params)

    def share_of_voice(self, **params: Any) -> Any:
        """你 vs 竞品在 AI 答案里的占比。"""
        return self._get(_ENDPOINTS["share_of_voice"], params)

    def prompts(self, **params: Any) -> Any:
        """平台追踪的提问集合 —— 可当作你批量任务的种子输入。"""
        return self._get(_ENDPOINTS["prompts"], params)


# 退路：没确认好 API 时，从手动导出的 CSV/JSON 读燃料
def load_fuel_from_file(path: str) -> list[dict[str, Any]]:
    import csv
    import json
    if path.endswith(".json"):
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, list) else [data]
    rows: list[dict[str, Any]] = []
    with open(path, encoding="utf-8") as f:
        for row in csv.DictReader(f):
            rows.append(dict(row))
    return rows
