// 与 backend/app/limits.py 保持一致：前端预览、PPTX 排版、讲解高亮三处共用同一份显示上限。
// 任何一处单独放宽都会导致高亮框指向页面上不存在的元素。

export const POINT_CAPS: Record<string, number> = {
  cover: 0,
  intro: 3,
  objectives: 4,
  concept: 4,
  bullets: 5,
  code: 3,
  result: 4,
  case: 4,
  compare: 0,
  flow: 0,
  mistakes: 0,
  exercise: 4,
  answer: 0,
  summary: 6,
};

export const STEP_CAPS: Record<string, number> = { code: 6 };

export const CODE_LINE_CAPS: Record<string, number> = { code: 14, result: 8, case: 10 };

export const FLOW_CAP = 5;
export const ROW_CAP = 5;
export const MISTAKE_CAP = 4;
export const SOLUTION_CAP = 4;
