# 贡献与协作指南（Contributing）

## 1. 数据与投研纪律（必须遵守）

1. **真实底表优先**：绝不把占位、模拟或未验证数据包装成真实结论；无法获取的数据明确标为不可用或已知盲区。
2. **可比性与不混频**：新时间序列必须具备稳定 `series_id` 与覆盖门槛；季度数据不插值成日线；单季比率（如 B4b）不与 4 季滚动 TTM（如 B5）混用。
3. **口径防错（9 条护栏）**：不跨发行人加总表外租赁承诺、不把上市 Neocloud 负债并入 Big-4、不把 SDK 下载量/Token 用量等同于付费收入或 GAAP ARR、不把 2023–2026 冻结历史锚点直接拼接为自采连续序列（完整列表见 `docs/METHODOLOGY.md`）。
4. **测试只锁规则不锁行情**：单元测试只验证恒等式、口径派生、边界防御与协议契约，禁止把某一天的市场行情快照写死进断言（参见 `lessons.md`）。
5. **双语零残留**：所有前端可见文案必须同时支持中文与英文（`?lang=en` 下保持 0 中文字符、0 全角中文标点）。

---

## 2. 开发与发布流程

1. **阅读索引与规则**：修改前先查看 [`AGENTS.md`](AGENTS.md) 与 [`docs/INDEX.md`](docs/INDEX.md)（注意：`docs/REVIEW_*.md` 只读；所有修复按日期记录至 `docs/FIX_LOG_YYYY-MM-DD.md`）。
2. **重建产物**：修改 `engine/`、`web/`、`html_dashboard/` 或 `data/` 后，执行：
   ```bash
   uv run --python 3.12 --with-requirements requirements-deploy.txt python scripts/refresh_and_build.py --build-only
   ```
3. **推送前全量验证门禁**：
   ```bash
   # 全量单元测试（含 MCP 契约与数学一致性测试）
   uv run --python 3.12 --with-requirements requirements-deploy.txt --with pytest python -m pytest test_suite/ -q

   # Playwright 真实浏览器门禁（需本地 8767 预览服务运行中）
   uv run --python 3.12 --with playwright python scripts/browser_smoke.py --url http://127.0.0.1:8767/
   ```
4. **提交规范与身份约束**：
   - 提交信息采用英文 Conventional Commits（`feat:` / `fix:` / `docs:` / `test:` / `chore:` / `ci:`）。
   - 为避免 Vercel Hobby 拒绝部署，提交作者邮箱统一使用：
     ```bash
     git -c user.name="Angus" -c user.email="281128372+angusggsimid@users.noreply.github.com" commit -m "..."
     ```
