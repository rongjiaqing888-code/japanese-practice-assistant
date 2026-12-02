# 一次性发布到 GitHub Pages（需先 gh auth login）
$ErrorActionPreference = "Stop"
$root = Split-Path $PSScriptRoot -Parent
Set-Location $root

Write-Host ">> 检查 GitHub 登录…" -ForegroundColor Cyan
gh auth status
if ($LASTEXITCODE -ne 0) {
  Write-Host "请先运行: gh auth login" -ForegroundColor Yellow
  exit 1
}

$git = Get-Command git -ErrorAction SilentlyContinue
if (-not $git) {
  Write-Host "未找到 git。请安装 Git for Windows 后重开终端: winget install Git.Git" -ForegroundColor Yellow
  exit 1
}

if (-not (Test-Path .git)) {
  git init -b main
}

git add -A
$status = git status --porcelain
if ($status) {
  git commit -m "Publish Japanese practice web app and desktop project"
}

$repoName = "japanese-practice-assistant"
$owner = (gh api user -q .login)
$remote = git remote get-url origin 2>$null
if (-not $remote) {
  Write-Host ">> 创建 GitHub 仓库 $owner/$repoName …" -ForegroundColor Cyan
  gh repo create $repoName --public --source=. --remote=origin --description "日语修行助手 - 桌面与网页版" --push
} else {
  Write-Host ">> 推送到 origin …" -ForegroundColor Cyan
  git push -u origin main
}

Write-Host ">> 启用 GitHub Pages（GitHub Actions）…" -ForegroundColor Cyan
gh api "repos/$owner/$repoName/pages" -X PUT -f build_type=workflow 2>$null

Write-Host ""
Write-Host "完成。等待 1–3 分钟 Actions 部署后访问：" -ForegroundColor Green
Write-Host "https://$owner.github.io/$repoName/" -ForegroundColor Green
Write-Host "可将此链接发到 LINE。" -ForegroundColor Green