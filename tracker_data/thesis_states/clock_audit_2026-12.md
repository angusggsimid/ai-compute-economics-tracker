# 时钟月度审计 | 2026-12

> 每次刷新覆盖更新当月文件；历史轨迹见 history/ 目录。

## Supply Price — Confirmed（intensifying）
- 状态依据：90D 跨层一致确认：B200、H100 家族涨幅 ≥15%（无成交/综合层反向背离，≥2 家族达标）；⚠ 跨层背离：H200 挂牌与成交方向相反，未计入确认
- 下一个证明点：订单簿深度已积累 109 有效日（60D 对半变化 +17.8%）；关注跨层背离是否收敛。
- 关键指标：`{"chartReadyPanels": 8, "looseningConfirmedFamilies": [], "intensifyingConfirmedFamilies": ["B200", "H100"], "divergentFamilies": ["H200"]}`
- 阻塞项：无

## Capacity & Utilization — Trend
- 状态依据：订单簿已积累 109 个有效日（≥10 达标，60D 深度变化 +17.8%）；未触发 ±25% 拐点阈值；最新 offers 378
- 下一个证明点：已满 109 有效日（当前 60D 对半变化 +17.8%）；需跨 60D 深度变化 ≥±25% 才触发 Inflection Watch。
- 关键指标：`{"depthValidDates": 109, "latestTotalOffers": 378, "depthGrowthPct": 17.79, "expandingFamilies": ["B300", "H200"], "shrinkingFamilies": ["MI300X"], "latestGpuCapacity": 10208, "providerSnapshotRows": 66239, "providersCovered": 49}`
- 阻塞项：无

## Demand & Unit Economics — Trend
- 状态依据：OpenRouter 用量 52 个完整周（已剔除抓取窗口起点的残周）达标（≥52）；但用量为公开 proxy——契约规定 proxy 不得升级 Inflection，封顶 Trend 属纪律而非保守
- 下一个证明点：受公开 proxy 封顶限制；继续跟踪 Ornn OTPI 成交 token 价与推理毛利空间。
- 关键指标：`{"completeWeeks": 52, "latestWeeklyTokens": 280136625669303.0, "recentPriceCutModels": 48, "recentPriceHikeModels": 48, "recentPriceNetBreadth": 0, "otpiLabsCovered": 4, "otpiLatestDate": "2026-12-29"}`
- 阻塞项：['proxy_ceiling_requires_official_usage_for_inflection']

## Commitment & Monetization — Inflection Watch（intensifying）
- 状态依据：活跃财年指引分化：上修 Alphabet、Meta，下调 Microsoft；单边 ≥2 家触发 Watch，但存在反向修订故暂不升级 Confirmed
- 下一个证明点：下一财报季更新 SEC 单季 actual 与活跃财年指引修订；关注指引分化是否收敛。
- 关键指标：`{"companiesCovered": 5, "companiesWith3ConsecutiveQuarters": 5, "maxConsecutiveQuarters": 11, "guidanceRevisedUp": ["Alphabet", "Meta"], "guidanceRevisedDown": ["Microsoft"], "mixedGuidance": true, "actualCapexQoQUp": ["Alphabet", "Amazon", "Meta", "Microsoft", "Oracle"], "actualCapexQoQDown": [], "h100ContractDirectio`
- 阻塞项：['mixed_guidance_revisions_block_confirmed']
