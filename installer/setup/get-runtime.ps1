# Downloads the Python runtime for Secure Coaching Session AI Transcription and checks its signature.
# Setup.exe runs this with PCT_DEST set to the install folder. It is passed to PowerShell as
# text, not run as a script file, so the computer's script execution policy does not block it.

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$ver = '3.12.10'
$zipName = "python-$ver-embed-amd64.zip"
$url = "https://www.python.org/ftp/python/$ver/$zipName"
$dest = $env:PCT_DEST
$runtime = Join-Path $dest 'runtime'
$work = Join-Path $dest 'runtime.new'
$zip = Join-Path $env:TEMP $zipName
try {
    [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
    Invoke-WebRequest -UseBasicParsing -Uri $url -OutFile $zip
    if (Test-Path -LiteralPath $work) { Remove-Item -LiteralPath $work -Recurse -Force }
    Expand-Archive -LiteralPath $zip -DestinationPath $work -Force
    Remove-Item -LiteralPath $zip
    foreach ($f in 'python.exe', 'pythonw.exe', 'python312.dll') {
        $s = Get-AuthenticodeSignature -LiteralPath (Join-Path $work $f)
        if ($s.Status -ne 'Valid' -or $s.SignerCertificate.Subject -notmatch 'Python Software Foundation') {
            throw "the signature check failed for $f, so it was not installed."
        }
    }
    Set-Content -LiteralPath (Join-Path $work 'python312._pth') -Encoding Ascii `
        -Value @('python312.zip', '.', 'Lib\site-packages', 'import site')
    if (Test-Path -LiteralPath $runtime) { Remove-Item -LiteralPath $runtime -Recurse -Force }
    Rename-Item -LiteralPath $work -NewName 'runtime'
    Write-Output 'Python runtime: downloaded; its signature (Python Software Foundation) is valid.'
    exit 0
} catch {
    Write-Output ('Python runtime: ' + $_.Exception.Message)
    if (Test-Path -LiteralPath $work) { Remove-Item -LiteralPath $work -Recurse -Force -ErrorAction SilentlyContinue }
    exit 1
}
