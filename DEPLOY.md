# GitHub Pages 部署说明

## 一次性配置（GitHub 网站）

1. 把本仓库推送到 GitHub（见下文命令）。
2. 打开仓库 **Settings → Pages → Build and deployment**。
3. **Source** 选择 **Deploy from a branch**。
4. **Branch** 选 **gh-pages** / **/(root)**，保存。（Actions 成功跑完后会出现 gh-pages 分支）
4. 推送后等待 **Actions** 里 `Deploy web to GitHub Pages` 变绿。

## 访问地址

- 项目页：`https://<你的用户名>.github.io/japanese-practice-assistant/`
- 把该链接发到 LINE 即可。

## 本地推送（安装 Git 后）

```powershell
cd C:\Users\RONGJIAQING\japanese-practice-assistant
git init -b main
git add .
git commit -m "Add web app and GitHub Pages workflow"
git remote add origin https://github.com/<你的用户名>/japanese-practice-assistant.git
git push -u origin main
```

若 GitHub 上还没有仓库：在 github.com 点 **New repository**，名称 `japanese-practice-assistant`，不要勾选 README。