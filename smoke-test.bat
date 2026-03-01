@echo off
setlocal

set "BASE_URL=%~1"
if "%BASE_URL%"=="" set "BASE_URL=http://127.0.0.1:8000"

echo Running smoke tests against %BASE_URL%

powershell -NoProfile -Command "try { $h = Invoke-RestMethod -Method Get -Uri '%BASE_URL%/health' -TimeoutSec 10; Write-Host ('[OK] /health -> status=' + $h.status + ', model_loaded=' + $h.model_loaded) } catch { Write-Host '[FAIL] /health'; Write-Host $_.Exception.Message; exit 1 }"
if errorlevel 1 exit /b 1

powershell -NoProfile -Command "try { $m = Invoke-RestMethod -Method Get -Uri '%BASE_URL%/models/current' -TimeoutSec 10; Write-Host '[OK] /models/current'; if ($null -eq $m.model) { Write-Host '      No model loaded yet (this is valid before download/load).' } else { Write-Host ('      Loaded model repo_id=' + $m.model.repo_id) } } catch { Write-Host '[FAIL] /models/current'; Write-Host $_.Exception.Message; exit 1 }"
if errorlevel 1 exit /b 1

echo Smoke test passed.
exit /b 0
