@echo off
setlocal enabledelayedexpansion

:: Check if yt-dlp is available
where yt-dlp >nul 2>&1
if errorlevel 1 (
    echo Warning: yt-dlp not found in PATH. Please install yt-dlp or ensure it's available.
    echo You can install it via: pip install yt-dlp
    echo.
)

:: Check if curl is available
where curl >nul 2>&1
if errorlevel 1 (
    echo Warning: curl not found in PATH. Please install curl or ensure it's available.
    echo.
)

:: Ask for YouTube URL
set /p YT_URL=Enter YouTube URL:
if "%YT_URL%"=="" (
    echo No URL provided. Exiting.
    goto :eof
)

:: Define paths
set "BACKEND_DIR=%~dp0"
set "TEMP_DIR=%BACKEND_DIR%temp_download"
set "CLIPS_DIR=%BACKEND_DIR%clips"
if not exist "%TEMP_DIR%" mkdir "%TEMP_DIR%"
if not exist "%CLIPS_DIR%" mkdir "%CLIPS_DIR%"

:: Download video using yt-dlp
echo.
echo Downloading video from YouTube...
yt-dlp --format "best[ext=mp4]/best" --output "%TEMP_DIR%\video.%%(ext)s%" "%YT_URL%"
if errorlevel 1 (
    echo.
    echo Error: Failed to download video from YouTube.
    echo Possible reasons:
    echo   - Video is unavailable or region-restricted
    echo   - Video requires login or age verification
    echo   - No suitable format found
    echo   - Network issues
    echo.
    goto :cleanup
)

:: Find the downloaded video file (since extension may vary)
set "DOWNLOADED_FILE="
for %%F in ("%TEMP_DIR%\video.*") do set "DOWNLOADED_FILE=%%F"
if not defined DOWNLOADED_FILE (
    echo.
    echo Error: No video file found after download.
    goto :cleanup
)
echo.
echo Downloaded file: !DOWNLOADED_FILE!

:: Upload the video to the server
echo.
echo Uploading video to server (http://localhost:5000/upload)...
curl -s -X -F "video=@!DOWNLOADED_FILE!" http://localhost:5000/upload > "%TEMP_DIR%\response.json" 2> "%TEMP_DIR%\curl_error.txt"
if errorlevel 1 (
    echo.
    echo Error: Failed to upload video to server.
    echo Make sure the Flask server is running on localhost:5000.
    echo Type the following in a separate command prompt window:
    echo   cd "C:\Users\Sandeep Suresh\video_clip_generator\backend"
    echo   python app.py
    echo.
    goto :cleanup
)

:: Check if server returned an error
type "%TEMP_DIR%\response.json" | findstr /i ""error"" >nul
if not errorlevel 1 (
    echo.
    echo Error from server:
    type "%TEMP_DIR%\response.json"
    echo.
    goto :cleanup
)

:: Parse the JSON response using PowerShell
echo.
echo Processing response...
powershell -NoProfile -Command "& {
    try {
        $json = Get-Content '%TEMP_DIR%\response.json' -Raw | ConvertFrom-Json
        if ($json.error) {
            Write-Error `nError from server: $($json.error)
            exit 1
        }
        Write-Host `n=== SUCCESS ===`n -ForegroundColor Green
        Write-Host \"Description: $($json.description)\" -ForegroundColor Yellow
        Write-Host `nHashtags: $($json.hashtags)`n -ForegroundColor Yellow
        Write-Host \"Clip URLs:`n\" -ForegroundColor Yellow
        $i = 1
        foreach ($url in $json.clips) {
            Write-Host \"  Clip $i: $url\" -ForegroundColor Cyan
            $i++
        }
        // Download clips to clips folder
        Write-Host `nDownloading clips to: %CLIPS_DIR%` -ForegroundColor Green
        $clipDir = \"%CLIPS_DIR%\"
        foreach ($url in $json.clips) {
            $fileName = [System.IO.Path]::GetFileName($url)
            $dest = Join-Path $clipDir $fileName
            $fullUrl = \"http://localhost:5000$url\"
            try {
                Invoke-WebRequest -Uri $fullUrl -OutFile $dest -ErrorAction Stop
                Write-Host \"  Downloaded: $fileName\" -ForegroundColor Green
            } catch {
                Write-Warning \"  Failed to download $fileName: $($_.Exception.Message)\"
            }
        }
    } catch {
        Write-Error `nError processing response: $($_.Exception.Message)
        exit 1
    }
}"
if errorlevel 1 (
    echo.
    echo Error: Failed to process server response.
    echo Check the server logs for more details.
    goto :cleanup
)

:: Cleanup temp files
:cleanup
if exist "%TEMP_DIR%" rmdir /s /q "%TEMP_DIR%"
echo.
echo Process complete!
echo Any downloaded clips are saved in: %CLIPS_DIR%
echo.
endlocal