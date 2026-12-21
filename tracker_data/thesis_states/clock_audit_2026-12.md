# 时钟月度审计 | 2026-12

> 每次刷新覆盖更新当月文件；历史轨迹见 history/ 目录。

## Supply Price — Confirmed（intensifying）
- 状态依据：90D 跨层一致确认：B200、H100、H200 家族涨幅 ≥15%（无成交/综合层反向背离，≥2 家族达标）
- 下一个证明点：订单簿深度已积累 98 有效日（60D 对半变化 +3.6%）；关注跨层背离是否收敛。
- 关键指标：`{"chartReadyPanels": 8, "looseningConfirmedFamilies": [], "intensifyingConfirmedFamilies": ["B200", "H100", "H200"], "divergentFamilies": []}`
- 阻塞项：无

## Capacity & Utilization — Trend
- 状态依据：订单簿已积累 98 个有效日（≥10 达标，60D 深度变化 +3.6%）；未触发 ±25% 拐点阈值；最新 offers 359
- 下一个证明点：已满 98 有效日（当前 60D 对半变化 +3.6%）；需跨 60D 深度变化 ≥±25% 才触发 Inflection Watch。
- 关键指标：`{"depthValidDates": 98, "latestTotalOffers": 359, "depthGrowthPct": 3.63, "expandingFamilies": ["B300", "H200"], "shrinkingFamilies": ["MI300X"], "latestGpuCapacity": 10146, "providerSnapshotRows": 57570, "providersCovered": 43}`
- 阻塞项：无

## Demand & Unit Economics — Observing
- 状态依据：OpenRouter 当前 51/52 个完整周（已剔除残周，仍缺 1 周达标）；且用量为公开 proxy，后续即便满 52 周也封顶 Trend
- 下一个证明点：补齐至 52 个完整周（当前 51/52）；OTPI 与推理成本持续按日累积。
- 关键指标：`{"completeWeeks": 51, "latestWeeklyTokens": 246803239292237.0, "recentPriceCutModels": 61, "recentPriceHikeModels": 65, "recentPriceNetBreadth": 4, "otpiLabsCovered": 4, "otpiLatestDate": "2026-12-18"}`
- 阻塞项：['incomplete_weeks_51_of_52', 'proxy_ceiling_requires_official_usage_for_inflection']

## Commitment & Monetization — Inflection Watch（intensifying）
- 状态依据：活跃财年指引分化：上修 Alphabet、Meta，下调 Microsoft；单边 ≥2 家触发 Watch，但存在反向修订故暂不升级 Confirmed
- 下一个证明点：下一财报季更新 SEC 单季 actual 与活跃财年指引修订；关注指引分化是否收敛。
- 关键指标：`{"companiesCovered": 5, "companiesWith3ConsecutiveQuarters": 5, "maxConsecutiveQuarters": 11, "guidanceRevisedUp": ["Alphabet", "Meta"], "guidanceRevisedDown": ["Microsoft"], "mixedGuidance": true, "actualCapexQoQUp": ["Alphabet", "Amazon", "Meta", "Microsoft", "Oracle"], "actualCapexQoQDown": [], "h100ContractDirectio`
- 阻塞项：['mixed_guidance_revisions_block_confirmed']
