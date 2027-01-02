"""Exhaustive EN i18n coverage tests across ALL possible regime states & dynamic summaries.

Prevents daily market regime flips (e.g., Line B switching to CROSS_LAYER_DIVERGENCE
or Line C flipping to positive B200 rental GM) from ever leaking CJK text in ?lang=en.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
NODE_BIN = shutil.which("node")
CJK_RE = re.compile(r"[\u4e00-\u9fff\u3000-\u303f\uff00-\uffef]")

ALL_POSSIBLE_STATES = [
    # Line A
    "紧缺高位·约束转移",
    "全面加速·量价齐升",
    "环节分化·观察传导",
    "信号分化·观察确认",
    "周期减速·消化风险",
    "A 紧缺高位·约束转移",
    "A 全面加速·量价齐升",
    "A 环节分化·观察传导",
    "A 信号分化·观察确认",
    "A 周期减速·消化风险",
    # Line B
    "高烧紧缺·关注ROI",
    "紧缺扩张·良性循环",
    "跨层背离·观察期",
    "巨头硬烧·租金承压",
    "资本节流·周期降温",
    "B 高烧紧缺·关注ROI",
    "B 紧缺扩张·良性循环",
    "B 跨层背离·观察期",
    "B 巨头硬烧·租金承压",
    "B 资本节流·周期降温",
    # Line C (5 base + 3 v5_market overrides)
    "价格战失血·偏向硬件",
    "效率通缩·结构替代",
    "效率通缩·前沿反商品化分化",
    "算力挤压·价格筑底",
    "价值向应用迁移",
    "需求失速·全栈防御",
    "过渡观察·信号分化",
    "C 价格战失血·偏向硬件",
    "C 效率通缩·结构替代",
    "C 效率通缩·前沿反商品化分化",
    "C 算力挤压·价格筑底",
    "C 价值向应用迁移",
    "C 需求失速·全栈防御",
    "C 过渡观察·信号分化",
    # Active bottleneck tags
    "芯片与服务器库存消化承压",
    "园区电力并网偏紧",
    "园区电力并网偏紧 · 晶圆/测试毛利微降",
    "晶圆/测试环节毛利承压",
    "数据中心供电跟进慢于芯片交付",
    "芯片交付与供电均衡扩张",
    # Dynamic Line B / Line C summaries across regime flips
    "4主力卡有卡率中位 (H100–B300) 为 61.8%（趋缓），但四大云厂过去 12 个月资本开支已占经营现金流 90.9%、扣租赁后的真实自由现金流率压缩至 +2.65%，且开支指引开始分化（2 家上调 / 1 家下调）（注：H200 挂牌与实成交方向背离）。",
    "4主力卡有卡率中位 (H100–B300) 为 48.2%（偏紧），但四大云厂过去 12 个月资本开支已占经营现金流 90.9%、扣租赁后的真实自由现金流率压缩至 +2.65%，且开支指引开始分化（2 家上调 / 1 家下调）。",
    "近 90 天 B200 算力成交价跌 -3.6%，对比美国三大闭源模型成交价（-12.6%，比值 1.10 倍）；头部开源模型按需租卡流量加权已翻正（B200 +0.9%（仅 1/3 个独立模型家族盈利，对应 3/5 款））；近 90 天基础模型 API 调价 48 涨 / 48 降，价格出现筑底迹象。",
    "近 90 天 B200 算力成交价涨 +5.2%，对比美国三大闭源模型成交价（-18.0%，比值 1.28 倍）；头部开源模型按需租卡流量加权仍承压（B200 -12.4%（仅 0/3 个独立模型家族盈利，对应 0/5 款）），倒逼大厂自建 B300；近 90 天基础模型 API 调价 30 涨 / 60 降，降价广度仍占主导。",
]


def test_public_stances_have_pure_ascii_state_en():
    for fname in ("line_a.json", "line_b.json", "line_c.json"):
        st = json.loads((ROOT / "public" / "data" / fname).read_text(encoding="utf-8"))["stance"]
        assert st.get("stateEn"), f"{fname} stance missing native stateEn"
        assert not CJK_RE.search(st["stateEn"]), f"{fname} stateEn leaked CJK: {st['stateEn']}"


def test_i18n_covers_every_possible_regime_state_and_summary():
    if not NODE_BIN:
        pytest.skip("node runtime not installed")
    script = f"""
    const fs = require('fs');
    const vm = require('vm');
    const code = fs.readFileSync('web/i18n.js', 'utf8');
    const sandbox = {{
      window: {{ location: {{ search: '?lang=en' }} }},
      document: {{ documentElement: {{ setAttribute() {{}} }} }},
      localStorage: {{ getItem: () => 'en', setItem: () => {{}} }},
      URLSearchParams,
    }};
    sandbox.globalThis = sandbox;
    vm.runInNewContext(code, sandbox);
    if (sandbox.window.MonitorI18n.getLang() !== 'en') {{
      throw new Error('Expected lang=en in sandbox, got ' + sandbox.window.MonitorI18n.getLang());
    }}
    const tr = sandbox.window.MonitorI18n.tr;
    const samples = {json.dumps(ALL_POSSIBLE_STATES, ensure_ascii=False)};
    const out = samples.map(s => ({{ src: s, en: tr(s) }}));
    console.log(JSON.stringify(out));
    """
    proc = subprocess.run([NODE_BIN, "-e", script], cwd=str(ROOT), capture_output=True, text=True, timeout=15)
    assert proc.returncode == 0, f"node failed: {proc.stderr}"
    rows = json.loads(proc.stdout)
    leaks = [r for r in rows if CJK_RE.search(r["en"])]
    assert not leaks, f"CJK leaks found in EN translations:\n" + json.dumps(leaks, ensure_ascii=False, indent=2)
