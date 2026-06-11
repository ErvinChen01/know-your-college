# 数据源注册表维护

## 适用场景

- 新增数据源。
- 新增或修改本地数据文件。
- 新增查询脚本、采集脚本或校验命令。
- 检查某模块当前接入状态和证据层级。

## 总账文件

`references/source-registry.csv` 是唯一数据源总账。新增数据文件或脚本前，先登记或更新这张表。

核心字段：

```csv
source_id,module,title,source_type,evidence_level,status,update_cadence,local_coverage,local_files,query_scripts,ingest_scripts,validation_commands,primary_url,license_policy,freshness_note,next_action,notes
```

字段口径：

- `source_id`：稳定英文 snake_case，不随文件名变化。
- `module`：可多值，用 `;` 分隔。
- `status`：`implemented`、`implemented_partial`、`live_query`、`planned`、`optional`。
- `local_files` / `query_scripts`：可多值，用 `;` 分隔。
- `validation_commands`：只放不会改文件的查询/校验命令。
- `license_policy`：`official_public`、`third_party_restricted`、`project_created`、`unknown`。
- `notes`：只写口径限制，不塞过长采集过程。

## 查询命令

```bash
python3 scripts/query_source_registry.py --module admission_reference
python3 scripts/query_source_registry.py --module city_context
python3 scripts/query_source_registry.py --script query_postgraduate_development
python3 scripts/query_source_registry.py --module graduate_development
python3 scripts/query_source_registry.py --license-policy unknown
python3 scripts/query_source_registry.py --check-links-missing
```

## 维护要求

- planned 数据源不能在 README/SKILL 中写成已接入。
- optional / legacy 数据源不能写成主流程默认能力。
- 第三方或转载来源只记录来源和授权风险，不重新授权原始数据。
- 本地结构化文件必须有对应查询脚本或明确说明为什么没有。
- 每个 implemented/implemented_partial 来源至少应有一个 `validation_commands`。
- 联网查询路线必须在输出中列出实际使用的来源名称、URL、年份/日期和口径；注册表中的 live_query 记录只描述查询方法，不替代单次回答的来源引用。
