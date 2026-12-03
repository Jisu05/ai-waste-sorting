@echo off
chcp 65001 >nul
rem Double-click launcher for scripts/download_aihub_recycle.sh (Windows + Git for Windows).
cd /d "%~dp0.."
echo.
echo  AI Hub 재활용품 데이터 다운로드
echo  ------------------------------------------------------------
echo  API 키: AI Hub 마이페이지에서 확인
echo  데이터셋 번호: 데이터셋 페이지 주소의 dataSetSn= 뒤 숫자
echo  (붙여넣기: 마우스 오른쪽 클릭)
echo.
set /p AIHUB_APIKEY=API 키 입력 후 Enter:
set /p AIHUB_DATASETKEY=데이터셋 번호 입력 후 Enter:
echo.
echo  [1/2] 라벨 다운로드 (약 1GB)
"C:\Program Files\Git\bin\bash.exe" scripts/download_aihub_recycle.sh labels
echo.
echo  [2/2] 이미지 다운로드 (약 16GB, 오래 걸립니다)
"C:\Program Files\Git\bin\bash.exe" scripts/download_aihub_recycle.sh images
echo.
echo  끝났습니다. 중간에 끊겼다면 이 파일을 다시 더블클릭하세요 (이어받기).
pause
