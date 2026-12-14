import { readLocal, removeLocal, writeLocal } from "./config.js";

// The server owns the questions. Keep only the student's inputs and position here.
export function practiceDrafts(owner, sessionType) {
  const key = id => `draft:${JSON.stringify([owner, sessionType, id])}`;
  return {
    save(id, answers, activeQuestion) {
      return writeLocal(key(id), { answers: [...answers], activeQuestion });
    },
    read(id) {
      const saved = readLocal(key(id), null);
      const answers = new Map();
      if (Array.isArray(saved?.answers)) {
        for (const entry of saved.answers) {
          if (!Array.isArray(entry) || typeof entry[0] !== "string") continue;
          const [questionId, value] = entry;
          if (typeof value === "string" || (Array.isArray(value) &&
              value.every(item => typeof item === "string" || Number.isInteger(item)))) {
            answers.set(questionId, value);
          }
        }
      }
      const index = saved?.activeQuestion;
      return { answers, activeQuestion: Number.isInteger(index) && index >= 0 ? index : 0 };
    },
    remove(id) { removeLocal(key(id)); },
  };
}
