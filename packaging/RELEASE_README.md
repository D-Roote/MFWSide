# MFWSide Windows x64

MFWSide.exe와 _internal 폴더를 함께 유지하세요. 사용자 Python 설치가 필요 없는 폴더형 앱입니다.

앱은 `주.부.수정` 세 자리 버전을 사용합니다. `BUILD-INFO.json`과 실행 파일 속성에서 버전을 확인할 수 있습니다. 게임별 실행 스크립트(`Start-ANReroll.cmd`)와 MaaReroll 리소스 라이선스는 앱 단독 배포에 포함하지 않습니다.

이 배포물에는 게임 파이프라인·이미지·OCR 모델·개인 설정이 없습니다. interface.json을 MFWSide.exe 옆에 설치하고 리소스와 Agent는 해당 설정에 선언된 경로에 두세요. 일반적인 구조는 resource/와 agent/입니다. interface.json이 없으면 기본 MFWSide UI가 열리고 작업 시작은 비활성화됩니다.

Python Agent를 사용하는 리소스는 해당 리소스가 지정한 외부 Python/가상환경 또는 Agent EXE를 별도로 구성해야 합니다. 앱 EXE는 Python Agent 인터프리터가 아닙니다. MaaAgentBinary는 ADB 캡처/입력에 필요한 디바이스 보조 바이너리이며 Python Agent 환경과 다릅니다.

이 빌드를 사용하는 프로젝트는 MaaFW 상세 파일 로그와 오류 화면 저장의 기본값이 꺼짐입니다. 설정 → 관리에서 MaaFW 로그 기록을 켠 뒤 앱을 다시 실행하면 저장을 시작합니다. 외부 Agent의 파일 로그는 MFWSIDE_MAAFW_LOGGING 환경변수를 지원할 때만 연동됩니다.

user/는 처음 실행할 때 생성됩니다. 업데이트에서는 이 폴더를 보존하세요. 이전 assets 구조에서는 앱을 종료한 뒤 assets/user를 최상위 user로 옮기고, interface.json의 리소스·Agent 상대 경로도 새 위치에 맞추세요. 기존 파일은 자동 이동하지 않습니다. EXE 옆에 쓰기 권한이 필요한 휴대용 구조이므로 쓰기 가능한 위치에 압축을 해제하세요.

BUILD-INFO.json에는 빌드 버전과 검증 결과, licenses에는 설치 패키지에 제공된 라이선스/고지를 포함합니다. 앱 자체 라이선스는 아직 별도로 선택하지 않았습니다. 공개 재배포 전 네이티브 의존성의 전체 고지/소스 제공 조건과 서명·실환경 검증을 확인해야 합니다. 이 빌드에는 코드 서명이 없습니다.
