# 本地材料核对与断点

以下命令在技能根目录执行，示例绝对路径换为作者项目内的实际路径。Python 3.9+，除可选 PDF 初筛外仅用标准库。工具不读浏览器、不访问网络、不修改投稿系统。工作目录含稿件与个人信息，不放进技能、分享包、版本库或上传列表。

## 建立本次版本

    python3 scripts/submission.py prepare /project/check-v1 /project/current.zip --platform EM --journal 'Example Journal'

来源为只含当前材料的单层文件夹或 ZIP；平台为 EM、ScholarOne 或 Other。工作目录必须新建且在来源之外。压缩包按文件名展开，不能重名。总量上限 512 MiB。可追加 --main 'Article.docx' 和 --cover 'Letter.docx' 指定确切文件名（不含目录）。有多个主稿或多封投稿信时，先分开版本，勿自行删除原件。

- packet.json 是固定清单，包含文件类别、SHA-256、候选字段和需复核事项。files/ 只暂存识别出的主稿、投稿信和图，不等于获准上传。Review locally 不暂存。核对原文、扩展名、内容、格式和页面要求，逐个选定。独立标题页、LaTeX 源包、表格、回复信和补充材料另列清单，人工核对并计入实际投稿；不可为通过工具而删去网页上的附件。
- 仅 DOCX 主文档正文支持自动提取。标题取首段，章节通常只取首个内容段，段号按非空段计；多段摘要、脚注、作者单位、盲审及基金均需查原文。摘要按空白估算词数，以期刊规则为准。
- 不直接改 packet.json。用 expected.json 单独保存从原稿和作者答复核准的更正或额外字段，如 {"authors":["Example Author"],"funding":[] }。可补正 title、abstract、corresponding_email；平台、期刊、文件改变需新建版本。

## 记录及恢复

    python3 scripts/submission.py record /project/check-v1 --stage files --draft DEMO-17 --status 'Incomplete' --note '已回读附件类别，尚未核对问卷'
    python3 scripts/submission.py check /project/check-v1

progress.jsonl 仅追加短记录和 UTC 时间。阶段：identified、files、questionnaire、metadata、proof、handoff、pending、submitted、unknown。未分配稳定编号时用 unassigned，取得后填写固定草稿标识；正式稿号如有变化另记在备注中。状态写页面原文，不记链接、令牌、口令或个人详情。提交结果不明时记录 unknown，查官网再决定。恢复先看 last、changed_local 及 checkpoint_stale，随后重新核对线上记录。工具只比对暂存文件与清单；来源更新需重新准备，不能靠旧断点判定已上传。

## 比对页面

回读已保存的页面，独立写入 observed.json，不能从本地预期值复制。下面仅演示结构：

```json
{
  "journal":"Example Journal", "platform":"EM",
  "title":"Example title", "abstract":"Example abstract.",
  "corresponding_email":"author@example.org",
  "authors":["Example Author"], "funding":[],
  "files":[
    {"name":"Article.docx","kind":"Manuscript"},
    {"name":"Letter.docx","kind":"Cover Letter"},
    {"name":"Fig1.tif","kind":"Figure"}
  ]
}
```

    python3 scripts/submission.py check /project/check-v1 --observed /project/observed.json --expected /project/expected.json

无补正字段则省略 --expected。只自动比较默认字段和 expected 中明确列出的字段；额外数组与对象按结构严格比较，人员列表按顺序。看不到的值省略并明确未核实。按网页顺序将附件类别映射到示例名称；其他类别保留原名，逐项解释差异。只有确实核实线上原文件的散列值时才给附件增加 sha256；version_unverified 表示版本尚未证实。名称和大小相同也需看内容。

    python3 scripts/submission.py check /project/check-v1 --proof /project/system-proof.pdf

可选 pypdf 仅检索题名和通讯邮箱文本，不能判定版式、匿名或版本正确。盲审时出现邮箱尤其要查。未传 --observed 不做线上字段比较。check 返回 2 代表缺项、差异或断点过期，1 代表输入或运行错误，0 仅代表已比项目未触发差异。始终另查 packet_review、未核实文件、PDF 结果与表单，不能据此自动批准。
