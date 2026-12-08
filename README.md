![亲子手绘作业助手](assets/banner.png)

# 亲子手绘作业助手（Kids Craft Homework Assistant）

一个面向幼儿园与小学生家长的 **AI Agent Skill**，协助高效完成绘画、剪贴画、手抄报、主题海报与亲子手工作业——从自动解读老师作业通知，到生成适龄亮彩手绘参考稿与浅灰细线临摹线稿，再到按目标纸张尺寸严格 **1:1 真实物理尺寸拆解排版**、经拼合还原校验后导出可打印 PDF。

> An AI Agent Skill that helps parents of kindergarten and elementary school kids create vibrant, age-appropriate hand-drawn art designs, light-gray tracing line art (with blank text zones by default), and exact **1:1 millimeter-scale** cut-and-paste printable PDFs packed for home printers with mandatory assembly verification.

---

## 核心能力

- **自动解读作业要求**：直接发一段文字，或上传老师发的作业通知截图，自动提取主题、必含元素、孩子年龄段及目标纸张尺寸与方向（A4、A3、8K、4K 或自定义尺寸）。
- **适龄亮彩可爱手绘总稿**：拒绝沉闷商务风，坚持纯白底色 + 鲜亮高饱和童趣配色与可爱手绘轮廓，支持多轮打磨直到满意再进入下一步。
- **可选浅灰细线临摹线稿**：一键生成极细浅灰线稿版（`#B5B5B5`–`#C8C8C8`，文字区默认留空），方便孩子打印后直接描线、涂色或对照临摹。
- **1:1 真实物理尺寸拆件排版**：
  - 严格按目标成品纸张（如 A3 `420×297mm`、8K、4K）真实毫米尺寸拆解独立剪贴组件，绝不强行缩小；
  - 自动排布到家用打印纸（默认 A4，安全边距 10mm），附带编号标签、轻灰剪裁虚线与 **`10cm` 校准标尺**；
  - 超过单张打印纸幅面的大组件自动切块，并附带 **10mm 粘贴重叠区** 与对齐标记；
  - 支持「打印文字」或「留空给孩子手写」自由选择。
- **强制拼合还原校验（Reconstruction Gate）**：导出最终 PDF 前，仅用实际待打印素材按最终打印尺寸重新拼回虚拟成品纸，逐项核对比例、完整性、安全边距与文字留空无误后再交付。
- **多环境优雅降级**：内置零第三方依赖的 Python 排版脚本 [scripts/craft_layout.py](scripts/craft_layout.py)，同时兼容无 Python 环境的纯 HTML `@page` 精确毫米打印导出。

---

## 工作流一览

```text
[1. 需求解析] → [2. 彩色总稿打磨] → [3. 交付形态选择（线稿 / 打印）]
                                             ↓（需要剪贴打印）
[6. 精确尺寸 PDF 交付] ← [5. 拼合还原校验] ← [4. 确认文字与打印纸 + 1:1 拆件排版]
```

---

## 安装方式

### 方式一：让 AI 帮你自动安装（推荐，零门槛）

直接复制下面这句话，发送给你正在使用的 AI 助手（如 Claude Code、Antigravity、Codex、Cursor 等支持 Skill 的工具），AI 会自动帮你完成下载与配置：

```text
请帮我下载并安装这个技能（Skill）：https://github.com/jieqinghua/kids-craft-homework
```

安装完成后，直接发送孩子的作业要求或老师通知截图即可开始使用。

### 方式二：手动安装

1. **下载压缩包导入**：点击本页面右上角的 **Code → Download ZIP** 下载并解压，将整个 `kids-craft-homework` 文件夹导入或复制到你的 AI 工具的 Skills 目录中。
2. **命令行安装**（适合习惯终端的用户）：

```bash
# 一键安装
npx skills add jieqinghua/kids-craft-homework
```

或按工具手动克隆到对应目录：

```bash
# Claude Code
git clone https://github.com/jieqinghua/kids-craft-homework.git ~/.claude/skills/kids-craft-homework

# Codex
git clone https://github.com/jieqinghua/kids-craft-homework.git ~/.codex/skills/kids-craft-homework

# Antigravity / Gemini
git clone https://github.com/jieqinghua/kids-craft-homework.git ~/.gemini/config/skills/kids-craft-homework
```

---

## 使用示例

安装后，直接向你的 AI 助手发送类似需求即可自动触发：

- 「帮我做一份小学二年级《小小人民币，大大世界》A3 横版手抄报，要活泼可爱一点，最后帮我拆成 A4 可打印剪贴素材和临摹线稿。」
- 「这是老师刚发的手工作业通知截图（附截图），孩子幼儿园大班，目标纸张是 8K 竖版，帮我先出个彩色设计稿。」
- 「帮我设计一张三年级『世界地球日』环保主题 A4 绘画作业参考图，再给我一份浅灰细线临摹线稿，文字留空让孩子自己写。」

---

## 目录结构

```text
kids-craft-homework/
├── SKILL.md                          # 核心 Skill 指令与六步工作流规范
├── references/
│   ├── paper-and-age-specs.md        # 纸张规格（A4/A3/8K/4K）、分龄设计准则与线稿规范
│   ├── hand-drawn-svg-guide.md       # 无生图模型时的手绘风 SVG 备选绘制指南
│   └── print-and-verify-spec.md      # 1:1 毫米拆件排版、拼合校验与 PDF 交付规范
├── scripts/
│   └── craft_layout.py               # 零依赖 Python 2D 排版、超幅面切块与校验引擎
├── assets/
│   └── banner.png                    # 项目宣传图
├── README.md
└── LICENSE
```

---

## License

[MIT](LICENSE)
