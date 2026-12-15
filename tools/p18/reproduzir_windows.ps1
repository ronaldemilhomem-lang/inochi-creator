param([Parameter(Mandatory=$true)][string]$Pasta)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName PresentationCore,WindowsBase
$falhas = @()
foreach ($modelo in @('Aka','Midori')) {
    $gif = [System.Windows.Media.Imaging.GifBitmapDecoder]::new(
        [Uri]::new((Resolve-Path "$Pasta/$modelo.gif").Path),
        [System.Windows.Media.Imaging.BitmapCreateOptions]::PreservePixelFormat,
        [System.Windows.Media.Imaging.BitmapCacheOption]::OnDemand)
    if ($gif.Frames.Count -ne 1440) { throw "GIF $modelo com contagem inesperada." }
    foreach ($i in 0,720,1439) {
        $frame = $gif.Frames[$i]
        $stride = [int][Math]::Ceiling($frame.PixelWidth * $frame.Format.BitsPerPixel / 8)
        $pixels = New-Object byte[] ($stride * $frame.PixelHeight)
        $frame.CopyPixels($pixels,$stride,0)
    }
    Write-Output "WIC $modelo GIF: 1440 quadros, 3 quadros decodificados."

    $player = [System.Windows.Media.MediaPlayer]::new()
    $dispatcher = [System.Windows.Threading.Dispatcher]::CurrentDispatcher
    $loop = [System.Windows.Threading.DispatcherFrame]::new()
    $timer = [System.Windows.Threading.DispatcherTimer]::new()
    $timer.Interval = [TimeSpan]::FromMilliseconds(250)
    $clock = [Diagnostics.Stopwatch]::StartNew()
    $state = @{ opened=$false; ended=$false; error=''; position=0.0 }
    $player.add_MediaOpened({
        $state.opened = $true
        $player.Play()
    })
    $player.add_MediaFailed({ param($s,$e)
        $state.error = $e.ErrorException.Message
        $loop.Continue = $false
    })
    $player.add_MediaEnded({ $state.ended = $true; $loop.Continue = $false })
    $timer.add_Tick({
        $state.position = [Math]::Max($state.position,$player.Position.TotalSeconds)
        if ($clock.Elapsed.TotalSeconds -gt 100) { $loop.Continue = $false }
    })
    try {
        $player.Volume = 0
        $player.Open([Uri]::new((Resolve-Path "$Pasta/$modelo.mp4").Path))
        $timer.Start()
        [System.Windows.Threading.Dispatcher]::PushFrame($loop)
        if (!$state.opened -or !$state.ended -or $state.position -lt 59 -or
            $player.NaturalVideoWidth -ne 688 -or $player.NaturalVideoHeight -ne 610) {
            throw ("MP4 {0}: abriu={1}, terminou={2}, posicao={3}s, erro={4}" -f
                $modelo,$state.opened,$state.ended,$state.position,$state.error)
        }
        Write-Output "WPF $modelo MP4: 688x610, reproducao chegou ao fim."
    } catch {
        $falhas += $_.Exception.Message
        Write-Warning $_.Exception.Message
    } finally {
        $timer.Stop()
        $player.Close()
    }
}
if ($falhas.Count) { throw ($falhas -join [Environment]::NewLine) }
