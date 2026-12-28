# 변경 이력 (CHANGELOG)

이 프로젝트는 [Semantic Versioning](https://semver.org/lang/ko/) 규칙(`MAJOR.MINOR.PATCH`)을 따릅니다.

## [1.2.0] - 2026-12-28

### 추가됨 (Added)
- **GitHub Pages (`https://kiuza1004.github.io/jusic/`) 직접 실행 지원**
  - `scripts/build_pages.py` 및 `.github/workflows/pages.yml` 추가: GitHub Actions가 코스피·코스닥 주요 대표주 및 당일 시장 랭킹 TOP 종목(최대 60개) 분석 스냅샷과 1,000여 개 종목 검색 인덱스를 정기 자동 생성하여 GitHub Pages로 배포
  - `app.py` CORS 헤더(`Access-Control-Allow-Origin: *`) 추가 및 `static/js/app.js` 듀얼 모드(GitHub Pages 정적 스냅샷 모드 ↔ Vercel/PC 실시간 API 연결 모드) 지원
  - 상단 **`🌐 서버 연결`** 모달 및 `?api=` URL 파라미터 지원

## [1.1.0] - 2026-12-28

### 추가됨 (Added)
- **PC 없이 모바일 접속용 Vercel Hobby 무료 배포 구성**
  - `api/index.py`, `vercel.json`(서울 리전 `icn1`, 최대 60초, Flask 라우팅), `.vercelignore` 추가
  - 클라우드 Linux 빌드 최적화: 런타임 전용 `requirements.txt`와 실행파일 빌드용 `requirements-build.txt` 분리
- **모바일 브라우저 영구 저장 및 반응형 UI 강화**
  - `static/js/app.js`: 관심종목·최근조회·종목 메모를 브라우저 `localStorage`에 영구 동기화(서버리스 콜드스타트 시에도 유지)
  - `static/css/style.css`, `templates/index.html`: 스마트폰 세로 화면 최적화(상단 검색바 2단 정렬, 가로 스크롤 분석 탭, 터치 친화 레이아웃)

## [1.0.1] - 2026-12-28

### 수정됨 (Fixed)
- `jusic.spec`: PyInstaller 빌드 시 `numpy` 및 `pandas`의 전체 하위 모듈·동적 라이브러리 누락(`numpy._core._exceptions`)을 방지하도록 `collect_submodules` / `collect_dynamic_libs` 반영
- `config.py`: 실행 파일(`JusicPro.exe`) 구동 시 데이터 저장 경로(`get_data_dir`) 접근 불가 환경 대비 다단계 쓰기 가능 경로 폴백 추가

## [1.0.0] - 2026-12-28

### 추가됨 (Added)
- **국내 주식 다중 루트 병렬 수집 엔진 (`core/stock_fetcher.py`)**
  - 네이버 금융(시세, 종합/컨센서스/증권사 리포트, 연간/분기 재무제표, 투자자 수급, KRX 공시, 금융 뉴스)
  - 다음 금융(WICS 업종, 업종 PER, 시총 순위, 5~250일 수익률, 60일 외인·기관 수급 누적 교차검증)
  - 네이버 일봉 OHLCV (`siseJson`) 및 Yahoo Finance 백업 시세 연동
  - Google 뉴스 RSS 통합 수집 및 한국어 금융 키워드 감성 분석
  - 코스피·코스닥·원/달러 환율·나스닥·S&P500 실시간 시장 지표 및 시총/급등/거래량 TOP 랭킹
- **기술적 정밀 분석 엔진 (`core/indicators.py`)**
  - 이동평균선(5/20/60/120/200일), 볼린저밴드(20,2), Wilder RSI(14), MACD(12,26,9), Stochastic Slow, OBV, ATR(14)
  - 단기·중기 골든/데드크로스 자동 감지, 지지선·저항선 산출, 120일 가격대별 매물대(Volume Profile)
- **5대 축 100점 스코어링 & 수익 극대화 로드맵 (`core/analyzer.py`)**
  - 펀더멘털(25) + 수급(25) + 기술적 추세(25) + 컨센서스(15) + 뉴스·공시(10) 종합 등급(S~D)
  - 1차·2차 분할매수가, 돌파 감시가, 1차·2차 목표가, ATR 기반 손절선 및 손익비(R:R) 제시
  - 단기 스윙 / 중기 추세추종 / 중장기 가치투자 맞춤 전략 생성
- **과거 데이터 전략 백테스터 (`core/backtester.py`)**
  - 골든크로스, RSI 반등, 볼린저밴드 반전, 중기 추세추종 4대 전략 vs 단순 보유(Buy & Hold) 수익률·승률·MDD 비교
- **웹 대시보드 & Windows 실행 파일 (`app.py`, `jusic.spec`)**
  - 다크/라이트 테마, 자동완성 종목 검색, 관심종목·메모 로컬 저장, 최대 4종목 나란히 비교, 포지션/분할매수 계산기, 앱 내 사용 설명서 모달
  - PyInstaller 기반 단일 실행 파일(`JusicPro.exe`) 빌드 구성 및 상세 한국어 사용 설명서(`USER_MANUAL.md`) 작성
