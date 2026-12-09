@echo off
setlocal
cd /d "%~dp0"
rem From a 64-bit MinGW-w64 GCC developer command prompt
gcc -std=c11 -O2 -ffreestanding -fno-stack-protector -fno-tree-loop-distribute-patterns -mwindows -nostdlib -Wl,-e,entry -Wl,--dynamicbase -Wl,--nxcompat -s app.c -o TradeCounter-Test-Terminal.exe -luser32 -lgdi32 -lkernel32 -lgcc
exit /b %errorlevel%
