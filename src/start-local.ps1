# Run with: powershell -ExecutionPolicy Bypass -File src/start-local.ps1
# The API key is never written to a file or echoed; it exists only in this process.
Set-Location $PSScriptRoot
$answer = Read-Host 'Enable optional Gemini-assisted extraction? (y/N)'
if ($answer -eq 'y') {
    $secret = Read-Host 'Enter Gemini API key (hidden)' -AsSecureString
    $ptr = [System.Runtime.InteropServices.Marshal]::SecureStringToBSTR($secret)
    try { $env:GEMINI_API_KEY = [System.Runtime.InteropServices.Marshal]::PtrToStringBSTR($ptr) }
    finally { [System.Runtime.InteropServices.Marshal]::ZeroFreeBSTR($ptr) }
}
Write-Host 'Open http://127.0.0.1:8765 after the server starts. Press Ctrl+C to stop.'
try { python app.py } finally { Remove-Item Env:GEMINI_API_KEY -ErrorAction SilentlyContinue }
