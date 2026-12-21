# 수유실 자료를 PC에서 갱신한다(GitHub Actions 는 운영사 서버가 막아 쓸 수 없다).
# 사용: 저장소 루트에서  .\tools\update-nursing.ps1   → 인증키를 묻는다(화면에 보이지 않고, 기록에 남지 않는다).
# 끝나면 바뀐 파일만 보여 준다. 커밋·푸시는 직접 한다.
$ErrorActionPreference = "Stop"
$s = Read-Host "수유정보 알리미 인증키" -AsSecureString
$env:SOOYUSIL_API_KEY = [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($s))
try {
  Push-Location (Join-Path $PSScriptRoot "..")
  node scripts/fetch-nursing.mjs
  if ($LASTEXITCODE -ne 0) { throw "수집 실패(위 메시지 확인)" }
  git status --short docs/nursing-rooms.json
  Write-Host "바뀐 게 있으면: git add docs/nursing-rooms.json; git commit -m 'data: nursing-rooms.json 갱신'; git push"
} finally {
  Pop-Location -ErrorAction SilentlyContinue
  Remove-Item Env:SOOYUSIL_API_KEY -ErrorAction SilentlyContinue
}
