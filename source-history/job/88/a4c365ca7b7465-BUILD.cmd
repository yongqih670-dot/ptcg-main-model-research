@echo off
call "C:\Program Files\Microsoft Visual Studio\18\Community\VC\Auxiliary\Build\vcvars64.bat" >nul
if errorlevel 1 exit /b %errorlevel%
cl /nologo /std:c++20 /EHsc /O2 /LD /I"D:/project\data\competition\ptcg_engine_playground\ptcgProgram 22" "D:/project\ptcg_lab\dh2_native_witness.cpp" /Fe:"D:/project\runs\20261202T073133Z_dh2-live_witness_48ce69\cg.dll"
