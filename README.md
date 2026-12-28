# JUSIC PRO (국내 주식 다중 루트 정밀 분석 & 수익 최적화 웹앱)

[![Version](https://img.shields.io/badge/version-1.2.0-blue.svg)](./VERSION)
[![GitHub Pages](https://img.shields.io/badge/Live%20Web-GitHub%20Pages-0284c7.svg)](https://kiuza1004.github.io/jusic/)
[![Release](https://img.shields.io/badge/download-JusicPro.exe-success.svg)](https://github.com/kiuza1004/jusic/releases/latest/download/JusicPro.exe)
[![Deploy with Vercel](https://vercel.com/button)](https://vercel.com/new/clone?repository-url=https://github.com/kiuza1004/jusic)
[![License](https://img.shields.io/badge/cost-100%25%20Free-brightgreen.svg)](#)

**JUSIC PRO**는 유료 API 키나 외부 유료 구독 없이 **100% 무료 공개 금융 데이터 루트**를 병렬로 통합하여, 국내 주식(코스피·코스닥)에 대한 가장 입체적이고 실전적인 분석과 매매 길잡이를 제공하는 웹 애플리케이션입니다.

> - **[🌐 웹앱 바로 실행 (GitHub Pages)](https://kiuza1004.github.io/jusic/)** — PC 없이 스마트폰/웹에서 바로 접속!
> - **[⬇️ Windows 실행 파일 바로 다운로드 (GitHub Releases)](https://github.com/kiuza1004/jusic/releases/latest/download/JusicPro.exe)**
> - **[📦 전체 릴리즈 목록 보기](https://github.com/kiuza1004/jusic/releases)**
> - **[📘 사용자 상세 설명서 (USER_MANUAL.md)](./USER_MANUAL.md)**

---

## 주요 특징

1. **7개 이상 다중 루트 병렬 데이터 수집 (비용 0원)**
   - **네이버 금융**: 실시간/종가 시세, 연간·분기 재무제표 및 추정치, 증권사 컨센서스(목표주가/투자의견), 증권사 리서치 리포트, KRX 공시, 금융 뉴스
   - **다음 금융**: WICS 업종 및 업종 평균 PER, 시총 순위, 기간별(5~250일) 수익률, 60일 외국인·기관 수급 누적 교차 검증
   - **차트 시세**: 네이버 `siseJson` 일봉 OHLCV (장애 시 Yahoo Finance 자동 백업)
   - **외부 뉴스**: Google 뉴스 RSS 병합 수집 및 중복 제거 + 호재/주의 키워드 감성 판정
2. **5대 핵심 축 100점 종합 스코어카드 (S ~ D등급)**
   - 펀더멘털·밸류(25점) + 외인·기관 수급(25점) + 기술적 추세(25점) + 컨센서스 업사이드(15점) + 뉴스·공시(10점)
3. **수익 극대화 & 리스크 방어 로드맵**
   - 1차·2차 분할 매수가, 추세 돌파 감시가, 1차·2차 목표가, ATR(14) 기반 과학적 손절 기준가 및 손익비(`R:R`) 자동 산출
   - 투자원금·허용 손실률 기반 **포지션 사이징 & 3단계 분할매수 계산기**
4. **전문 트레이딩 차트 & 4대 전략 백테스트**
   - TradingView `Lightweight Charts` 기반 일봉 캔들·거래량·이동평균선·볼린저밴드 + RSI/MACD + 120일 매물대(Volume Profile)
   - 골든크로스, RSI 과매도 반등, 볼린저 반전, 중기 추세추종 전략의 과거 수익률·승률·MDD 검증

---

## 빠른 시작

### 1) 실행 파일(`.exe`)로 바로 실행하기
- `dist\JusicPro.exe` (또는 배포된 `JusicPro.exe`)를 더블 클릭하면 로컬 서버가 실행되고 기본 웹 브라우저가 자동으로 열립니다.

### 2) Python 소스로 실행하기
```bash
pip install -r requirements.txt
python app.py
```
- GUI 창 없이 백그라운드/콘솔 서버만 실행하려면:
```bash
python app.py --headless --port 5050
```

### 3) Windows 실행 파일(`.exe`) 직접 빌드하기
```bash
pip install -r requirements-build.txt
build_exe.bat
```
빌드가 완료되면 `dist\JusicPro.exe` 파일이 생성됩니다.

### 4) GitHub Pages (`https://kiuza1004.github.io/jusic/`)로 PC 없이 바로 실행하기 (비용 0원)
- **정적 스냅샷 모드(즉시 실행)**: GitHub Actions가 평일 장중/장마감마다 자동으로 국내 대표주·시장 랭킹 종목 스냅샷을 갱신하므로 별도 서버 없이도 바로 분석을 확인할 수 있습니다.
- **전 종목 실시간 모드**: 상단 **`🌐 서버 연결`** 버튼을 눌러 무료 Vercel 배포 URL을 1회 입력해 두면, `https://kiuza1004.github.io/jusic/` 화면 그대로 국내 2,500+ 전 종목 실시간 분석이 가능합니다.

### 5) 실시간 백엔드용 Vercel 무료 Hobby 배포 (선택, 비용 0원)
1. [Vercel](https://vercel.com)에 GitHub 계정(`kiuza1004`)으로 로그인합니다. (신용카드 등록 불필요)
2. **Add New → Project**에서 `kiuza1004/jusic` 저장소를 **Import** 후 **Deploy**를 클릭합니다.
   - `vercel.json`에 의해 서울 리전(`icn1`) Python 서버리스로 자동 빌드됩니다.
3. 배포 완료 후 발급된 `https://...vercel.app` 주소를 스마트폰 브라우저로 열고 **'홈 화면에 추가'**를 누르면 PC 없이 언제든 앱처럼 사용할 수 있습니다.

---

## 프로젝트 구조 & 버전 관리

```text
jusic/
├── api/index.py            # Vercel Python 서버리스 진입점
├── vercel.json             # Vercel 서울(icn1) 리전 및 라우팅 설정
├── .vercelignore           # 클라우드 배포 시 로컬/빌드 파일 제외
├── VERSION                 # 현재 앱 버전 (Semantic Versioning)
├── CHANGELOG.md            # 버전별 변경 이력
├── USER_MANUAL.md          # 초보자~실전 투자자용 상세 사용 설명서
├── app.py                  # Flask 웹 서버 & 데스크톱 런처 진입점
├── config.py               # 경로, 캐시 TTL, 스코어 가중치 설정
├── requirements.txt        # 웹앱 런타임 의존성 (Vercel용)
├── requirements-build.txt  # Windows .exe 빌드 포함 의존성
├── jusic.spec              # PyInstaller 단일 실행파일 빌드 명세
├── build_exe.bat           # Windows 실행파일(.exe) 빌드 스크립트
├── core/
│   ├── stock_fetcher.py    # 다중 루트 국내 주식 병렬 데이터 수집기
│   ├── indicators.py       # 기술적 지표, 시그널, 지지/저항, 매물대 엔진
│   ├── analyzer.py         # 5대 축 스코어링 & 수익 극대화 가격 플랜
│   ├── backtester.py       # 4대 전략 과거 수익률·MDD 백테스터
│   └── storage.py          # 관심종목·최근조회·메모 로컬 JSON 저장소
├── templates/index.html    # 웹 대시보드 UI
├── static/                 # CSS, JS, 오프라인 차트 라이브러리(Chart.js, Lightweight Charts)
└── tests/test_engine.py    # 엔진 및 Flask API 단위·통합 테스트
```

### 버전 관리 원칙
- `VERSION` 파일과 Git 태그(`vX.Y.Z`)를 일치시켜 관리합니다.
- 기능 추가는 `MINOR`, 버그 수정 및 데이터 파서 보완은 `PATCH`, 구조 개편은 `MAJOR`를 올리고 `CHANGELOG.md`에 기록합니다.

---

## 면책 조항
본 프로그램이 제공하는 모든 분석 수치, 점수, 가격 로드맵 및 백테스트 결과는 공개된 시장 데이터를 기반으로 한 **투자 참고용 정보**이며, 특정 종목의 매수·매도를 권유하지 않습니다. 투자의 최종 판단과 손익에 대한 책임은 투자자 본인에게 있습니다.
