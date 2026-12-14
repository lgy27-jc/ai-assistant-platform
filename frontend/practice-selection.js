const minimum = 45 * 60;
const maximum = 120 * 60;

export function durationText(seconds) {
  const minutes = Math.floor(seconds / 60);
  return [minutes && `${minutes} 分钟`, seconds % 60 && `${seconds % 60} 秒`].filter(Boolean).join(" ") || "0 分钟";
}

// The course endpoint only reports counts. Resolve chapter IDs from this module's videos.
export function practiceChapters(course, videos) {
  const groups = new Map();
  for (const video of videos) {
    const key = video.chapterId || video.chapterTitle || "";
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(video);
  }
  return Array.from(groups.values(), (lessons, index) => {
    const first = lessons[0];
    const label = first.chapterTitle || `第 ${index + 1} 章${first.title ? " · " + first.title : ""}`;
    return {
      courseId: course.courseId,
      courseTitle: course.title,
      cover: course.cover,
      chapterId: first.chapterId || course.courseId,
      title: groups.size > 1 ? `${course.title} · ${label}` : course.title,
      videoCount: lessons.length,
      durationSeconds: lessons.reduce((sum, video) => sum + (Number(video.durationSeconds) || 0), 0),
      videos: lessons.map(({ videoId, title, summary }) => ({ videoId, title, summary })),
    };
  });
}

// Always check positions in the full course, even when search hides intermediate lessons.
export function practiceSelection(videos, checked) {
  const selected = videos.filter(video => checked.has(video.videoId));
  const first = videos.indexOf(selected[0]);
  const last = videos.indexOf(selected.at(-1));
  const continuous = !selected.length || last - first + 1 === selected.length;
  const seconds = selected.reduce((sum, video) => sum + Math.max(0, Number(video.durationSeconds) || 0), 0);
  let hint = "";
  if (!continuous) hint = "请连续选择视频，不能跳过中间的课时。";
  else if (!selected.length) hint = "请连续选择 45–120 分钟的视频";
  else if (seconds < minimum) hint = `还差 ${durationText(minimum - seconds)}，请选够 45 分钟`;
  else if (seconds > maximum) hint = `超出 ${durationText(seconds - maximum)}，请缩减至 120 分钟以内`;
  return { selected, continuous, seconds, hint, valid: !hint };
}
