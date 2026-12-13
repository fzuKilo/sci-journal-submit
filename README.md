# sci-journal-submit · SCI 期刊在线投稿助手

An agent skill for preparing scientific journal submissions, resuming existing drafts, and checking proofs in **Editorial Manager** and **ScholarOne Manuscripts**. Includes Chinese workflow guidance and a local Python tool for file and metadata comparisons.

适用于投稿前核对、网页填表、修回补件和中断后续填。可以只检查本地材料，也可以在作者指定的期刊网站上操作，停在最终批准前。

## 安装 / Install

使用 [Skills CLI](https://skills.sh/docs/cli) 安装到 Codex：

```bash
npx skills add fzuKilo/sci-journal-submit --skill sci-journal-submit -a codex -g
```

其他兼容工具可运行 `npx skills add fzuKilo/sci-journal-submit`，按提示选择。手动安装时，把 [sci-journal-submit](skills/sci-journal-submit) 整个目录复制到 `~/.codex/skills/` 下，开启新会话。

## 使用示例 / Examples

- `$sci-journal-submit 检查我指定的投稿包，列出主稿、投稿信、图件和作者信息的差异。只在本地检查。`
- `$sci-journal-submit 在 Editorial Manager 找到这篇稿件的现有草稿，续填并核对系统 PDF，停在最终批准前。`
- `$sci-journal-submit 在 ScholarOne 核对修回稿是否继承了旧文件，列出需要替换的附件，暂不修改。`
- `$sci-journal-submit Compare the saved draft against the latest manuscript. Report discrepancies without changing the submission.`

## 如何核对

1. 核实期刊、账号、稿件、稿号和当前状态，区分新投、草稿、待批准与修回。
2. 比对标题、摘要、作者顺序、通讯作者、机构、CRediT 贡献、基金、问卷与附件。对照作者答复处理费用、声明与账号移交。
3. 保存后回读网页，核查系统生成的最新审稿文件。正式提交须有明确授权，成功以期刊回执或线上状态为准。

## 运行条件与边界

- 网页操作需要宿主提供可用的浏览器控制能力和作者合法登录。各刊字段可能不同，实际页面和期刊要求优先。
- [本地工具](skills/sci-journal-submit/references/tools.md) 需要 Python 3.9+；PDF 文本初筛可选用 pypdf。脚本不联网，不代替人工校样。请将稿件、账号信息和工作记录保存在自己的私有目录。
- 已在本地材料和模拟表单上验证。未在所有期刊的真实投稿系统上进行端到端测试。本项目与各投稿平台及出版社无隶属关系。

[完整工作流程](skills/sci-journal-submit/SKILL.md) · [Editorial Manager](skills/sci-journal-submit/references/editorial-manager.md) · [ScholarOne](skills/sci-journal-submit/references/scholarone.md)
