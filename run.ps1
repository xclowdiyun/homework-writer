# Homework Writer 一键启动脚本
# 双击 start.cmd，或在项目目录执行：powershell -ExecutionPolicy Bypass -File .\run.ps1
# 这个窗口就是服务本身：Ctrl+C 或直接关窗口，服务立即停止，不会在后台残留。

$ErrorActionPreference = 'Stop'
Set-Location -Path $PSScriptRoot

$python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (-not (Test-Path $python)) {
    Write-Host '没有找到 .venv，请先按 README 第 2 节创建虚拟环境并安装依赖。' -ForegroundColor Red
    Read-Host '按回车关闭窗口'
    exit 1
}

Write-Host ''
Write-Host 'Homework Writer 正在启动……' -ForegroundColor Cyan
Write-Host '电脑访问：http://127.0.0.1:8000'
Write-Host '手机访问：http://<这台电脑的局域网 IP>:8000（ipconfig 查看 WLAN IPv4）'
Write-Host '停止服务：按 Ctrl+C，或直接关闭这个窗口。' -ForegroundColor Yellow
Write-Host ''

try {
    & $python -m app.main
}
finally {
    Write-Host ''
    Write-Host '服务已停止，端口 8000 已释放。' -ForegroundColor Yellow
    Read-Host '按回车关闭窗口'
}