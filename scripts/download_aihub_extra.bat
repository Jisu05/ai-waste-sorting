@echo off
chcp 65001 >nul
rem Double-click launcher: AI Hub VS_2 직접촬영 스티로폼 (13 GB) + 비닐 (8 GB) for round 2d+.
cd /d "%~dp0.."
echo.
echo  AI Hub 추가 다운로드: 직접촬영 비닐 8GB (먼저) + 스티로폼 13GB
echo  ------------------------------------------------------------
echo  API 키: AI Hub 마이페이지에서 확인
echo  데이터셋 번호: 지난번과 같은 번호 (dataSetSn= 뒤 숫자)
echo  (붙여넣기: 마우스 오른쪽 클릭)
echo.
set /p AIHUB_APIKEY=API 키 입력 후 Enter:
set /p AIHUB_DATASETKEY=데이터셋 번호 입력 후 Enter:
echo.
"C:\Program Files\Git\bin\bash.exe" scripts/download_aihub_recycle.sh extra
echo.
echo  끝났습니다. 중간에 끊겼다면 이 파일을 다시 더블클릭하세요 (이어받기).
pause