"""各版式实际能显示的条目上限。

前端 SlideView 的切片、PPTX 排版器、AI 讲解的高亮目标三处都依赖这组数字。
只要数据被裁剪到上限以内，前端就不再有"被切片隐藏"的元素，
讲解目标也就一定能在页面上找到，不会出现高亮凭空消失。
"""

# 每页要点（points）可显示条数；0 表示该版式不使用 points
POINT_CAPS = {
    "cover": 0,
    "intro": 3,
    "objectives": 4,
    "concept": 4,
    "bullets": 5,
    "code": 3,
    "result": 4,
    "case": 4,
    "compare": 0,
    "flow": 0,
    "mistakes": 0,
    "exercise": 4,
    "answer": 0,
    "summary": 6,
}

# 逐行解析（steps）只在代码页使用
STEP_CAPS = {"code": 6}

# 代码框可显示行数
CODE_LINE_CAPS = {"code": 14, "result": 8, "case": 10}

FLOW_CAP = 5
ROW_CAP = 5
MISTAKE_CAP = 4
SOLUTION_CAP = 4
