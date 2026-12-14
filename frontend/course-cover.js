import { catalogArtwork, publicCoursesById } from "./course-catalog.js";
import { courses } from "./config.js";
import { escape } from "./ui.js";

// The artwork is keyed by the public course ID. Several lessons share a
// short title (Java SE, Spring Boot) but have different objects.
const covers = new Map([
  ["1947866074820304898", ["Transformer", "gold"]],
  ["2014626224582877186", ["算力架构", "blue"]],
  ["2033791137406443522", ["知识图谱", "mint"]],
  ["2047312790451048449", ["模型微调", "violet"]],
  ["2082005650240622594", ["算法引擎", "orange"]],
  ["2033792899345473538", ["LangChain", "aqua"]],
  ["1568473345446907906", ["AI全栈班", "gold"]],
  ["1516829606630928386", ["HTML + CSS", "orange"]],
  ["1517831806391955457", ["jQuery", "blue"]],
  ["1473767670710050817", ["前端框架", "gold"]],
  ["1486870786752380930", ["Vue.js", "mint"]],
  ["1473766052560158722", ["Java SE", "gold"]],
  ["1473766052782456834", ["Java SE", "gold"]],
  ["1473766052836982786", ["Java SE", "gold"]],
  ["1473766052883120130", ["Java SE", "gold"]],
  ["1473766052925063170", ["Java SE", "gold"]],
  ["1473766052967006210", ["Java SE", "gold"]],
  ["1585545070953107457", ["JavaEE", "gold"]],
  ["1528585827788623874", ["JSP+Servlet", "gold"]],
  ["1592816960908980226", ["Spring Boot", "mint"]],
  ["1634784102478721025", ["Spring MVC", "aqua"]],
  ["1473767671007846402", ["Security", "violet"]],
  ["1473767671158841346", ["Spring Cloud", "blue"]],
  ["1594643464903094273", ["Git", "orange"]],
  ["1599714081352347650", ["Elastic", "gold"]],
  ["1623874467156619265", ["微服务", "aqua"]],
  ["1486876139040800770", ["RabbitMQ", "mint"]],
  ["1473767671121092610", ["Redis", "orange"]],
  ["1653295704915972097", ["Linux", "blue"]],
  ["1486879150530101250", ["Docker", "blue"]],
  ["1563481814751252481", ["汽车销售", "blue"]],
  ["1534780243352064002", ["C++银行排队", "gold"]],
  ["1578993769381367809", ["智能停车", "mint"]],
  ["1473767670965903362", ["Spring Boot", "mint"]],
  ["1928275357156421633", ["MySQL", "mint"]],
  ["1473767670588416001", ["JDBC", "gold"]],
  ["1571788819375067138", ["Mybatis-plus", "orange"]],
  ["1507211985778499586", ["每章作业详解", "gold"]],
]);

function coverUrl(cover, baseUrl) {
  if (!cover) return "";
  try {
    const url = new URL(cover, `${baseUrl}/`);
    if (["http:", "https:"].includes(url.protocol)) return url.href;
  } catch {
    // An unusable remote cover falls back to the local artwork.
  }
  return "";
}

export function purchasedCourseCover({ courseId, courseTitle, title, cover }, baseUrl) {
  // Chapter rows and renamed purchases still belong to the same public course.
  const course = publicCoursesById.get(courseId);
  if (course) return courseCover(course);
  return renderCover({ id: courseId, title: courseTitle || title }, coverUrl(cover, baseUrl), "no-referrer");
}

export function courseCover(course) {
  const remote = /^https:\/\//i.test(course.cover) ? course.cover : "";
  return renderCover(course, remote, "strict-origin");
}

function renderCover(course, remote, referrerPolicy) {
  const title = course.title || courses[course.id] || "课程";
  const moduleName = title.match(/^第.+?模块(?=[:：])/u)?.[0];
  const part = title.match(/第.+?部分/u)?.[0];
  const label = moduleName || part || course.job || course.direction || "码聪学";
  const cover = covers.get(course.id);
  const [subject, palette] = cover ?? [title, "gold"];
  const image = cover ? `course-objects/${course.id}.webp` : catalogArtwork(course.id)?.image ?? "chapter.svg";
  const wide = subject.length >= 8 || subject.replace(/[^\x00-\x7f]/g, "aa").length > 9;
  const size = subject.length >= 12 ? "compact" : wide ? "wide" : "";
  return `<span class="catalog-cover cover-${palette}" aria-hidden="true">
    <span class="cover-type"><span>${escape(label)}</span><b class="${size}">${escape(subject)}</b></span>
    <img class="cover-art" src="./assets/${image}" alt="" loading="lazy">
    ${!cover && remote
      ? `<img class="public-cover" src="${escape(remote)}" loading="lazy" referrerpolicy="${referrerPolicy}" alt="">`
      : ""}
  </span>`;
}
