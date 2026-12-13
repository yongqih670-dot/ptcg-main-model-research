@echo off
call "C:\Program Files\Microsoft Visual Studio\18\Community\VC\Auxiliary\Build\vcvars64.bat"
if errorlevel 1 exit /b 1
cl /nologo /std:c++20 /O2 /EHsc /LD /utf-8 pb2_d_lethal_native.cpp /link /OUT:lethal_native.dll
