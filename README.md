# Markdown API — 任意文件 → Markdown

上传 PDF / Word / PPT / 图片 / 音频 / HTML，返回干净 Markdown。

## 功能

- 🔑 **API Key 鉴权** — Free / Pro / Team 三级
- ⏱️ **内置限流** — Free 100次/月自动封顶，Pro 无限
- 🖥️ **管理后台** — `/admin` 生成/删除 Key，看用量
- 📄 **可视化界面** — 首页拖拽上传，即时转换
- 💰 **零依赖部署** — JSON 文件当数据库，无需 PostgreSQL

## 快速启动

```bash
pip install -r requirements.txt
ADMIN_PASSWORD=your-secret python app.py
```

打开 http://localhost:8000

## 部署

```bash
# Railway / Render / Fly.io 一键部署
# 环境变量：ADMIN_PASSWORD（设个强的）

railway up
```

## API 用法

```bash
# 获取 Free Key（首页点按钮，或用 admin 生成）
curl -X POST http://localhost:8000/convert \
  -H "X-API-Key: mk_xxx" \
  -F "file=@document.pdf"

# 查询用量
curl http://localhost:8000/v1/me -H "X-API-Key: mk_xxx"
```

## 变现路径

| 步骤 | 做什么 | 时间 |
|------|--------|------|
| 1 | 部署上线，推广免费版 | 今天 |
| 2 | Gumroad 上架 Pro（$9/月） | 本周 |
| 3 | Admin 手动生成 Pro Key 发给付费用户 | 本周 |
| 4 | 自动发货（Gumroad webhook → 自动生成 Key） | 下周 |

## 定价

| 层 | 价格 | 次数 | 文件上限 |
|----|------|------|----------|
| Free | $0/月 | 100 | 10 MB |
| Pro | $9/月 | ∞ | 100 MB |
| Team | $49/月 | ∞ | 自定义 |

## Admin 后台

访问 `/admin`，输入 `ADMIN_PASSWORD`：
- 生成 Free / Pro Key
- 查看所有 Key 和本月用量
- 删除 Key
