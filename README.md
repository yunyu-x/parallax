# Parallax — 前沿科技跟踪、学术综述与 RSI 多智能体演化系统

面向「碳基生命重塑 → 碳硅融合桥梁 → 硅基智能与物理底座」演化主线的**可移植多 Agent 科研综述与递归自我进化（RSI）系统**。

## 核心特性
- **每日北京时间 07:00 自动生产**（GitHub Actions `cron: '0 23 * * *'` UTC）。
- **三轨并发产出**：
  1. **给人看的文稿**：`data/daily_reports/YYYY-MM-DD/human_report.md`（学术论文级严谨综述，强制 `[A/B/C/D]` 证据分级与局限性披露）。
  2. **详细的音频播客**：`audio_briefing.mp3` + `audio_script.txt`（深度口语化解读，默认零成本 `edge-tts`，支持切换 OpenAI/ElevenLabs TTS，通过 GitHub Release 分发避免仓库体积膨胀）。
  3. **给 Agents 迭代的数据文稿**：`data/daily_reports/YYYY-MM-DD/agent_iteration_data.json`（原子论断、信源命中率、URL 验活状态、审稿拦截日志、72h 待验证锚点与课题演化增量）。
- **物理隔离与异构验货**：生产模型与独立审稿模型通过 `config/models.yaml`（LiteLLM）路由至不同厂商，先跑确定性 Python 硬校验，再跑异构同行评审。
- **PR 制 RSI 递归进化**：每周日自动分析过去 7 天审计日志与人工反馈 Issue，在独立分支修改信源、Prompt 或红线并提交 Pull Request，通过 `evals/golden_cases/` 回归门禁后由人类一键合并。

## 快速上线步骤
1. 在 GitHub 新建私有仓库并推送本目录全部文件：
   ```bash
   git init
   git add .
   git commit -m "init: parallax multi-agent RSI system"
   git branch -M main
   git remote add origin https://github.com/yunyu-x/parallax.git
   git push -u origin main
   ```
2. 在仓库 **Settings → Secrets and variables → Actions** 配置密钥：
   - `GEMINI_API_KEY`（**唯一必填**：直接从 Google AI Studio 复制你的 Gemini API 密钥即可运行全部每日综述、音频与迭代数据生成）
   - （可选）`GOOGLE_SERVICE_ACCOUNT_JSON` + `GOOGLE_DRIVE_FOLDER_ID`（同步每日文稿与音频至 Google Drive）
3. 在 **Settings → Actions → General → Workflow permissions** 开启 **Read and write permissions** 与 **Allow GitHub Actions to create and approve pull requests**。
4. 进入 **Actions** 标签页，手动点击 `Daily Frontier Survey & Tri-Track Production` 的 **Run workflow** 即可立即试跑首期三轨产物。
