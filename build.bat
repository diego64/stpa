@echo off
REM SPTA - roda os testes e gera a pasta dist\SPTA (SPTA.exe + _internal; requer Python 3.10+)
cd /d "%~dp0"
python -m pip install --upgrade pip || goto :erro
REM dependencias travadas com SHA-256 (requirements-dev.txt); o SPTA em si sem baixar nada
python -m pip install --require-hashes -r requirements-dev.txt || goto :erro
python -m pip install --no-deps --no-build-isolation -e . || goto :erro
REM pytest: 0 = ok, 5 = nenhum teste encontrado (so avisa); qualquer outro codigo falha
python -m pytest -q
set PYTEST_RC=%ERRORLEVEL%
if "%PYTEST_RC%"=="5" (
    echo AVISO: nenhum teste encontrado em tests\ - seguindo o build sem testes.
) else if not "%PYTEST_RC%"=="0" (
    goto :erro
)
REM o PyInstaller nao consegue substituir dist\SPTA enquanto o SPTA.exe estiver aberto
REM (janela do SPTA, tarefa agendada em execucao ou outro usuario usando o arquivo)
tasklist /FI "IMAGENAME eq SPTA.exe" 2>nul | find /I "SPTA.exe" >nul
if not errorlevel 1 (
    echo.
    echo FALHA: o SPTA.exe esta em execucao. Feche todas as janelas do SPTA
    echo e aguarde a tarefa agendada terminar; depois rode o build.bat de novo.
    goto :erro
)
python -m PyInstaller --clean --noconfirm SPTA.spec || goto :erro
REM build\ so tem arquivos temporarios do PyInstaller; o SPTA.exe de la nao abre (falta _internal)
if exist build rmdir /s /q build
echo.
echo OK: executavel gerado em dist\SPTA\SPTA.exe
echo Para instalar em outro lugar, copie a pasta dist\SPTA inteira (SPTA.exe sozinho nao abre).
REM tarefa agendada: registra so se ainda nao existir (para mudar uma existente, rode o
REM agendamento\registrar_tarefa.ps1 direto). Falha aqui so avisa: o executavel ja esta pronto.
set "SPTA_TAREFA=SPTA - Organizar extratos"
schtasks /query /tn "%SPTA_TAREFA%" >nul 2>&1
if not errorlevel 1 (
    echo Tarefa agendada "%SPTA_TAREFA%" ja existe - nada a registrar.
    goto :fim
)
echo.
echo A tarefa agendada "%SPTA_TAREFA%" ainda nao existe.
REM duas perguntas separadas: primeiro S/N, depois o caminho. A resposta da primeira nunca vira
REM pasta, e o caminho so segue para o registrar_tarefa.ps1 se a pasta existir de verdade.
REM Entrada vazia ou fim da entrada (build sem teclado) = nao agendar; nada aqui entra em laco.
:perguntar_agendar
set "SPTA_RESP="
set /p "SPTA_RESP=Deseja agendar a tarefa agora? [S/N]: "
if not defined SPTA_RESP goto :sem_tarefa
set "SPTA_RESP=%SPTA_RESP:"=%"
set "SPTA_RESP=%SPTA_RESP: =%"
if /i "%SPTA_RESP%"=="S" goto :perguntar_pasta
if /i "%SPTA_RESP%"=="SIM" goto :perguntar_pasta
if /i "%SPTA_RESP%"=="N" goto :sem_tarefa
if /i "%SPTA_RESP%"=="NAO" goto :sem_tarefa
echo Responda S ou N.
goto :perguntar_agendar
:perguntar_pasta
echo.
echo Informe o caminho COMPLETO da pasta EDI - a que tem 001\EXTRATO e 341\EXTRATO
echo Exemplo: G:\Drives compartilhados\arquivosfinanceiro\VAN\EDI
set "SPTA_PASTA="
set /p "SPTA_PASTA=Pasta [Enter = cancelar]: "
if not defined SPTA_PASTA goto :sem_tarefa
set "SPTA_PASTA=%SPTA_PASTA:"=%"
if not defined SPTA_PASTA goto :sem_tarefa
if exist "%SPTA_PASTA%\*" goto :registrar_tarefa
echo Pasta nao encontrada: "%SPTA_PASTA%"
echo Digite o caminho da pasta, comecando pela unidade - G:\... - ou por \\servidor\...
goto :perguntar_pasta
:registrar_tarefa
REM pasta EDI (tem <COMPE>\EXTRATO dentro) = uma acao por banco; senao, a pasta e a dos extratos
set "SPTA_MODO=-Pasta"
for %%C in (001 341 237 104) do if exist "%SPTA_PASTA%\%%C\EXTRATO\*" set "SPTA_MODO=-PastaEDI"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0agendamento\registrar_tarefa.ps1" %SPTA_MODO% "%SPTA_PASTA%"
if errorlevel 1 goto :tarefa_falhou
goto :fim
:tarefa_falhou
echo AVISO: a tarefa nao foi registrada. Veja a mensagem acima e rode o build de novo
echo ou o agendamento\registrar_tarefa.ps1 direto.
goto :fim
:sem_tarefa
echo Tarefa nao registrada. Rode o build de novo ou o agendamento\registrar_tarefa.ps1 quando quiser.
:fim
pause
exit /b 0
:erro
echo FALHA no build. Verifique a mensagem acima.
pause
exit /b 1
