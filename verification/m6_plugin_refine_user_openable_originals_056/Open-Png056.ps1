param([Parameter(Mandatory=$true)][string]$Path)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName PresentationCore
$target = (Resolve-Path -LiteralPath $Path).ProviderPath
$source = [IO.File]::Open($target, [IO.FileMode]::Open, [IO.FileAccess]::Read, [IO.FileShare]::ReadWrite)
try {
    $timer = [Diagnostics.Stopwatch]::StartNew()
    $hash = [Convert]::ToHexString([Security.Cryptography.SHA256]::HashData($source)).ToLowerInvariant()
    $source.Position = 0
    $decoder = [Windows.Media.Imaging.PngBitmapDecoder]::new(
        $source,
        [Windows.Media.Imaging.BitmapCreateOptions]::PreservePixelFormat,
        [Windows.Media.Imaging.BitmapCacheOption]::OnLoad
    )
    $frame = $decoder.Frames[0]
    $bitmap = [Windows.Media.Imaging.FormatConvertedBitmap]::new($frame, [Windows.Media.PixelFormats]::Rgb24, $null, 0)
    $stride = $bitmap.PixelWidth * 3
    $pixels = [byte[]]::new($stride * $bitmap.PixelHeight)
    $bitmap.CopyPixels($pixels, $stride, 0)
    $timer.Stop()
    $identity = [Security.Principal.WindowsIdentity]::GetCurrent()
    [ordered]@{
        path = $target
        sha256 = $hash
        bytes = $source.Length
        width = $bitmap.PixelWidth
        height = $bitmap.PixelHeight
        codec = $decoder.CodecInfo.FriendlyName
        pixel_format = $bitmap.Format.ToString()
        rgb_sha256 = [Convert]::ToHexString([Security.Cryptography.SHA256]::HashData($pixels)).ToLowerInvariant()
        process_id = $PID
        windows_sid = $identity.User.Value
        windows_session = [Diagnostics.Process]::GetCurrentProcess().SessionId
        administrator_token = [Security.Principal.WindowsPrincipal]::new($identity).IsInRole(
            [Security.Principal.WindowsBuiltInRole]::Administrator
        )
        open_and_decode_ns = [long]($timer.Elapsed.TotalMilliseconds * 1000000)
    } | ConvertTo-Json -Compress
}
finally {
    $source.Dispose()
}
