# logs 必须提交进仓库

这个目录里的 `eval_full_*.json` 是**迭代证据的原始数据**，也是 `docs/accuracy.png` 的唯一数据来源。
不要 gitignore，不要手改数字。

- `eval_<mode>_<tag>_<model>_<时间戳>.json`：每次评测的逐题明细 + 汇总
- `fails_<mode>_<tag>.jsonl`：本次失败清单，用于错题归因，改 prompt 时逐条对照

评审若抽查这里的时间戳与 git commit 时间对不上，"可迭代"这项主张即失效。
