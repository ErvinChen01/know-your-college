# 学校身份、层次与最新性核验

## 适用场景

- “XX 大学怎么样？”的身份核验阶段。
- “这个学校改名了吗 / 新增了吗 / 撤销了吗？”
- 查询主管部门、所在地、办学层次、学校标识码。
- 判断是否为“双一流”建设高校或有建设学科。
- 查询学校是否具有推免资格，以及硕博授权点、研究生培养入口。

## 查询顺序

1. 先查教育部高校名单本地快照和官方增量。
2. 再查第一轮和第二轮“双一流”名单。
3. 查推免资格年度快照；若用户问“最新”“当前”“今年”或名单年份之后的问题，再联网核验研招网。
4. 若用户问“最新”“2026”“新增/撤销/更名”，再联网核验教育部、省级主管部门、阳光高考或学校官网正式文件。
5. 第三方网页只能作为临时提示，不替代官方正式文件。

## 学校身份查询

```bash
SCRIPT="scripts/query_institution.py"

python3 $SCRIPT --name <学校名称>
python3 $SCRIPT --province 浙江省 --level 本科
python3 $SCRIPT --name 重庆三峡学院 --include-superseded
python3 $SCRIPT --name <学校名称> --format json
```

口径：

- 教育部全国高等学校名单本地快照，截至 2025 年 6 月 20 日，覆盖普通高等学校 2919 所、成人高等学校 248 所。
- `institution-updates.csv` 保存教育部单项官方增量，用于覆盖年度名单后的正式设置、更名、转设文件。

## 双一流查询

```bash
SCRIPT="scripts/query_double_first_class.py"

python3 $SCRIPT --school <学校名称>
python3 $SCRIPT --school <学校名称> --round 第一轮
python3 $SCRIPT --subject 计算机科学与技术
python3 $SCRIPT --province 浙江省 --round 第二轮
python3 $SCRIPT --self-determined
```

口径：

- 第一轮“双一流”建设高校及建设学科名单发布于 2017 年 9 月 21 日，覆盖 140 所建设高校。
- 第二轮发布于 2022 年 2 月 14 日，覆盖 147 所建设高校。
- 两轮共 287 条记录。
- 查询 renamed school 时，输出当前官方名称，并保留旧名/别名说明，推荐格式：`原名（规范：现名）`。

## 推免资格与研究生培养入口

推免资格是学校层面的年度资格信号，可作为学校层次的扩展证据；它不能等同于推免率、保研比例、保研去向或拟录取去向。本地推免名单只代表名单年份的公开口径；回答“当前是否有推免资格”“最新推免名单”“2026 推免资格”等现行问题时，必须联网核验研招网或教育部/研招网相关页面。

硕博授权点、招生目录、国家线、复试线、推免制度细则、学校研究生院/研招办公示不在本地镜像；使用入口后必须联网核验官方页面。具体学科授权点问题可交叉到 [modules/major_discipline.md](major_discipline.md)，但不能把授权点直接写成本科专业强弱。

```bash
python3 scripts/query_postgraduate_development.py --school <学校名称>
python3 scripts/query_postgraduate_development.py --school <学校名称> --portals
python3 scripts/query_postgraduate_development.py --school <学校名称> --degree-level 博士
python3 scripts/query_postgraduate_development.py --point <学科名称> --degree-level 博士 --limit 10
```

口径：

- 推免资格高校名单按 L2 处理；本地快照只代表名单年份。
- 硕博学位授权点按 L1 官方来源优先，但不使用本地快照；必须联网核验教育部/国务院学位委员会年度授权点审核、动态调整、撤销和增设名单。
- 招生目录、国家线、复试线和校方研究生政策属于动态项；回答时必须列出实际使用的来源名称、URL、年份/日期和口径。

## 输出要求

- 学校身份、规范名称、所在地、主管部门、办学层次、双一流优先按 L1 事实处理；推免资格按名单年份作为 L2 学校层次扩展证据。
- 若未命中“双一流”，表述为“未在本地双一流名单中查到”，不要扩写成学校弱。
- 若未命中推免资格年度快照，表述为“未在本地名单年份快照中查到”，不要扩写成学校弱；如需当前结论，继续联网核验研招网。
- 更名/新增/撤销问题必须说明当前使用的是本地快照、官方增量还是联网核验结果。
