param(
    [string]$Message,
    [string]$RepositoryPath = (Join-Path $PSScriptRoot '..'),
    [switch]$NoPause
)

$ErrorActionPreference = 'Stop'
$resultCode = 0
$locationChanged = $false

function Invoke-ProjectGit {
    param([string[]]$GitArguments)
    & git @GitArguments
    if ($LASTEXITCODE -ne 0) {
        throw "Команда git $($GitArguments[0]) завершилась с ошибкой. Отправка остановлена."
    }
}

try {
    if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
        throw 'Git не найден. Установите Git for Windows и повторите запуск.'
    }
    Push-Location -LiteralPath $RepositoryPath
    $locationChanged = $true
    $branch = (Invoke-ProjectGit -GitArguments @('branch', '--show-current')).Trim()
    if (-not $branch) {
        throw 'Текущая ветка не выбрана. Переключитесь на нужную ветку и повторите запуск.'
    }
    $remote = Invoke-ProjectGit -GitArguments @('remote', 'get-url', 'origin')
    Write-Host "Ветка: $branch"
    Write-Host "Репозиторий: $remote"

    $changes = @(Invoke-ProjectGit -GitArguments @('status', '--porcelain'))
    if ($changes.Count -gt 0) {
        Write-Host ''
        Write-Host 'В коммит войдут все изменения проекта, кроме файлов из .gitignore:'
        $changes | ForEach-Object { Write-Host $_ }
        if ([string]::IsNullOrWhiteSpace($Message)) {
            $Message = Read-Host 'Описание коммита (Enter — Обновление проекта)'
        }
        if ([string]::IsNullOrWhiteSpace($Message)) {
            $Message = 'Обновление проекта'
        }
        Invoke-ProjectGit -GitArguments @('add', '--all')
        Invoke-ProjectGit -GitArguments @('commit', '-m', $Message)
    } else {
        Write-Host 'Новых изменений нет. Проверяем отправку существующих коммитов.'
    }

    Invoke-ProjectGit -GitArguments @('push', '--set-upstream', 'origin', $branch)
    Write-Host ''
    Write-Host "Готово. Коммиты отправлены в origin/$branch." -ForegroundColor Green
} catch {
    $resultCode = 1
    Write-Host ''
    Write-Host $_.Exception.Message -ForegroundColor Red
    Write-Host 'Изменения и созданные коммиты сохранены локально. После устранения ошибки повторите запуск.'
} finally {
    if ($locationChanged) { Pop-Location }
    if (-not $NoPause) {
        Write-Host ''
        Read-Host 'Нажмите Enter, чтобы закрыть окно' | Out-Null
    }
}

exit $resultCode
