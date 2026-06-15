// ==========================================
// 主编排器 — 每日完整流水线
// npm run daily
// ==========================================

import "./_env.js";
import { validateEnv } from "./_env.js";
import { getEnabledSources } from "../lib/sources/registry.js";
import type { RawArticle, DailyReport, WeeklyReport, NPCCommentary } from "../lib/sources/types.js";
import { fetchAllSources } from "../lib/sources/dispatch.js";
import { enrichAll } from "../lib/ai/enrich.js";
import { generateDailyReports, generateWeeklyReport, generateMonthlyReport, generateNpcCommentary, dedupCrossSource, analyzeSourceHealth, generateWeeklyNpcCommentaries } from "../lib/ai/pipeline.js";
import { renderDailyHtml, renderWeeklyHtml, renderMonthlyHtml, renderHomepage, renderWeeklyCombined } from "../lib/output/render.js";
import { dedupByUrl, log, todayKey, getReportTz, isDayOfWeek, isDayOfMonth, getWeekKey, getMonthKey, getWeekPeriod } from "../lib/utils.js";
import { loadKeywordConfig } from "../lib/sources/keyword-filter.js";

/** 加载全局过滤词，标题命中则丢弃 */
function filterByKeywords(articles: RawArticle[]): RawArticle[] {
  const config = loadKeywordConfig();
  if (config.globalFilters.length === 0) return articles;
  const filtered = articles.filter((a) => {
    const titleLower = a.title.toLowerCase();
    return !config.globalFilters.some((kw) => titleLower.includes(kw.toLowerCase()));
  });
  if (filtered.length < articles.length) {
    console.log(`  🔍 关键词过滤: 剔除 ${articles.length - filtered.length} 篇 (${config.globalFilters.length} 个过滤词)`);
  }
  return filtered;
}

import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";
import { syncSources, saveArticles, updateEnrichment, saveDailyReport, saveCrawlLog, saveSourceStatus, closeDb, getArticlesByDateRange } from "../lib/storage/sqlite.js";

async function main() {
  const startTime = Date.now();
  console.log("=".repeat(60));
  console.log("  Daily Industry Insight — 每日行业资讯平台");
  console.log("=".repeat(60));

  validateEnv();

  const tz = getReportTz();
  const date = todayKey(tz);
  const weekDay = new Date().getDay(); // 0=Sun
  const monthDay = new Date().getDate();

  console.log(`\n📅 Date: ${date} (${tz})`);
  console.log(`📅 Day of week: ${weekDay}, Day of month: ${monthDay}`);

  // ==========================================
  // 阶段 1: 数据抓取
  // ==========================================
  console.log(`\n${"-".repeat(40)}`);
  console.log("  Stage 1: 数据抓取");
  console.log(`${"-".repeat(40)}`);

  const sources = getEnabledSources();
  console.log(`  Sources: ${sources.length} enabled`);

  // SQLite: 同步数据源配置
  try { await syncSources(sources); } catch (e) { log("warn", `SQLite syncSources failed: ${(e as Error).message}`); }

  const articles = await fetchAllSources(sources);

  // 时效过滤：仅保留 3 天（72 小时）内的文章
  const now = Date.now();
  const THREE_DAYS_MS = 48 * 60 * 60 * 1000;
  const recentArticles = articles.filter((a) => {
    if (!a.publishedAt) return true; // 无日期的保留，但在 AI 评分中会被惩罚
    const age = now - new Date(a.publishedAt).getTime();
    return age <= THREE_DAYS_MS;
  });
  const expiredCount = articles.length - recentArticles.length;
  if (expiredCount > 0) console.log(`  ⏳ 时效过滤: 剔除 ${expiredCount} 篇超过 3 天的旧闻`);

  const deduped = dedupByUrl(recentArticles);

  // 关键词过滤：剔除无关内容
  const keywordFiltered = filterByKeywords(deduped);

  console.log(`  Articles: ${articles.length} fetched, ${deduped.length} after dedup, ${keywordFiltered.length} after keyword filter`);

  // SQLite: 保存原始文章
  try { await saveArticles(keywordFiltered, date); } catch (e) { log("warn", `SQLite saveArticles failed: ${(e as Error).message}`); }

  // 收集源抓取状态
  const sourceStatuses = sources.map((s) => {
    const count = articles.filter((a) => a.sourceId === s.id).length;
    return { sourceId: s.id, status: (count > 0 ? "success" : "empty") as "success" | "empty", articleCount: count };
  });

  // 跨源去重（LLM 识别同事件多源报道）
  let articlesForEnrich = keywordFiltered;
  try {
    const duplicateIds = await dedupCrossSource(keywordFiltered);
    if (duplicateIds.size > 0) {
      articlesForEnrich = keywordFiltered.filter((a) => !duplicateIds.has(a.id));
      console.log(`  🔗 跨源去重: 移除 ${duplicateIds.size} 篇重复报道, 剩余 ${articlesForEnrich.length} 篇`);
    }
  } catch (e) { log("warn", `Cross-source dedup failed: ${(e as Error).message}`); }

  // 按行业分组
  const aiRaw = articlesForEnrich.filter((a) => a.industry === "ai");
  const gamingRaw = articlesForEnrich.filter((a) => a.industry === "gaming");
  console.log(`  AI: ${aiRaw.length}, Gaming: ${gamingRaw.length}`);

  // ==========================================
  // 阶段 2: AI 富化
  // ==========================================
  console.log(`\n${"-".repeat(40)}`);
  console.log("  Stage 2: AI 富化");
  console.log(`${"-".repeat(40)}`);

  const enriched = await enrichAll(articlesForEnrich);
  const aiEnriched = enriched.filter((a) => a.industry === "ai");
  const gamingEnriched = enriched.filter((a) => a.industry === "gaming");

  // SQLite: 更新富化结果
  const filteredCount = deduped.length - enriched.length;
  try { await updateEnrichment(enriched); } catch (e) { log("warn", `SQLite updateEnrichment failed: ${(e as Error).message}`); }

  // ==========================================
  // 阶段 3: 日报生成
  // ==========================================
  console.log(`\n${"-".repeat(40)}`);
  console.log("  Stage 3: 日报生成");
  console.log(`${"-".repeat(40)}`);

  const { aiReport, gamingReport } = await generateDailyReports(aiEnriched, gamingEnriched);
  console.log(`  AI report: "${aiReport.heroHeadline}"`);
  console.log(`  Gaming report: "${gamingReport.heroHeadline}"`);

  // SQLite: 保存日报
  try {
    await saveDailyReport(aiReport);
    await saveDailyReport(gamingReport);
  } catch (e) { log("warn", `SQLite saveDailyReport failed: ${(e as Error).message}`); }

  // ==========================================
  // 阶段 3.5: NPC 评论生成
  // ==========================================
  console.log(`\n${"-".repeat(40)}`);
  console.log("  Stage 3.5: NPC 评论生成");
  console.log(`${"-".repeat(40)}`);

  try {
    const { aiNpc, gamingNpc } = await generateNpcCommentary(aiReport, gamingReport);
    aiReport.npcCommentary = aiNpc;
    gamingReport.npcCommentary = gamingNpc;
    console.log(`  NPC: ${aiNpc.npcName}(${aiNpc.npcTitle}) — "${aiNpc.globalReview.slice(0, 40)}..."`);
  } catch (e) {
    log("warn", `NPC commentary skipped: ${(e as Error).message}`);
  }

  // ==========================================
  // 阶段 4: 站点生成
  // ==========================================
  console.log(`\n${"-".repeat(40)}`);
  console.log("  Stage 4: 站点生成");
  console.log(`${"-".repeat(40)}`);

  // 确保输出目录
  const reportsDir = resolve(process.cwd(), "daily_reports");
  const dateDir = resolve(reportsDir, date);
  if (!existsSync(dateDir)) {
    mkdirSync(dateDir, { recursive: true });
  }

  // 缓存文章数据和报告
  writeFileSync(resolve(dateDir, `${date}-articles.json`), JSON.stringify(enriched, null, 2));
  writeFileSync(resolve(dateDir, `ai-report.json`), JSON.stringify(aiReport, null, 2));
  writeFileSync(resolve(dateDir, `gaming-report.json`), JSON.stringify(gamingReport, null, 2));

  // 渲染 HTML
  const aiHtml = renderDailyHtml(aiReport, aiEnriched);
  const gamingHtml = renderDailyHtml(gamingReport, gamingEnriched);
  const homepageHtml = renderHomepage(aiReport, gamingReport, aiEnriched, gamingEnriched);

  writeFileSync(resolve(dateDir, `ai-${date}.html`), aiHtml);
  writeFileSync(resolve(dateDir, `gaming-${date}.html`), gamingHtml);
  writeFileSync(resolve(dateDir, `index.html`), homepageHtml);

  console.log(`  Output: ${dateDir}`);
  console.log(`  Files: ai-${date}.html, gaming-${date}.html, index.html`);

  // ==========================================
  // 阶段 5: 周报/月报 (条件触发)
  // ==========================================
  let weeklyReport: { ai: unknown; gaming: unknown } | null = null;
  let monthlyReport: { ai: unknown; gaming: unknown } | null = null;

  // 周报：周日触发（自动+手动均可）
  if (weekDay === 0) {
    console.log(`\n${"-".repeat(40)}`);
    console.log("  Stage 5a: 周报生成 (周日触发)");
    console.log(`${"-".repeat(40)}`);

    try {
      // 从 SQLite 查询过去 7 天的全量文章
      const weekKey = getWeekKey(new Date());
      console.log(`  📋 查询SQLite中过去7天的文章...`);

      const [aiArticles, gamingArticles] = await Promise.all([
        getArticlesByDateRange("ai", 7),
        getArticlesByDateRange("gaming", 7),
      ]);
      console.log(`  AI: ${aiArticles.length} 篇, 游戏: ${gamingArticles.length} 篇`);

      const shouldGenAI = aiArticles.length >= 10;
      const shouldGenGaming = gamingArticles.length >= 10;

      if (shouldGenAI || shouldGenGaming) {

        let aiWeekly: WeeklyReport | null = null;
        let gamingWeekly: WeeklyReport | null = null;
        let aiNpcs: NPCCommentary[] = [];
        let gamingNpcs: NPCCommentary[] = [];

        if (shouldGenGaming) {
          gamingWeekly = await generateWeeklyReport("gaming", gamingArticles, weekKey);
          // 只生成1个NPC评论（周日值班NPC）
          gamingNpcs = await generateWeeklyNpcCommentaries(gamingWeekly, JSON.stringify(gamingWeekly));
        }
        if (shouldGenAI) {
          aiWeekly = await generateWeeklyReport("ai", aiArticles, weekKey);
          aiNpcs = await generateWeeklyNpcCommentaries(aiWeekly, JSON.stringify(aiWeekly));
        }

        const weeklyDir = resolve(reportsDir, "weekly");
        if (!existsSync(weeklyDir)) mkdirSync(weeklyDir, { recursive: true });

        const period = getWeekPeriod();
        const jsonData: Record<string, unknown> = {};
        if (aiWeekly) jsonData.ai = { ...aiWeekly, npcs: aiNpcs, period };
        if (gamingWeekly) jsonData.gaming = { ...gamingWeekly, npcs: gamingNpcs, period };
        writeFileSync(resolve(weeklyDir, `${weekKey}.json`), JSON.stringify(jsonData, null, 2));

        if (gamingWeekly || aiWeekly) {
          writeFileSync(resolve(weeklyDir, `${weekKey}.html`), renderWeeklyCombined(
            gamingWeekly!, aiWeekly!, gamingNpcs, aiNpcs
          ));
        }

        weeklyReport = { ai: aiWeekly, gaming: gamingWeekly };
        console.log(`  周报已生成: ${weekKey} (AI:${shouldGenAI ? "✓" : "✗"} 游戏:${shouldGenGaming ? "✓" : "✗"})`);
      }
      if (!shouldGenAI && !shouldGenGaming) {
        console.log(`  跳过: 两个行业文章数均不足10篇`);
      }

      // 源质量周报
      try {
        const allSources = getEnabledSources();
        const sourceStats = allSources.map((src) => {
          const arts = enriched.filter((a) => a.sourceId === src.id && a.score != null);
          const avgScore = arts.length > 0
            ? arts.reduce((s, a) => s + (a.score || 0), 0) / arts.length
            : 0;
          return { sourceId: src.id, sourceName: src.name, count: arts.length, avgScore, tier: src.tier || 3 };
        });
        const healthReport = await analyzeSourceHealth(sourceStats, weekKey);
        const healthDir = resolve(reportsDir, "weekly");
        writeFileSync(resolve(healthDir, `${weekKey}-health.md`), healthReport);
        console.log(`  📊 源质量周报已生成: ${weekKey}-health.md`);
      } catch (e) { log("warn", `Source health report failed: ${(e as Error).message}`); }
    } catch (error) {
      log("error", `Weekly report failed: ${(error as Error).message}`);
    }
  }

  // 月报：每月1日触发
  if (monthDay === 1) {
    console.log(`\n${"-".repeat(40)}`);
    console.log("  Stage 5b: 月报生成 (1日触发)");
    console.log(`${"-".repeat(40)}`);

    try {
      // 优先读周报
      const weeklyDir = resolve(reportsDir, "weekly");
      if (existsSync(weeklyDir)) {
        const monthKey = getMonthKey(new Date());
        // 简化：直接基于当日日报生成月报
        const aiMonthly = await generateMonthlyReport("ai", [aiReport], monthKey);
        const gamingMonthly = await generateMonthlyReport("gaming", [gamingReport], monthKey);

        const monthlyDir = resolve(reportsDir, "monthly");
        if (!existsSync(monthlyDir)) mkdirSync(monthlyDir, { recursive: true });

        writeFileSync(resolve(monthlyDir, `${monthKey}.json`), JSON.stringify({ ai: aiMonthly, gaming: gamingMonthly }, null, 2));
        writeFileSync(resolve(monthlyDir, `${monthKey}.html`), `${renderMonthlyHtml(aiMonthly, "ai")}\n${renderMonthlyHtml(gamingMonthly, "gaming")}`);

        monthlyReport = { ai: aiMonthly, gaming: gamingMonthly };
        console.log(`  月报已生成: ${monthKey}`);
      }
    } catch (error) {
      log("error", `Monthly report failed: ${(error as Error).message}`);
    }
  }

  // ==========================================
  // 完成
  // ==========================================
  const elapsed = ((Date.now() - startTime) / 1000).toFixed(1);

  // SQLite: 保存抓取日志和源状态
  try {
    await saveCrawlLog({
      date, totalFetched: articles.length, afterDedup: keywordFiltered.length,
      aiCount: aiEnriched.length, gamingCount: gamingEnriched.length,
      enrichedCount: enriched.length, filteredCount,
      durationSeconds: parseFloat(elapsed),
    });
    await saveSourceStatus(date, sourceStatuses);
  } catch (e) { log("warn", `SQLite crawl log failed: ${(e as Error).message}`); }

  // SQLite: 关闭数据库
  try { closeDb(); } catch { /* ignore */ }
  console.log(`\n${"=".repeat(60)}`);
  console.log(`  ✅ Done in ${elapsed}s`);
  console.log(`  📊 AI: ${aiEnriched.length} articles → ${aiReport.keywords?.length || 0} keywords`);
  console.log(`  🎮 Gaming: ${gamingEnriched.length} articles → ${gamingReport.keywords?.length || 0} keywords`);
  if (weeklyReport) console.log(`  📋 Weekly report generated`);
  if (monthlyReport) console.log(`  📊 Monthly report generated`);

  // 公众号 Markdown 生成（不调用 md2wechat，只生成 .md 文件）
  try {
    const { renderWechatMarkdown, formatWithFrontmatter } = await import("../lib/output/wechat.js");
    const wechatDir = resolve(process.cwd(), "data", "wechat");
    if (!existsSync(wechatDir)) mkdirSync(wechatDir, { recursive: true });

    const articles = [...aiEnriched, ...gamingEnriched];
    for (const [report, prefix] of [[aiReport, "ai"], [gamingReport, "gaming"]] as const) {
      const article = renderWechatMarkdown(report, articles);
      writeFileSync(resolve(wechatDir, `${prefix}-${date}.md`), formatWithFrontmatter(article));
    }
    console.log(`  📱 WeChat markdown (2 files) saved to data/wechat/`);
  } catch (e) { log("warn", `WeChat markdown skipped: ${(e as Error).message}`); }

  console.log(`${"=".repeat(60)}`);
}

main()
  .then(() => { process.exit(0); })
  .catch((e) => {
    console.error("\n❌ Pipeline failed:", e);
    process.exit(1);
  });
