# 곡 스케치 (SongSketch)

문장으로 분위기를 적으면 **대중가요·뉴에이지 곡의 뼈대**를 만들어 들려주는 단일 HTML 웹앱.
형식·코드 진행·멜로디·반주를 만들고, 멀티트랙으로 재생하고, MIDI·MusicXML로 내보낸다.
Suno·YuE2 같은 곡 생성 모델의 "악보 먼저" 단계를, 학습 모델 대신 **실측 대중가요 통계(POP909) + 규칙**으로 구현했다.

> 이 저장소는 v0.27.1까지 재즈 즉흥 솔로 생성기였다. 그 코드는 커밋 `d7af666`에 있다. 무엇이 바뀌었는지는 [docs/GRAMMAR.md](docs/GRAMMAR.md)에 있다.

## 주요 기능

- **프롬프트:** "비 오는 밤 애절한 발라드, 마지막 후렴에서 전조"처럼 적으면 장르·분위기(장/단조)·템포·키·길이·전조를 읽는다. 옵션으로 직접 정할 수도 있다.
- **장르 6종:** 발라드 · 미디엄 팝 · 시티팝 · 댄스 팝 · 뉴에이지 피아노 · 뉴에이지 앰비언트
- **편곡 타임라인:** 섹션 색 띠(후렴은 민트) · 코드 · 멜로디 피아노롤 · 베이스 · 드럼. 섹션 띠를 누르면 그 섹션부터 재생한다.
- **부분 다시 만들기:** 「멜로디만 다시」(형식·코드 유지), 「코드부터 다시」(형식 유지)
- **재생:** 실제 악기 샘플(midi-js-soundfonts). 받을 수 없는 환경에서는 내장 신스로 재생한다. 트랙별로 끌 수 있다.
- **내보내기:** MIDI(멜로디·건반·패드·베이스·드럼 5트랙) + MusicXML 리드시트(멜로디·코드 기호·섹션 표시)를 zip으로 받는다. 레시피(시드) 복사도 된다.
- **실측 비교표:** 곡마다 POP909 실측과 같은 정의로 잰 값을 나란히 보여 준다.

## 엔진 — 곡 하나가 만들어지는 순서

1. **계획:** 프롬프트에서 장르·조·템포를 정하고, 실제 곡 구조 라벨에서 형식을 고른다(B = 후렴).
2. **코드:** 섹션 유형별 실측 8마디 진행을 쓰고, 장르별로 변형한다.
3. **훅:** 후렴을 먼저 작곡한다. 실측 마디 리듬 어휘와 4마디 대구를 쓴다.
4. **멜로디:** 나머지 섹션을 작곡한다. 실측 음도·음정 분포를 따르고, 강박 코드톤은 77%, 후렴은 벌스보다 +3반음.
5. **반복:** 같은 섹션이 다시 나오면 마디 59%를 그대로 두고, 마지막 마디는 59% 확률로 바꾼다.
6. **편곡:** 장르와 섹션 에너지에 맞춰 건반·패드·베이스·드럼 패턴을 고른다. 선택 사항으로 마지막 후렴을 전조한다.

## 폴더 구조

```
├── index.html              # 빌드 결과물 — 단일 파일 앱 (손으로 고치지 말 것)
├── app/template.html       # UI·CSS (엔진 자리 표식 <script id="engine">)
├── engine/
│   ├── songsketch.js       # 순수 로직: parsePrompt → generate → toMidi / toMusicXml / zip
│   ├── playback.js         # Web Audio 재생: 샘플 가상악기 + 신스 대체 + 드럼
│   └── pop_stats.js        # 생성 데이터: POP909 통계 (tools/analyze_pop.py 산출물)
├── tools/
│   ├── analyze_pop.py      # POP909 구조판 → tools/data/pop_stats.json + engine/pop_stats.js
│   ├── build.py            # template + engine → index.html
│   ├── test.js             # 엔진 전수 검사 (무결성·재현·내보내기·실측 비교)
│   └── test_ui.js          # UI 연기 시험 (jsdom)
└── docs/
    ├── GRAMMAR.md          # 생성 문법 — 재즈 버전과의 차이, 규칙별 실측 근거
    └── legacy/             # 재즈 버전 기획안
```

## 명령어

```bash
python3 tools/build.py      # 수정 후 항상
node tools/test.js          # 오류 0이어야 함
NODE_PATH=<jsdom 설치 경로>/node_modules node tools/test_ui.js
python3 tools/analyze_pop.py <hierarchical-structure-analysis>/POP909   # 통계 재추출(필요할 때)
```

## 한계

[docs/GRAMMAR.md §6](docs/GRAMMAR.md#6-알려진-한계와-다음-단계) 참고. 같은 음 반복이 많고 반음 진행이 적다. 중국 대중가요 기반이다. 뉴에이지 실측 데이터가 없다. 편곡은 규칙이다.

## 데이터·음원 출처

[DATA-SOURCES.md](DATA-SOURCES.md)
