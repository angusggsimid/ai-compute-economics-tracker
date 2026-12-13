# 时钟月度审计 | 2026-12

> 每次刷新覆盖更新当月文件；历史轨迹见 history/ 目录。

## Supply Price — Confirmed（intensifying）
- 状态依据：90D 跨层一致确认：B200、H200 家族涨幅 ≥15%（无成交/综合层反向背离，≥2 家族达标）；⚠ 跨层背离：H100 挂牌与成交方向相反，未计入确认
- 下一个证明点：订单簿深度已积累 91 有效日（60D 对半变化 -1.9%）；关注跨层背离是否收敛。
- 关键指标：`{"chartReadyPanels": 8, "looseningConfirmedFamilies": [], "intensifyingConfirmedFamilies": ["B200", "H200"], "divergentFamilies": ["H100"]}`
- 阻塞项：无

## Capacity & Utilization — Trend
- 状态依据：订单簿已积累 91 个有效日（≥10 达标，60D 深度变化 -1.9%）；未触发 ±25% 拐点阈值；最新 offers 334
- 下一个证明点：已满 91 有效日（当前 60D 对半变化 -1.9%）；需跨 60D 深度变化 ≥±25% 才触发 Inflection Watch。
- 关键指标：`{"depthValidDates": 91, "latestTotalOffers": 334, "depthGrowthPct": -1.9, "expandingFamilies": ["B300"], "shrinkingFamilies": ["MI300X"], "latestGpuCapacity": 10058, "providerSnapshotRows": 53966, "providersCovered": 43}`
- 阻塞项：无

## Demand & Unit Economics — Observing
- 状态依据：OpenRouter 当前 51/52 个完整周（已剔除残周，仍缺 1 周达标）；且用量为公开 proxy，后续即便满 52 周也封顶 Trend
- 下一个证明点：补齐至 52 个完整周（当前 51/52）；OTPI 与推理成本持续按日累积。
- 关键指标：`{"completeWeeks": 51, "latestWeeklyTokens": 234735572086484.0, "recentPriceCutModels": 59, "recentPriceHikeModels": 62, "recentPriceNetBreadth": 3, "otpiLabsCovered": 4, "otpiLatestDate": "2026-12-12"}`
- 阻塞项：['incomplete_weeks_51_of_52', 'proxy_ceiling_requires_official_usage_for_inflection']

## Commitment & Monetization — Inflection Watch（intensifying）
- 状态依据：活跃财年指引分化：上修 Alphabet、Meta，下调 Microsoft；单边 ≥2 家触发 Watch，但存在反向修订故暂不升级 Confirmed
- 下一个证明点：下一财报季更新 SEC 单季 actual 与活跃财年指引修订；关注指引分化是否收敛。
- 关键指标：`{"companiesCovered": 5, "companiesWith3ConsecutiveQuarters": 5, "maxConsecutiveQuarters": 11, "guidanceRevisedUp": ["Alphabet", "Meta"], "guidanceRevisedDown": ["Microsoft"], "mixedGuidance": true, "actualCapexQoQUp": ["Alphabet", "Amazon", "Meta", "Microsoft", "Oracle"], "actualCapexQoQDown": [], "h100ContractDirectio`
- 阻塞项：['mixed_guidance_revisions_block_confirmed']
