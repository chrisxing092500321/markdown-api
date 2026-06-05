# 部署指南

## 方案 A：ngrok（最快 · 0 分钟上线）

适合：立刻演示、测试。**缺点**：免费版 URL 每次重启变。

```powershell
# 1. 下载 ngrok：https://ngrok.com/download
# 2. 本地启动服务
cd ~/markdown-api
$env:ADMIN_PASSWORD = "你的强密码"
python app.py

# 3. 另开终端，暴露到公网
ngrok http 8000
```

公网 URL 类似 `https://xxx.ngrok-free.app` → 直接用。

---

## 方案 B：Railway（推荐 · 5 分钟）

适合：正式上线，免费额度够用。

### Step 1：推送 GitHub
```bash
cd ~/markdown-api
git init
git add .
git commit -m "Markdown API v2"
gh repo create markdown-api --public --push
# 或手动创建 repo 然后 git push
```

### Step 2：连接 Railway
1. 打开 https://railway.app → GitHub 登录
2. New Project → Deploy from GitHub repo
3. 选你的 `markdown-api` 仓库
4. 添加环境变量：`ADMIN_PASSWORD` = 你的强密码
5. Railway 自动检测 Dockerfile 并部署

### Step 3：获取 URL
部署完成后 Railway 给 `https://xxx.up.railway.app`。

---

## 方案 C：Render（备选）

1. https://render.com → GitHub 登录
2. New Web Service → 连接你的 repo
3. Runtime: Docker
4. 环境变量：`ADMIN_PASSWORD` = 强密码
5. Deploy

---

## 部署后验证

```bash
# 替换为你的 URL
BASE=https://your-app.up.railway.app

# 健康检查
curl $BASE/health

# 生成 API Key（用你设的 ADMIN_PASSWORD）
curl -X POST $BASE/admin/keys \
  -H "Content-Type: application/json" \
  -H "X-Admin-Key: 你的ADMIN_PASSWORD" \
  -d '{"tier":"free","label":"first-user"}'

# 测试转换
curl -F "file=@test.html" \
  -H "X-API-Key: mk_xxx" \
  $BASE/convert
```
