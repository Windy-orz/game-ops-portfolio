// ==========================================
// 日报/周报/月报 生成流水线
// ==========================================

import type { EnrichedArticle, DailyReport, WeeklyReport, MonthlyReport, Industry, NPCCommentary } from "../sources/types.js";
import { runLlmWithRetry } from "./llm.js";
import { robustJsonParse } from "./json-util.js";
import { log, todayKey, getReportTz } from "../utils.js";
import { getTodayDutyNPC, NPC_ROSTER } from "../npc-roster.js";
import { getEnabledSources } from "../sources/registry.js";
import { buildNpcCommentaryPrompt } from "./prompts.js";
import {
  DAILY_AI_SYSTEM,
  DAILY_GAMING_SYSTEM,
  WEEKLY_AI_SYSTEM,
  WEEKLY_GAMING_SYSTEM,
  MONTHLY_AI_SYSTEM,
  MONTHLY_GAMING_SYSTEM,
} from "./prompts.js";

/**
 * 生成单份日报
 */
async function generateDailyReport(
  industry: Industry,
  articles: EnrichedArticle[],
  date: string
): Promise<DailyReport> {
  const systemPrompt = industry === "ai" ? DAILY_AI_SYSTEM : DAILY_GAMING_SYSTEM;

  // 按 AI 质量评分排序，取 top 30 喂给日报 LLM
  // 评分在 Stage 2 已完成：score 1-5，同分时优先有图的
  const sorted = articles
    .filter((a) => a.industry === industry)
    .sort((a, b) => {
      const scoreDiff = b.compoundScore - a.compoundScore;
      if (scoreDiff !== 0) return scoreDiff;
      // 同分：有图优先
      if (!!a.image !== !!b.image) return a.image ? -1 : 1;
      return 0;
    })
    .slice(0, 30);

  const articleList = sorted
    .map(
      (a, i) =>
        `${i + 1}. [${a.sourceName}] [分类:${a.category}] ${a.title} (${a.publishedAt?.slice(0, 10) || "日期未知"})\n   摘要: ${a.summary}\n   链接: ${a.url}`
    )
    .join("\n\n");

  const npc = getTodayDutyNPC();
  const npcHint = `\n今日值班评论员是【${npc.name}·${npc.title}】，偏好：${npc.coreLogic}\n在选取 Hero 文章和栏目排序时，同等质量下可轻微偏向与值班评论员视角一致的内容，但当日最重要的新闻不应因此被降级。`;
  const prompt = `请根据以下今日${industry === "ai" ? "AI" : "游戏"}行业文章生成日报。日期: ${date}${npcHint}\n\n${articleList}`;

  log("info", `Generating ${industry} daily report from ${sorted.length} articles`);

  try {
    const result = await runLlmWithRetry(prompt, {
      system: systemPrompt,
      maxTokens: 8192,
      temperature: 0.4,
      label: `daily-${industry}`,
    });

    const raw = robustJsonParse<Record<string, unknown>>(result.content);
    const validation = validateReport(raw);
    if (!validation.valid) {
      log("warn", `DailyReport JSON invalid: ${validation.errors.join(", ")}`);
      // 尝试从原始回复中提取 heroHeadline 和 dailyOverview
      const text = result.content;
      const headMatch = text.match(/"heroHeadline"\s*:\s*"([^"]+)"/);
      const overviewMatch = text.match(/"dailyOverview"\s*:\s*"([^"]+)"/);
      return {
        date, industry,
        heroHeadline: headMatch?.[1] || "今日速报",
        dailyOverview: overviewMatch?.[1] || "请查看下方详情",
        sections: [],
        editorNote: "",
        keywords: [],
        generatedAt: new Date().toISOString(),
      };
    }

    return {
      date,
      industry,
      heroHeadline: String(raw.heroHeadline),
      dailyOverview: String(raw.dailyOverview),
      sections: convertSections(raw, industry),
      editorNote: String(raw.editorNote || ""),
      keywords: (Array.isArray(raw.keywords) ? raw.keywords : []) as string[],
      generatedAt: new Date().toISOString(),
    };
  } catch (error) {
    log("warn", `Daily report ${industry} LLM failed: ${(error as Error).message.slice(0, 100)}`);
    return {
      date,
      industry,
      heroHeadline: "今日速报",
      dailyOverview: "AI 摘要生成遇到技术问题，请稍后查看更新。",
      sections: [],
      editorNote: "",
      keywords: [],
      generatedAt: new Date().toISOString(),
    };
  }
}

/** 校验 LLM 输出的必需字段 */
function validateReport(raw: Record<string, unknown>): { valid: boolean; errors: string[] } {
  const errors: string[] = [];
  if (!raw.heroHeadline || !String(raw.heroHeadline).trim()) errors.push("heroHeadline");
  if (!raw.dailyOverview || !String(raw.dailyOverview).trim()) errors.push("dailyOverview");
  return { valid: errors.length === 0, errors };
}

/** 将 LLM 输出的扁平命名数组转换为 ReportSection[] */
function convertSections(raw: Record<string, unknown>, industry: string): import("../sources/types.js").ReportSection[] {
  // 新格式：动态 sections 数组
  if (Array.isArray(raw.sections) && raw.sections.length > 0) {
    return (raw.sections as Array<{ title: string; items: Record<string, unknown>[] }>).map((s) => ({
      title: s.title,
      category: (industry === "ai" ? "ai-wire" : "gaming-wire") as import("../sources/types.js").SourceCategory,
      items: (s.items || []).map((item: Record<string, unknown>) => ({
        title: String(item.title || ""),
        cnTitle: item.cnTitle ? String(item.cnTitle) : undefined,
        url: String(item.url || ""),
        summary: String(item.summary || ""),
        source: String(item.source || ""),
      })),
    }));
  }

  // 旧格式：固定 section keys（兼容）
  const sectionMap: Record<string, string> = industry === "ai"
    ? { wireAndBusiness: "通讯社与商业", trendsAndResearch: "趋势与研究", communityAndOpenSource: "社区与开源" }
    : { wireAndBusiness: "通讯社与商业", newReleases: "新游发布", esports: "电竞", devAndLiveOps: "开发与运营" };
  const categoryMap: Record<string, string> = industry === "ai"
    ? { wireAndBusiness: "ai-wire", trendsAndResearch: "ai-industry-media", communityAndOpenSource: "ai-community" }
    : { wireAndBusiness: "gaming-wire", newReleases: "gaming-new-release", esports: "gaming-esports", devAndLiveOps: "gaming-dev" };

  const sections: import("../sources/types.js").ReportSection[] = [];
  for (const [key, title] of Object.entries(sectionMap)) {
    const items = raw[key];
    if (Array.isArray(items) && items.length > 0) {
      sections.push({
        title,
        category: (categoryMap[key] || "gaming-wire") as import("../sources/types.js").SourceCategory,
        items: items.map((item: Record<string, unknown>) => ({
          title: String(item.title || ""),
          cnTitle: item.cnTitle ? String(item.cnTitle) : undefined,
          url: String(item.url || ""),
          summary: String(item.summary || ""),
          source: String(item.source || ""),
        })),
      });
    }
  }
  return sections;
}

/**
 * 生成当日两份日报
 */
export async function generateDailyReports(
  aiArticles: EnrichedArticle[],
  gamingArticles: EnrichedArticle[],
): Promise<{ aiReport: DailyReport; gamingReport: DailyReport }> {
  const date = todayKey(getReportTz());

  const [aiReport, gamingReport] = await Promise.all([
    generateDailyReport("ai", aiArticles, date),
    generateDailyReport("gaming", gamingArticles, date),
  ]);

  return { aiReport, gamingReport };
}

/**
 * 生成周报
 */
export async function generateWeeklyReport(
  industry: Industry,
  data: DailyReport[] | Array<{ title: string; cnTitle: string; summary: string; sourceName: string; publishedAt: string; url: string }>,
  weekKey: string
): Promise<WeeklyReport> {
  const systemPrompt = industry === "ai" ? WEEKLY_AI_SYSTEM : WEEKLY_GAMING_SYSTEM;

  // 兼容旧格式（日报摘要）和新格式（SQLite全量文章）
  const isArticles = data.length > 0 && "sourceName" in data[0];
  let reportsText: string;
  let count = data.length;
  if (isArticles) {
    const articles = data as Array<{ title: string; cnTitle: string; summary: string; sourceName: string; publishedAt: string; url: string }>;

    // 读取来源 Tier 映射
    const sourceTiers = new Map<string, number>();
    try {
      const sources = getEnabledSources();
      for (const s of sources) sourceTiers.set(s.name, s.tier || 3);
    } catch { /* use defaults */ }

    const tierLimit = (sourceName: string) => {
      const tier = sourceTiers.get(sourceName) || 3;
      return tier === 1 ? 5 : tier === 2 ? 3 : 1;
    };

    // 全局限排序 + Tier 加权选取
    const sorted = [...articles].sort((a, b) => {
      const aScore = (a as Record<string, unknown>).score as number || 0;
      const bScore = (b as Record<string, unknown>).score as number || 0;
      return bScore - aScore;
    });

    const selected: typeof articles = [];
    const perSource = new Map<string, number>(); // 每个源已选了多少篇
    const perDay = new Map<string, number>();     // 每天已选了多少篇

    for (const a of sorted) {
      if (selected.length >= 100) break;
      const src = a.sourceName;
      const day = a.publishedAt?.slice(0, 10) || "unknown";
      const srcLimit = tierLimit(src);
      if ((perSource.get(src) || 0) >= srcLimit) continue;
      perSource.set(src, (perSource.get(src) || 0) + 1);
      perDay.set(day, (perDay.get(day) || 0) + 1);
      selected.push(a);
    }

    // 保证每天至少 5 篇：补充被 Tier 限制跳过的文章
    for (const day of [...perDay.keys()]) {
      if ((perDay.get(day) || 0) >= 5 || selected.length >= 100) continue;
      for (const a of sorted) {
        if (selected.length >= 100) break;
        const aDay = a.publishedAt?.slice(0, 10) || "unknown";
        if (aDay !== day) continue;
        if (selected.includes(a)) continue;
        selected.push(a);
        perDay.set(day, (perDay.get(day) || 0) + 1);
      }
    }

    count = selected.length;
    reportsText = selected.map((a, i) =>
      `${i + 1}. [${a.sourceName}] ${a.cnTitle || a.title}\n   摘要: ${a.summary}\n   日期: ${a.publishedAt?.slice(0, 10) || ""}\n   链接: ${a.url}`
    ).join("\n\n");
  } else {
    reportsText = (data as DailyReport[])
      .map((r) => `## ${r.date}\n头条: ${r.heroHeadline}\n概览: ${r.dailyOverview}\n关键词: ${r.keywords.join(", ")}`)
      .join("\n\n");
  }

  const prompt = `请根据以下过去7天的${industry === "ai" ? "AI" : "游戏"}行业资讯（共${count}篇）生成周报。周次: ${weekKey}

${reportsText}`;

  log("info", `Generating ${industry} weekly report from ${count} items`);

  const result = await runLlmWithRetry(prompt, {
    system: systemPrompt,
    maxTokens: 8192,
    temperature: 0.4,
    label: `weekly-${industry}`,
  });

  const report = robustJsonParse<WeeklyReport>(result.content);
  report.week = weekKey;
  report.industry = industry;
  report.generatedAt = new Date().toISOString();
  return report;
}

/**
 * 生成月报
 */
export async function generateMonthlyReport(
  industry: Industry,
  reports: (DailyReport | WeeklyReport)[],
  monthKey: string
): Promise<MonthlyReport> {
  const systemPrompt = industry === "ai" ? MONTHLY_AI_SYSTEM : MONTHLY_GAMING_SYSTEM;

  const reportsText = reports
    .map((r) => {
      if ("weekOverview" in r) {
        return `## 周报 ${r.week}\n概览: ${r.weekOverview}\n趋势: ${r.trends?.join(", ") || ""}`;
      }
      return `## ${r.date}\n头条: ${r.heroHeadline}\n概览: ${r.dailyOverview}`;
    })
    .join("\n\n");

  const prompt = `请根据以下过去一个月的${industry === "ai" ? "AI" : "游戏"}报告生成月报。月份: ${monthKey}

${reportsText}`;

  log("info", `Generating ${industry} monthly report from ${reports.length} reports`);

  const result = await runLlmWithRetry(prompt, {
    system: systemPrompt,
    maxTokens: 8192,
    temperature: 0.4,
    label: `monthly-${industry}`,
  });

  const report = robustJsonParse<MonthlyReport>(result.content);
  report.month = monthKey;
  report.industry = industry;
  report.generatedAt = new Date().toISOString();
  return report;
}

// ==========================================
// LLM 跨源去重 — 1次 Flash 调用
// ==========================================

/**
 * 让 LLM 识别报道同一事件的跨源文章，保留 Tier 最高的来源
 * 在 Stage 1 后、Stage 2 前调用
 */
export async function dedupCrossSource(
  articles: { id: string; title: string; sourceName: string; url: string }[],
): Promise<Set<string>> {
  if (articles.length < 50) return new Set(); // 少于50篇不值得调用

  const articleList = articles.map((a, i) =>
    `${i + 1}. [${a.sourceName}] ${a.title}\n   URL: ${a.url}`
  ).join("\n\n");

  const prompt = `以下是今天的${articles.length}篇文章标题。请找出报道同一事件的重复文章组（同一新闻被多家媒体转载）。
对每组重复文章，只保留摘要质量最高或来源最权威的一篇。
输出被排除的文章序号（格式: [3, 7, 12, ...]）。

如果没有任何重复，输出空数组 []。

${articleList}

注意：只有真正报道同一事件的文章才视为重复（如"索尼发布财报"被多家报道）。同一主题但不同角度的不算（如"索尼财报分析"和"索尼新游发售"不算重复）。
仅输出 JSON 数组，不要解释：`;

  log("info", `Cross-source dedup: analyzing ${articles.length} articles`);

  const result = await runLlmWithRetry(prompt, {
    system: "你是一个高效的新闻编辑。快速识别重复报道，只输出JSON数组。",
    maxTokens: 2048,
    temperature: 0.1,
    label: "cross-source-dedup",
  });

  try {
    const cleaned = result.content.replace(/```json|```/g, "").trim();
    const indices: number[] = JSON.parse(cleaned);
    const ids = new Set<string>();
    for (const idx of indices) {
      const article = articles[idx - 1]; // LLM 用 1-based 序号
      if (article) ids.add(article.id);
    }
    log("info", `Cross-source dedup: ${ids.size} duplicate articles to remove`);
    return ids;
  } catch (e) {
    log("warn", `Cross-source dedup: JSON parse failed: ${(e as Error).message.slice(0, 100)}`);
    log("warn", `  Raw response (first 300): ${(result.content || "").slice(0, 300)}`);
    // 降级：URL 归一化 + Jaccard 标题相似度
    const seen = new Set<string>();
    const dupIds = new Set<string>();
    for (const a of articles) {
      const norm = a.url.replace(/^https?:\/\//, "").replace(/^www\./, "").replace(/\/$/, "");
      if (seen.has(norm)) { dupIds.add(a.id); } else { seen.add(norm); }
    }
    // Jaccard 标题相似度 (>0.7 判定重复)
    const tokenize = (t: string) => new Set(t.toLowerCase().replace(/[^\w一-鿿]/g, " ").split(/\s+/).filter(w => w.length > 1));
    for (let i = 0; i < articles.length; i++) {
      if (dupIds.has(articles[i].id)) continue;
      const ti = tokenize(articles[i].title);
      for (let j = i + 1; j < articles.length; j++) {
        if (dupIds.has(articles[j].id)) continue;
        const tj = tokenize(articles[j].title);
        const inter = new Set([...ti].filter(x => tj.has(x)));
        const uni = new Set([...ti, ...tj]);
        if (inter.size / uni.size > 0.7) dupIds.add(articles[j].id);
      }
    }
    log("info", `Cross-source dedup (URL+Jaccard): ${dupIds.size} duplicates`);
    return dupIds;
  }
}

// ==========================================
// 源质量周报 — 1次 Flash 调用（周日触发）
// ==========================================

interface SourceStats { sourceId: string; sourceName: string; count: number; avgScore: number; tier: number }

export async function analyzeSourceHealth(
  stats: SourceStats[],
  weekKey: string
): Promise<string> {
  const statsText = stats.map((s) =>
    `[${s.sourceName}] tier=${s.tier} 文章数=${s.count} 平均分=${s.avgScore.toFixed(2)}`
  ).join("\n");

  const prompt = `以下是本周 64 个数据源的产出统计，请分析：

${statsText}

请输出：
1. 质量预警：平均分 < 0.3 的源（可能产出低质量内容）
2. 失效预警：文章数为 0 的源（可能 RSS 已失效）
3. Tier 调整建议：哪些源表现超出当前 tier，建议升级？哪些表现低于当前 tier，建议降级？
4. 一句话总结本周数据源健康度

仅输出纯文本，不要 JSON。`;

  const result = await runLlmWithRetry(prompt, {
    system: "你是数据源质量管理专家，负责监控新闻聚合平台的源健康度。输出简洁、可操作的报告。",
    maxTokens: 2048,
    temperature: 0.3,
    label: "source-health",
  });

  return result.content;
}

// ==========================================
// 周报三人 NPC 评论 — 串行调用（每份周报 3 次 Flash）
// ==========================================

export async function generateWeeklyNpcCommentaries(
  report: WeeklyReport,
  reportJson: string
): Promise<NPCCommentary[]> {
  const npc = getTodayDutyNPC();
  const systemPrompt = buildNpcCommentaryPrompt(npc);
  const userPrompt = `以下是本周${report.industry === "ai" ? "AI" : "游戏"}行业周报 JSON：\n\n${reportJson}\n\n请用你的角色视角写一段80-150字的全局锐评（仅输出JSON: {"globalReview": "..."}）。`;
  try {
    const result = await runLlmWithRetry(userPrompt, {
      system: systemPrompt, maxTokens: 512, temperature: 0.7, label: `weekly-npc-${npc.id}`,
    });
    const raw = robustJsonParse<{ globalReview?: string }>(result.content);
    return [{ npcName: npc.name, npcTitle: npc.title, globalReview: raw.globalReview || "", sectionReviews: [] }];
  } catch { return []; }
}

// ==========================================
// NPC 评论生成（1 次合并 LLM 调用）
// ==========================================

/**
 * 为 AI 和游戏两份日报一次性生成 NPC 评论（1 次 LLM 调用）
 * 合并在一次调用中让 NPC 可以跨行业对比
 */
export async function generateNpcCommentary(
  aiReport: DailyReport,
  gamingReport: DailyReport,
): Promise<{ aiNpc: NPCCommentary; gamingNpc: NPCCommentary }> {
  const npc = getTodayDutyNPC();
  const systemPrompt = buildNpcCommentaryPrompt(npc);
  const userPrompt = `以下是今日的 AI 行业日报和游戏行业日报 JSON，请分别输出你对两个行业的锐评：

【AI 行业日报】
${JSON.stringify(aiReport, null, 2)}

【游戏行业日报】
${JSON.stringify(gamingReport, null, 2)}

请对两个行业分别输出 globalReview 和 sectionReviews。`;

  log("info", `Generating NPC commentary: ${npc.name}(${npc.title}) — AI + 游戏合并调用`);

  const result = await runLlmWithRetry(userPrompt, {
    system: systemPrompt,
    maxTokens: 4096,
    temperature: 0.7,
    label: "npc-commentary",
  });

  const raw = robustJsonParse<{
    ai?: { globalReview?: string; sectionReviews?: Array<{ sectionTitle: string; review: string | null }> };
    gaming?: { globalReview?: string; sectionReviews?: Array<{ sectionTitle: string; review: string | null }> };
  }>(result.content);

  const aiData = (raw.ai || raw) as { globalReview?: string; sectionReviews?: Array<{ sectionTitle: string; review: string | null }> };
  const gamingData = (raw.gaming || raw) as { globalReview?: string; sectionReviews?: Array<{ sectionTitle: string; review: string | null }> };

  return {
    aiNpc: {
      npcName: npc.name,
      npcTitle: npc.title,
      globalReview: aiData.globalReview || "",
      sectionReviews: aiData.sectionReviews || [],
    },
    gamingNpc: {
      npcName: npc.name,
      npcTitle: npc.title,
      globalReview: gamingData.globalReview || "",
      sectionReviews: gamingData.sectionReviews || [],
    },
  };
}
