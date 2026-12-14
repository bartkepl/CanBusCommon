@echo off
rem Uruchamia okno testera zgodnosci canconf jednym kliknieciem (Windows).
rem Za pierwszym razem doinstalowuje brakujace pakiety z requirements.txt,
rem potem startuje GUI bez okna konsoli (pythonw) i zamyka to okno.
setlocal
pushd "%~dp0"

set "PY="
where python >nul 2>nul && set "PY=python"
if not defined PY where py >nul 2>nul && set "PY=py -3"
if not defined PY (
    echo Nie znaleziono Pythona ^(3.10 lub nowszy^). Zainstaluj go z python.org
    echo i zaznacz "Add python.exe to PATH".
    pause
    exit /b 1
)

%PY% -c "import yaml, can" >nul 2>nul
if errorlevel 1 (
    echo Pierwsze uruchomienie: instaluje pakiety z requirements.txt ...
    %PY% -m pip install --user -r requirements.txt
    if errorlevel 1 (
        echo Instalacja pakietow nie powiodla sie.
        pause
        exit /b 1
    )
)

set "PYW="
where pythonw >nul 2>nul && set "PYW=pythonw"
if not defined PYW where pyw >nul 2>nul && set "PYW=pyw -3"
if defined PYW (
    start "" %PYW% -m canconf gui %*
) else (
    %PY% -m canconf gui %*
)
popd
endlocal
