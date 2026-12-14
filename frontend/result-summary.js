/**
 * 结果概览的纯函数：把「待评」与「零分」在文字上区分开。
 *
 * 验收口径（2026-12-13 Q4）：
 * - 全卷待评：得分显示「待评」，不显示 0；
 * - 部分待评：显示「已判 x/y 分（整卷 100）」；
 * - 无待评：沿用原始总分与答对题数。
 *
 * 不依赖 DOM，供 practice.js 与 node:test 复用。
 */

export const questionTypes = { indefinite: "多选题", essay: "论述题", code: "代码填空", scenario: "情境题" };

/** 待评判定：与报名结果页的「待批改」口径保持一致。 */
export function isPending(item) {
  if (!item) return false;
  return Boolean(item.needsManualReview || item.gradingStatus === "manual" || item.score == null);
}

export function isGraded(item) {
  return !isPending(item) && (!item.gradingStatus || item.gradingStatus === "auto") && Number.isFinite(item.score);
}

export function scoreRate(item) {
  const max = item.maxScore ?? item.points;
  return isGraded(item) && Number.isFinite(max) && max > 0 && item.score >= 0 && item.score <= max
    ? item.score / max : null;
}

// Compare like question types within one paper. Keep original question numbers for review.
export function paperBreakdown(items) {
  const groups = new Map();
  let excluded = 0;
  items.forEach((item, index) => {
    const rate = scoreRate(item);
    if (rate == null) {
      excluded++;
      return;
    }
    const type = item.type || "其他题型";
    const label = questionTypes[type] ?? type;
    if (!groups.has(type)) groups.set(type, { label, score: 0, max: 0, count: 0, losses: [] });
    const group = groups.get(type);
    group.score += item.score;
    group.max += item.maxScore ?? item.points;
    group.count++;
    if (rate < 1) group.losses.push({ number: index + 1, label, item });
  });
  const types = Array.from(groups.values(), group => ({ ...group, rate: group.score / group.max }));
  types.sort((a, b) => a.rate - b.rate);
  return { types, losses: types.flatMap(group => group.losses), excluded };
}

function round2(value) {
  const number = Number(value);
  if (!Number.isFinite(number)) return 0;
  return Math.round(number * 100) / 100;
}

function scoreText(value) {
  return Number.isFinite(Number(value)) ? round2(value) : "待批改";
}

export function summarizeResult(result) {
  const items = result?.items ?? result?.results ?? [];
  const pendingItems = items.filter(isPending);
  const gradedItems = items.filter((item) => !isPending(item));
  const gradedScore = round2(gradedItems.reduce((sum, item) => sum + (Number(item.score) || 0), 0));
  const gradedMax = round2(
    gradedItems.reduce((sum, item) => sum + (Number(item.maxScore ?? item.points) || 0), 0),
  );
  const gradedCorrect = gradedItems.filter((item) => item.isCorrect === true).length;
  const fullScore = scoreText(result?.fullScore ?? 100);
  const pendingCount = pendingItems.length;

  if (items.length > 0 && pendingCount === items.length) {
    return {
      mode: "pending",
      pendingCount,
      scoreText: "待评",
      correctText: `待评 ${pendingCount}`,
      pendingText: `本卷 ${pendingCount} 题待评，暂不出分`,
    };
  }

  if (pendingCount > 0) {
    return {
      mode: "partial",
      pendingCount,
      scoreText: `已判 ${gradedScore} / ${gradedMax} 分（整卷 ${fullScore}）`,
      correctText: `已判答对 ${gradedCorrect} / ${gradedItems.length}`,
      pendingText: `本卷 ${pendingCount} 题待评，不计入以上已判分数`,
    };
  }

  return {
    mode: "scored",
    pendingCount: 0,
    scoreText: `${scoreText(result?.totalScore)} / ${fullScore}`,
    correctText: `${Number(result?.correctCount ?? 0)} / ${Number(result?.questionCount ?? items.length)}`,
    pendingText: "",
  };
}
